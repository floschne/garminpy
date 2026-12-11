"""`garminpy fetch` and `garminpy activities`: network commands."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from pathlib import Path
import random
import threading
import time
from typing import Any, Callable

import click

from garminpy.activities import store_bucket_for_activity
from garminpy.cli_common import DATE, data_dir_of, emit, get_authed_client
from garminpy.client import clone_client
from garminpy.metrics import fetch_metric, list_available
from garminpy.store import MISSING, atomic_write_json, metric_path, read_json, save

DEFAULT_WORKERS = 2
DEFAULT_RETRIES = 4
DEFAULT_DELAY = 0.75
REFETCH_DAYS = 2
RATE_LIMIT_BASE_DELAY = 15.0
TRANSIENT_BASE_DELAY = 1.0
MAX_BACKOFF_DELAY = 120.0


def is_empty_payload(val: Any) -> bool:
    """Return True when a cached value represents missing or empty data."""
    return val is MISSING or val is None or val == {} or val == [] or val == ""


def cached_metric(
    metric: str,
    d: date,
    data_dir: Path,
    *,
    today: date | None = None,
    force: bool = False,
    warn: bool = True,
) -> Any:
    """Return a usable cached payload for (metric, d), or MISSING if it must be fetched.

    The last ``REFETCH_DAYS`` days (today and yesterday) are always re-fetched so
    partial evening / pre-sync data is refreshed. Missing, corrupt, or empty files
    (0-byte, ``null``, ``{}``, ``[]``) are also treated as missing.
    """
    if force:
        return MISSING
    ref_today = today or date.today()
    cache_cutoff = ref_today - timedelta(days=REFETCH_DAYS - 1)
    if d >= cache_cutoff:
        return MISSING
    val = read_json(metric_path(metric, d, base=data_dir), default=MISSING, warn=warn)
    return MISSING if is_empty_payload(val) else val

_STATUS_LOCK = threading.Lock()
_sleep = time.sleep  # overridable in tests


def _garmin_errors() -> tuple[type[BaseException], type[BaseException], type[BaseException]]:
    """Return (auth_error, rate_limit_error, connection_error) classes."""
    from garminconnect import (
        GarminConnectAuthenticationError,
        GarminConnectConnectionError,
        GarminConnectTooManyRequestsError,
    )

    return (
        GarminConnectAuthenticationError,
        GarminConnectTooManyRequestsError,
        GarminConnectConnectionError,
    )


def _status(msg: str) -> None:
    with _STATUS_LOCK:
        click.echo(msg, err=True)


class _AbortError(Exception):
    """Internal signal to stop all workers cleanly on unrecoverable auth/rate-limit errors."""


def merge_activity_bucket(data_dir: Path, bucket: str, bucket_acts: list[dict]) -> tuple[Path, int]:
    """Merge ``bucket_acts`` into ``<data_dir>/activities/<bucket>/list.json`` by activityId."""
    bdir = Path(data_dir) / "activities" / bucket
    list_path = bdir / "list.json"
    existing = read_json(list_path)
    merged: dict[str, dict] = {}
    if isinstance(existing, list):
        for item in existing:
            if isinstance(item, dict) and item.get("activityId") is not None:
                merged[str(item["activityId"])] = item
    for act in bucket_acts:
        merged[str(act["activityId"])] = act
    ordered = sorted(merged.values(), key=lambda a: str(a.get("startTimeLocal", "")), reverse=True)
    atomic_write_json(list_path, ordered)
    return list_path, len(ordered)


class _FetchPool:
    """Thread-safe Garmin request runner with jitter, retries, and shared 429 cooldown."""

    def __init__(
        self,
        client,
        *,
        workers: int = DEFAULT_WORKERS,
        retries: int = DEFAULT_RETRIES,
        delay: float = DEFAULT_DELAY,
    ) -> None:
        self.parent_client = client
        self.workers = max(1, workers)
        self.retries = max(0, retries)
        self.delay = max(0.0, delay)
        self._refresh_lock = threading.Lock()
        self._cooldown_lock = threading.Lock()
        self._cooldown_until = 0.0
        self._local = threading.local()
        self.abort_event = threading.Event()
        self._abort_lock = threading.Lock()
        self.abort_exc: BaseException | None = None
        self.abort_msg: str | None = None

    def _thread_client(self):
        c = getattr(self._local, "client", None)
        if c is None:
            c = (
                self.parent_client
                if self.workers == 1
                else clone_client(self.parent_client, self._refresh_lock)
            )
            self._local.client = c
        return c

    def _wait(self, seconds: float) -> bool:
        """Sleep up to ``seconds``; returns False if aborted while waiting."""
        if seconds <= 0:
            return not self.abort_event.is_set()
        if _sleep is time.sleep:
            return not self.abort_event.wait(timeout=seconds)
        _sleep(seconds)
        return not self.abort_event.is_set()

    def _wait_cooldown_and_jitter(self, *, jitter: bool = True) -> bool:
        while True:
            if self.abort_event.is_set():
                return False
            with self._cooldown_lock:
                rem = self._cooldown_until - time.monotonic()
            if rem <= 0:
                break
            if not self._wait(rem):
                return False
            if _sleep is not time.sleep:
                break
        if jitter and self.delay > 0:
            wait_s = random.uniform(self.delay * 0.5, self.delay * 1.5)
            if not self._wait(wait_s):
                return False
        return not self.abort_event.is_set()

    def _bump_cooldown(self, delay: float) -> None:
        target = time.monotonic() + delay
        with self._cooldown_lock:
            if target > self._cooldown_until:
                self._cooldown_until = target

    def _record_abort(self, exc: BaseException, msg: str) -> None:
        with self._abort_lock:
            if self.abort_exc is None:
                self.abort_exc = exc
                self.abort_msg = msg
        self.abort_event.set()

    def call(self, fn: Callable[[Any], Any], label: str, *, jitter: bool = True) -> Any:
        """Execute ``fn(thread_client)`` with jitter, retries, and coordinated backoff."""
        auth_err, rate_err, conn_err = _garmin_errors()
        attempt = 0
        while True:
            if not self._wait_cooldown_and_jitter(jitter=jitter):
                raise _AbortError()
            client = self._thread_client()
            try:
                return fn(client)
            except auth_err as e:
                self._record_abort(
                    e,
                    f"Aborting: {type(e).__name__} fetching {label}: {e}. "
                    "Run `garminpy auth login` or wait before retrying.",
                )
                raise _AbortError() from e
            except rate_err as e:
                if attempt >= self.retries:
                    self._record_abort(
                        e,
                        f"Aborting: {type(e).__name__} fetching {label} after {self.retries} retries: {e}. "
                        "Run `garminpy auth login` or wait before retrying.",
                    )
                    raise _AbortError() from e
                backoff = min(MAX_BACKOFF_DELAY, RATE_LIMIT_BASE_DELAY * (2 ** attempt))
                wait_s = backoff * random.uniform(0.8, 1.3)
                attempt += 1
                self._bump_cooldown(wait_s)
                _status(f"Rate limited on {label}; backing off {wait_s:.1f}s (retry {attempt}/{self.retries})...")
            except (conn_err, TimeoutError, ConnectionError) as e:
                # Don't retry permanent 4xx client errors (400/403/404/etc.)
                if "API client error (4" in str(e) or attempt >= self.retries:
                    raise
                backoff = min(MAX_BACKOFF_DELAY, TRANSIENT_BASE_DELAY * (2 ** attempt))
                wait_s = backoff * random.uniform(0.75, 1.25)
                attempt += 1
                _status(f"Transient error on {label}: {e}; retrying in {wait_s:.1f}s ({attempt}/{self.retries})...")
                if not self._wait(wait_s):
                    raise _AbortError() from e


def _network_options(fn):
    fn = click.option(
        "--delay",
        type=click.FloatRange(min=0.0),
        default=DEFAULT_DELAY,
        show_default=True,
        help="Base jittered delay (seconds) before each request per worker.",
    )(fn)
    fn = click.option(
        "--retries",
        type=click.IntRange(min=0),
        default=DEFAULT_RETRIES,
        show_default=True,
        help="Max retries on rate-limit (429) or transient errors.",
    )(fn)
    fn = click.option(
        "--workers",
        "-w",
        type=click.IntRange(min=1),
        default=DEFAULT_WORKERS,
        show_default=True,
        help="Number of parallel worker threads.",
    )(fn)
    return fn


def register(root: click.Group) -> None:
    @root.command()
    @click.argument("metric", type=click.Choice(list_available(), case_sensitive=False))
    @click.option("--date", "-d", "cdate", type=DATE, default=None,
                  help="Date to fetch (YYYY-MM-DD). Default: today.")
    @click.option("--days", "-n", type=click.IntRange(min=1), default=1, show_default=True,
                  help="Number of days to fetch (going backwards from --date).")
    @click.option("--save/--no-save", "do_save", default=True, help="Save to local store.")
    @click.option("--print/--no-print", "do_print", default=False,
                  help="Print fetched data to stdout as one JSON document ({meta, data}).")
    @click.option("--force", is_flag=True, help="Re-download days even if already stored.")
    @_network_options
    @click.pass_context
    def fetch(
        ctx,
        metric: str,
        cdate: date | None,
        days: int,
        do_save: bool,
        do_print: bool,
        force: bool,
        workers: int,
        retries: int,
        delay: float,
    ) -> None:
        """Fetch a daily metric from Garmin Connect.

        Older days with non-empty data already in the local store are skipped
        unless --force; the last 2 days (today and yesterday) and empty/corrupt
        files are always re-fetched. Requests run in parallel with jitter and
        exponential backoff retries on rate-limit/transient errors. Status lines
        go to stderr; with --print stdout is a single JSON envelope whose data
        is a list of {date, data}. Exits 1 if any day failed.
        """
        data_dir = data_dir_of(ctx)
        today = date.today()
        target = cdate or today
        all_dates = [target - timedelta(days=i) for i in range(days)]

        fetched = 0
        skipped = 0
        saved = 0
        failed = 0
        results_by_date: dict[date, Any] = {}
        to_fetch: list[date] = []

        for d in all_dates:
            if do_save:
                cached = cached_metric(metric, d, data_dir, today=today, force=force)
                if cached is not MISSING:
                    _status(f"Skipped {metric}/{d} (cached)")
                    skipped += 1
                    if do_print:
                        results_by_date[d] = cached
                    continue
            to_fetch.append(d)

        if to_fetch:
            client = get_authed_client(ctx)
            pool = _FetchPool(client, workers=workers, retries=retries, delay=delay)

            def _fetch_one(d: date) -> tuple[date, str, Any]:
                try:
                    payload = pool.call(lambda c: fetch_metric(c, metric, d), f"{metric}/{d}")
                except _AbortError:
                    return (d, "aborted", None)
                except Exception as e:
                    _status(f"Error fetching {metric} for {d}: {e}")
                    return (d, "failed", None)
                if do_save:
                    path = save(metric, d, payload, base=data_dir)
                    _status(f"Saved {metric}/{d} -> {path}")
                return (d, "ok", payload)

            def _record(outcome: tuple[date, str, Any]) -> None:
                nonlocal fetched, saved, failed
                d, status, payload = outcome
                if status == "ok":
                    fetched += 1
                    if do_save:
                        saved += 1
                    if do_print:
                        results_by_date[d] = payload
                elif status == "failed":
                    failed += 1

            if workers == 1 or len(to_fetch) == 1:
                for d in to_fetch:
                    if pool.abort_event.is_set():
                        break
                    _record(_fetch_one(d))
            else:
                with ThreadPoolExecutor(max_workers=min(workers, len(to_fetch))) as ex:
                    futures = [ex.submit(_fetch_one, d) for d in to_fetch]
                    for fut in as_completed(futures):
                        if fut.cancelled():
                            continue
                        _record(fut.result())
                        if pool.abort_event.is_set():
                            for pending in futures:
                                pending.cancel()

            if pool.abort_exc is not None:
                raise click.ClickException(pool.abort_msg or str(pool.abort_exc)) from pool.abort_exc

        parts = [f"Fetched {fetched}/{days} day(s) for '{metric}'"]
        if skipped:
            parts.append(f"skipped {skipped} (cached)")
        if do_save:
            parts.append(f"saved {saved}")
        if failed:
            parts.append(f"failed {failed}")
        _status(", ".join(parts) + ".")
        if do_print:
            results = [
                {"date": d.isoformat(), "data": results_by_date[d]}
                for d in all_dates
                if d in results_by_date
            ]
            emit(results, True, command="fetch", from_date=target - timedelta(days=days - 1),
                 to_date=target, type_=metric)
        if failed:
            ctx.exit(1)

    @root.command()
    @click.option("--from", "-f", "from_date", type=DATE, default=None,
                  help="Start date (YYYY-MM-DD). Default: 1 year before --to.")
    @click.option("--to", "-t", "to_date", type=DATE, default=None,
                  help="End date (YYYY-MM-DD). Default: today.")
    @click.option("--type", "-T", "activity_type", default="running", show_default=True,
                  help="Activity type filter (e.g. running, cycling, swimming, or 'all').")
    @click.option("--details/--no-details", default=True, help="Also fetch time-series details per activity.")
    @click.option("--splits/--no-splits", default=True, help="Also fetch split data per activity.")
    @click.option("--force", is_flag=True, help="Re-download details/splits even if already stored.")
    @_network_options
    @click.pass_context
    def activities(
        ctx,
        from_date,
        to_date,
        activity_type,
        details,
        splits,
        force,
        workers: int,
        retries: int,
        delay: float,
    ) -> None:
        """Fetch activities (with details and splits) from Garmin Connect.

        The stored activity index (list.json) is merged by activityId, and
        details/splits already on disk are skipped unless --force. Downloads run
        in parallel with jitter and exponential backoff retries.
        """
        data_dir = data_dir_of(ctx)
        client = get_authed_client(ctx)
        end = to_date or date.today()
        start = from_date or end - timedelta(days=365)
        pool = _FetchPool(client, workers=workers, retries=retries, delay=delay)

        is_all = activity_type.strip().lower() == "all"
        api_type = None if is_all else activity_type

        _status(f"Fetching {'all' if is_all else activity_type} activities from {start} to {end}...")
        try:
            fetched = pool.call(
                lambda c: c.get_activities_by_date(start.isoformat(), end.isoformat(), activitytype=api_type),
                f"{activity_type} activities",
                jitter=False,
            )
        except _AbortError:
            raise click.ClickException(pool.abort_msg or str(pool.abort_exc)) from pool.abort_exc
        except Exception as e:
            raise click.ClickException(f"Could not list activities: {e}") from e
        _status(f"Found {len(fetched)} {'total' if is_all else activity_type} activities.")

        # Route each activity to its sport directory (one bucket unless --type all).
        by_bucket: dict[str, list[dict]] = {}
        valid: list[tuple[str, dict]] = []
        for act in fetched:
            if not isinstance(act, dict) or act.get("activityId") is None:
                _status("  Warning: skipping activity without activityId")
                continue
            bucket = store_bucket_for_activity(act) if is_all else activity_type
            by_bucket.setdefault(bucket, []).append(act)
            valid.append((bucket, act))

        # Always maintain list.json even if 0 activities matched for a single requested type.
        if not is_all and not by_bucket:
            by_bucket[activity_type] = []

        for bucket, bucket_acts in sorted(by_bucket.items()):
            bdir = data_dir / "activities" / bucket
            list_path = bdir / "list.json"
            existing = read_json(list_path)
            merged: dict[str, dict] = {}
            if isinstance(existing, list):
                for item in existing:
                    if isinstance(item, dict) and item.get("activityId") is not None:
                        merged[str(item["activityId"])] = item
            for act in bucket_acts:
                merged[str(act["activityId"])] = act
            ordered = sorted(merged.values(), key=lambda a: str(a.get("startTimeLocal", "")), reverse=True)
            atomic_write_json(list_path, ordered)
            _status(f"Saved activity list ({len(ordered)} total) -> {list_path}")

        def _needs(path: Path) -> bool:
            if force:
                return True
            return is_empty_payload(read_json(path, default=MISSING))

        pending: list[tuple[int, str, dict, bool, bool]] = []
        for i, (bucket, act) in enumerate(valid, 1):
            aid = str(act["activityId"])
            act_dir = data_dir / "activities" / bucket / aid
            atomic_write_json(act_dir / "summary.json", act)
            need_details = details and _needs(act_dir / "details.json")
            need_splits = splits and _needs(act_dir / "splits.json")
            if not need_details and not need_splits:
                label = f"{str(act.get('startTimeLocal', 'unknown'))[:10]} {act.get('activityName', 'unnamed')} ({aid})"
                _status(f"  [{i}/{len(valid)}] {label} (cached)")
            else:
                pending.append((i, bucket, act, need_details, need_splits))

        failures = 0

        def _process_activity(item: tuple[int, str, dict, bool, bool]) -> int:
            i, bucket, act, need_details, need_splits = item
            aid = str(act["activityId"])
            act_dir = data_dir / "activities" / bucket / aid
            did: list[str] = []
            failed_parts: list[str] = []
            act_failures = 0

            def _download(name: str, part: str, method_name: str) -> None:
                nonlocal act_failures
                target = act_dir / name
                try:
                    data = pool.call(lambda c: getattr(c, method_name)(aid), f"{part}/{aid}")
                    atomic_write_json(target, data)
                    did.append(part)
                except _AbortError:
                    raise
                except Exception as e:
                    _status(f"  Warning: could not fetch {name} for {aid}: {e}")
                    failed_parts.append(part)
                    act_failures += 1

            try:
                if need_details:
                    _download("details.json", "details", "get_activity_details")
                if need_splits:
                    _download("splits.json", "splits", "get_activity_splits")
            except _AbortError:
                return act_failures

            label = f"{str(act.get('startTimeLocal', 'unknown'))[:10]} {act.get('activityName', 'unnamed')} ({aid})"
            suffix = ""
            if did:
                suffix += f" +{'+'.join(did)}"
            if failed_parts:
                suffix += f" (failed: {', '.join(failed_parts)})"
            if not suffix:
                suffix = " (cached)"
            _status(f"  [{i}/{len(valid)}] {label}{suffix}")
            return act_failures

        if pending:
            if workers == 1 or len(pending) == 1:
                for item in pending:
                    if pool.abort_event.is_set():
                        break
                    failures += _process_activity(item)
            else:
                with ThreadPoolExecutor(max_workers=min(workers, len(pending))) as ex:
                    futures = [ex.submit(_process_activity, item) for item in pending]
                    for fut in as_completed(futures):
                        if fut.cancelled():
                            continue
                        failures += fut.result()
                        if pool.abort_event.is_set():
                            for f in futures:
                                f.cancel()

            if pool.abort_exc is not None:
                raise click.ClickException(pool.abort_msg or str(pool.abort_exc)) from pool.abort_exc

        dest = data_dir / "activities" if is_all else data_dir / "activities" / activity_type
        _status(f"Done. {len(valid)} activities in {dest}"
                + (f"; {failures} download(s) failed." if failures else "."))
        if failures:
            ctx.exit(1)
