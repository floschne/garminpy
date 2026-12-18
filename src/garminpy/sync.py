"""Incremental day-to-day sync planning and single-pool execution."""

from __future__ import annotations

import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from garminpy.activities import sport_label, store_bucket_for_activity
from garminpy.cli_fetch import (
    DEFAULT_DELAY,
    DEFAULT_RETRIES,
    DEFAULT_WORKERS,
    REFETCH_DAYS,
    _AbortError,
    _FetchPool,
    _status,
    cached_metric,
    is_empty_payload,
    merge_activity_bucket,
)
from garminpy.daily import compute_daily_brief
from garminpy.metrics import (
    DEFAULT_RANGE_CHUNK_DAYS,
    RANGE_METRICS,
    fetch_metric,
    fetch_metric_range,
)
from garminpy.store import MISSING, atomic_write_json, list_dates, metric_path, read_json, save

DEFAULT_NEW_METRIC_DAYS = 7
DEFAULT_MAX_GAP_DAYS = 30
DEFAULT_NEW_ACTIVITY_DAYS = 14


@dataclass
class MetricSyncWindow:
    metric: str
    start_date: date
    end_date: date
    dates_to_fetch: list[date] = field(default_factory=list)
    cached_days: int = 0
    batched: bool = False
    estimated_requests: int = 0


@dataclass
class SyncPlan:
    today: date
    metrics: list[MetricSyncWindow] = field(default_factory=list)
    include_activities: bool = True
    activity_type: str = "all"
    activity_from: date | None = None
    activity_to: date | None = None
    estimated_metric_requests: int = 0
    total_cached_metric_days: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "today": self.today.isoformat(),
            "metrics": [
                {
                    "metric": w.metric,
                    "start_date": w.start_date.isoformat(),
                    "end_date": w.end_date.isoformat(),
                    "days_to_fetch": len(w.dates_to_fetch),
                    "cached_days": w.cached_days,
                    "batched": w.batched,
                    "estimated_requests": w.estimated_requests,
                }
                for w in self.metrics
            ],
            "include_activities": self.include_activities,
            "activity_type": self.activity_type,
            "activity_from": self.activity_from.isoformat() if self.activity_from else None,
            "activity_to": self.activity_to.isoformat() if self.activity_to else None,
            "estimated_metric_requests": self.estimated_metric_requests,
            "total_cached_metric_days": self.total_cached_metric_days,
        }


@dataclass
class SyncSummary:
    synced_at: str
    today: str
    metrics_requested: int
    metrics_fetched: int
    metrics_skipped: int
    metrics_failed: int
    updated_metric_days: list[str] = field(default_factory=list)
    activities_listed: int = 0
    new_activities: list[dict] = field(default_factory=list)
    activities_failed: int = 0
    new_health_flags: list[dict] = field(default_factory=list)
    daily_brief: dict[str, Any] = field(default_factory=dict)
    dashboard_path: str | None = None


def _last_valid_metric_date(metric: str, data_dir: Path) -> date | None:
    for d in reversed(list_dates(metric, data_dir)):
        val = read_json(metric_path(metric, d, base=data_dir), default=MISSING, warn=False)
        if not is_empty_payload(val):
            return d
    return None


def _stored_activity_ids_and_latest_date(data_dir: Path) -> tuple[set[str], date | None]:
    root = Path(data_dir) / "activities"
    ids: set[str] = set()
    latest: date | None = None
    if not root.is_dir():
        return ids, latest
    for sub in sorted(root.iterdir()):
        if not sub.is_dir():
            continue
        lst = read_json(sub / "list.json", default=None, warn=False)
        if not isinstance(lst, list):
            continue
        for item in lst:
            if not isinstance(item, dict) or item.get("activityId") is None:
                continue
            ids.add(str(item["activityId"]))
            st = str(item.get("startTimeLocal") or "")[:10]
            if len(st) == 10:
                try:
                    d = date.fromisoformat(st)
                    if latest is None or d > latest:
                        latest = d
                except ValueError:
                    pass
    return ids, latest


def plan_sync(
    data_dir: Path,
    *,
    metrics: list[str],
    today: date | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    lookback_days: int = REFETCH_DAYS,
    default_days: int = DEFAULT_NEW_METRIC_DAYS,
    max_gap_days: int = DEFAULT_MAX_GAP_DAYS,
    include_metrics: bool = True,
    include_activities: bool = True,
    activity_type: str = "all",
    force: bool = False,
) -> SyncPlan:
    """Compute an incremental catch-up plan from the store's high-water marks."""
    ref_today = today or date.today()
    end_d = to_date or ref_today
    lookback = max(1, int(lookback_days))
    refetch_cutoff = ref_today - timedelta(days=lookback - 1)
    earliest_cap = end_d - timedelta(days=max(1, int(max_gap_days)) - 1)

    windows: list[MetricSyncWindow] = []
    est_metric_reqs = 0
    total_cached = 0

    if include_metrics:
        for m in metrics:
            if from_date is not None:
                start_d = from_date
            else:
                last_d = _last_valid_metric_date(m, data_dir)
                if last_d is not None:
                    # Catch up from last stored day (or lookback window), capped by max_gap_days
                    start_d = max(earliest_cap, min(last_d, refetch_cutoff))
                else:
                    start_d = end_d - timedelta(days=max(1, int(default_days)) - 1)
            if start_d > end_d:
                start_d = end_d

            n_days = (end_d - start_d).days + 1
            all_dates = [start_d + timedelta(days=i) for i in range(n_days)]
            to_fetch: list[date] = []
            cached_cnt = 0
            for d in all_dates:
                if not force and d < refetch_cutoff:
                    val = cached_metric(m, d, data_dir, today=ref_today, force=False, warn=False)
                    if val is not MISSING:
                        cached_cnt += 1
                        continue
                to_fetch.append(d)

            batched = (m in RANGE_METRICS) and len(to_fetch) > 1
            if not to_fetch:
                reqs = 0
            elif batched:
                span = (to_fetch[-1] - to_fetch[0]).days + 1
                reqs = max(1, math.ceil(span / DEFAULT_RANGE_CHUNK_DAYS))
            else:
                reqs = len(to_fetch)

            est_metric_reqs += reqs
            total_cached += cached_cnt
            windows.append(
                MetricSyncWindow(
                    metric=m,
                    start_date=start_d,
                    end_date=end_d,
                    dates_to_fetch=to_fetch,
                    cached_days=cached_cnt,
                    batched=batched,
                    estimated_requests=reqs,
                )
            )

    act_from: date | None = None
    act_to: date | None = None
    if include_activities:
        act_to = end_d
        if from_date is not None:
            act_from = from_date
        else:
            _, latest_act = _stored_activity_ids_and_latest_date(data_dir)
            if latest_act is not None:
                act_from = max(
                    earliest_cap,
                    min(latest_act - timedelta(days=1), end_d - timedelta(days=lookback)),
                )
            else:
                act_from = end_d - timedelta(days=DEFAULT_NEW_ACTIVITY_DAYS - 1)
        if act_from > act_to:
            act_from = act_to

    return SyncPlan(
        today=ref_today,
        metrics=windows,
        include_activities=include_activities,
        activity_type=activity_type,
        activity_from=act_from,
        activity_to=act_to,
        estimated_metric_requests=est_metric_reqs,
        total_cached_metric_days=total_cached,
    )


def format_sync_plan(plan: SyncPlan, *, workers: int = DEFAULT_WORKERS, delay: float = DEFAULT_DELAY) -> str:
    lines = [f"Sync plan (as of {plan.today}):"]
    for w in plan.metrics:
        mode = " [batched]" if w.batched else ""
        lines.append(
            f"  {w.metric:<20} {w.start_date}..{w.end_date}: "
            f"{len(w.dates_to_fetch)} day(s) ({w.estimated_requests} req{mode}, {w.cached_days} cached)"
        )
    if plan.include_activities and plan.activity_from and plan.activity_to:
        lines.append(
            f"  activities ({plan.activity_type}): {plan.activity_from}..{plan.activity_to} "
            "(1 list + 2 per uncached activity)"
        )
    est_s = int(round(plan.estimated_metric_requests * delay / max(1, workers))) if delay > 0 else 0
    eta = f", metrics ~{est_s}s" if est_s > 0 else ""
    lines.append(
        f"Total estimated metric requests: {plan.estimated_metric_requests} "
        f"({plan.total_cached_metric_days} cached day(s); {workers} worker(s){eta})."
    )
    return "\n".join(lines)


def _new_activity_summary(bucket: str, act: dict) -> dict:
    dist_m = act.get("distance")
    dist_km = round(float(dist_m) / 1000.0, 2) if isinstance(dist_m, (int, float)) and dist_m > 0 else None
    dur_s = act.get("duration")
    dur_out = round(float(dur_s), 0) if isinstance(dur_s, (int, float)) and dur_s > 0 else None
    avg_hr = act.get("averageHR")
    load = act.get("activityTrainingLoad")
    return {
        "id": str(act["activityId"]),
        "date": str(act.get("startTimeLocal") or "")[:10],
        "name": act.get("activityName") or "unnamed",
        "sport": bucket,
        "sport_label": sport_label(bucket),
        "distance_km": dist_km,
        "duration_s": dur_out,
        "avg_hr_bpm": round(float(avg_hr), 1) if isinstance(avg_hr, (int, float)) and avg_hr > 0 else None,
        "training_load": round(float(load), 0) if isinstance(load, (int, float)) and load > 0 else None,
    }


def run_sync(
    client,
    plan: SyncPlan,
    data_dir: Path,
    *,
    workers: int = DEFAULT_WORKERS,
    retries: int = DEFAULT_RETRIES,
    delay: float = DEFAULT_DELAY,
    force: bool = False,
) -> SyncSummary:
    """Execute a ``SyncPlan`` using a single shared ``_FetchPool`` and return a structured delta."""
    data_dir = Path(data_dir)
    pool = _FetchPool(client, workers=workers, retries=retries, delay=delay)

    metrics_requested = sum(len(w.dates_to_fetch) for w in plan.metrics)
    metrics_fetched = 0
    metrics_failed = 0
    updated_days_set: set[str] = set()

    # 1. Range-batched metrics first (few requests, high leverage)
    per_day_tasks: list[tuple[str, date]] = []
    for w in plan.metrics:
        if not w.dates_to_fetch:
            continue
        if w.batched:
            r_start, r_end = w.dates_to_fetch[0], w.dates_to_fetch[-1]
            try:
                by_day = pool.call(
                    lambda c, m=w.metric, s=r_start, e=r_end: fetch_metric_range(c, m, s, e),
                    f"{w.metric}/{r_start}..{r_end}",
                )
            except _AbortError:
                raise RuntimeError(pool.abort_msg or str(pool.abort_exc)) from pool.abort_exc
            except Exception as e:
                _status(f"Range fetch failed for {w.metric} ({e}); falling back to per-day fetch.")
                by_day = None

            if by_day is not None:
                for d in w.dates_to_fetch:
                    if d in by_day:
                        save(w.metric, d, by_day[d], base=data_dir)
                        metrics_fetched += 1
                        updated_days_set.add(d.isoformat())
                _status(
                    f"Synced {w.metric} {r_start}..{r_end} (batched: {len(by_day)}/{len(w.dates_to_fetch)} day(s))"
                )
                continue
        for d in w.dates_to_fetch:
            per_day_tasks.append((w.metric, d))

    # 2. All per-day metric requests in ONE shared worker pool
    def _do_metric(item: tuple[str, date]) -> tuple[str, date, str]:
        m, d = item
        try:
            payload = pool.call(lambda c: fetch_metric(c, m, d), f"{m}/{d}")
        except _AbortError:
            return (m, d, "aborted")
        except Exception as e:
            _status(f"Error fetching {m} for {d}: {e}")
            return (m, d, "failed")
        save(m, d, payload, base=data_dir)
        return (m, d, "ok")

    if per_day_tasks:
        if workers == 1 or len(per_day_tasks) == 1:
            for task in per_day_tasks:
                if pool.abort_event.is_set():
                    break
                _, d, st = _do_metric(task)
                if st == "ok":
                    metrics_fetched += 1
                    updated_days_set.add(d.isoformat())
                elif st == "failed":
                    metrics_failed += 1
        else:
            with ThreadPoolExecutor(max_workers=min(workers, len(per_day_tasks))) as ex:
                futs = [ex.submit(_do_metric, t) for t in per_day_tasks]
                for fut in as_completed(futs):
                    if fut.cancelled():
                        continue
                    _, d, st = fut.result()
                    if st == "ok":
                        metrics_fetched += 1
                        updated_days_set.add(d.isoformat())
                    elif st == "failed":
                        metrics_failed += 1
                    if pool.abort_event.is_set():
                        for f in futs:
                            f.cancel()

        if pool.abort_exc is not None:
            raise RuntimeError(pool.abort_msg or str(pool.abort_exc)) from pool.abort_exc

        _status(
            f"Metrics synced: {metrics_fetched}/{metrics_requested} fetched"
            + (f", {plan.total_cached_metric_days} cached" if plan.total_cached_metric_days else "")
            + (f", {metrics_failed} failed" if metrics_failed else "")
            + "."
        )

    # 3. Activities incremental catch-up (reusing the same _FetchPool)
    activities_listed = 0
    new_activities: list[dict] = []
    activities_failed = 0

    if plan.include_activities and plan.activity_from and plan.activity_to:
        pre_ids, _ = _stored_activity_ids_and_latest_date(data_dir)
        is_all = plan.activity_type.strip().lower() == "all"
        api_type = None if is_all else plan.activity_type

        _status(
            f"Syncing {'all' if is_all else plan.activity_type} activities "
            f"{plan.activity_from}..{plan.activity_to}..."
        )
        try:
            fetched_acts = pool.call(
                lambda c: c.get_activities_by_date(
                    plan.activity_from.isoformat(),
                    plan.activity_to.isoformat(),
                    activitytype=api_type,
                ),
                f"{plan.activity_type} activities",
                jitter=False,
            )
        except _AbortError:
            raise RuntimeError(pool.abort_msg or str(pool.abort_exc)) from pool.abort_exc

        by_bucket: dict[str, list[dict]] = {}
        valid: list[tuple[str, dict]] = []
        for act in fetched_acts or []:
            if not isinstance(act, dict) or act.get("activityId") is None:
                continue
            bucket = store_bucket_for_activity(act) if is_all else plan.activity_type
            by_bucket.setdefault(bucket, []).append(act)
            valid.append((bucket, act))
            if str(act["activityId"]) not in pre_ids:
                new_activities.append(_new_activity_summary(bucket, act))

        activities_listed = len(valid)
        if not is_all and not by_bucket:
            by_bucket[plan.activity_type] = []
        for bucket, b_acts in sorted(by_bucket.items()):
            merge_activity_bucket(data_dir, bucket, b_acts)

        def _needs(path: Path) -> bool:
            return True if force else is_empty_payload(read_json(path, default=MISSING, warn=False))

        pending: list[tuple[str, dict, bool, bool]] = []
        for bucket, act in valid:
            aid = str(act["activityId"])
            act_dir = data_dir / "activities" / bucket / aid
            atomic_write_json(act_dir / "summary.json", act)
            need_d = _needs(act_dir / "details.json")
            need_s = _needs(act_dir / "splits.json")
            if need_d or need_s:
                pending.append((bucket, act, need_d, need_s))

        def _dl_activity(item: tuple[str, dict, bool, bool]) -> int:
            bucket, act, need_d, need_s = item
            aid = str(act["activityId"])
            act_dir = data_dir / "activities" / bucket / aid
            fails = 0
            for need, fname, part, method_name in (
                (need_d, "details.json", "details", "get_activity_details"),
                (need_s, "splits.json", "splits", "get_activity_splits"),
            ):
                if not need:
                    continue
                try:
                    data = pool.call(lambda c, m=method_name: getattr(c, m)(aid), f"{part}/{aid}")
                    atomic_write_json(act_dir / fname, data)
                except _AbortError:
                    return fails
                except Exception as e:
                    _status(f"  Warning: could not fetch {fname} for {aid}: {e}")
                    fails += 1
            return fails

        if pending:
            if workers == 1 or len(pending) == 1:
                for item in pending:
                    if pool.abort_event.is_set():
                        break
                    activities_failed += _dl_activity(item)
            else:
                with ThreadPoolExecutor(max_workers=min(workers, len(pending))) as ex:
                    futs = [ex.submit(_dl_activity, item) for item in pending]
                    for fut in as_completed(futs):
                        if fut.cancelled():
                            continue
                        activities_failed += fut.result()
                        if pool.abort_event.is_set():
                            for f in futs:
                                f.cancel()

            if pool.abort_exc is not None:
                raise RuntimeError(pool.abort_msg or str(pool.abort_exc)) from pool.abort_exc

        _status(
            f"Activities synced: {activities_listed} checked, {len(new_activities)} new"
            + (f", {activities_failed} part(s) failed" if activities_failed else "")
            + "."
        )

    brief = compute_daily_brief(data_dir, today=plan.today)
    brief_dict = asdict(brief)

    return SyncSummary(
        synced_at=datetime.now().isoformat(timespec="seconds"),
        today=plan.today.isoformat(),
        metrics_requested=metrics_requested,
        metrics_fetched=metrics_fetched,
        metrics_skipped=plan.total_cached_metric_days,
        metrics_failed=metrics_failed,
        updated_metric_days=sorted(updated_days_set),
        activities_listed=activities_listed,
        new_activities=new_activities,
        activities_failed=activities_failed,
        new_health_flags=list(brief.readiness.active_flags),
        daily_brief=brief_dict,
    )
