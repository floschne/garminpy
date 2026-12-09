"""`garminpy init`: guided setup that fetches data, prepares coach storage, and builds the dashboard."""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import click

from garminpy.cli_common import DATE, confirm_overwrite, data_dir_of, token_dir_of
from garminpy.cli_fetch import DEFAULT_DELAY, DEFAULT_RETRIES, DEFAULT_WORKERS, cached_metric
from garminpy.coach import list_reports
from garminpy.metrics import list_available
from garminpy.store import MISSING

DEFAULT_INIT_DAYS = 30


def _is_interactive(yes: bool) -> bool:
    return (not yes) and sys.stdin.isatty() and sys.stdout.isatty()


def _parse_metrics(raw: str) -> list[str]:
    avail = list_available()
    if raw.strip().lower() == "all":
        return avail
    chosen = [m.strip() for m in raw.split(",") if m.strip()]
    unknown = [m for m in chosen if m not in avail]
    if unknown:
        raise click.ClickException(
            f"Unknown metric(s): {', '.join(unknown)}. Valid: all or {', '.join(avail)}"
        )
    return chosen


def _count_metric_requests(
    metric_list: list[str],
    end_d: date,
    days: int,
    data_dir: Path,
    *,
    today: date,
    force: bool,
) -> tuple[int, int]:
    """Return ``(to_fetch, cached)`` daily metric request counts."""
    all_dates = [end_d - timedelta(days=i) for i in range(days)]
    to_fetch = 0
    cached = 0
    for m in metric_list:
        for d in all_dates:
            if cached_metric(m, d, data_dir, today=today, force=force, warn=False) is MISSING:
                to_fetch += 1
            else:
                cached += 1
    return to_fetch, cached


def _format_request_estimate(
    metric_to_fetch: int,
    metric_cached: int,
    *,
    include_metrics: bool,
    include_activities: bool,
    workers: int,
    delay: float,
) -> str:
    """Format a concise estimate of API requests before starting downloads."""
    parts: list[str] = []
    if include_metrics:
        m_part = f"{metric_to_fetch:,} daily metric request(s)"
        if metric_cached:
            m_part += f" ({metric_cached:,} cached)"
        parts.append(m_part)
    if include_activities:
        parts.append("1 activity list + 2 per uncached activity")
    summary = " + ".join(parts)
    rate = f"{workers} worker(s), ~{delay:g}s delay"
    if metric_to_fetch > 0 and delay > 0:
        est_s = int(round(metric_to_fetch * delay / max(1, workers)))
        if est_s >= 60:
            mins, secs = divmod(est_s, 60)
            eta = f"~{mins}m {secs}s" if secs else f"~{mins}m"
        else:
            eta = f"~{est_s}s"
        return f"Estimated API requests: {summary} ({rate}; metrics {eta})."
    return f"Estimated API requests: {summary} ({rate})."


def register(root: click.Group) -> None:
    @root.command("init")
    @click.option("--from", "-f", "from_date", type=DATE, default=None,
                  help=f"Start date for backfill (default: {DEFAULT_INIT_DAYS} days ago).")
    @click.option("--to", "-t", "to_date", type=DATE, default=None,
                  help="End date for backfill (default: today).")
    @click.option("--metrics", default="all", show_default=True,
                  help="Daily metrics to fetch: 'all' or comma-separated list.")
    @click.option("--type", "-T", "activity_type", default="all", show_default=True,
                  help="Activity type(s) to fetch: 'all' or sport name.")
    @click.option("--workers", "-w", type=click.IntRange(1, 16), default=DEFAULT_WORKERS, show_default=True,
                  help="Parallel download workers.")
    @click.option("--retries", type=click.IntRange(0, 10), default=DEFAULT_RETRIES, show_default=True,
                  help="Max retries on rate-limit/transient errors.")
    @click.option("--delay", type=click.FloatRange(0.0, 30.0), default=DEFAULT_DELAY, show_default=True,
                  help="Mean jitter delay (seconds) between requests.")
    @click.option("--out", "-o", type=click.Path(path_type=Path),
                  default=Path("garminpy-dashboard.html"), show_default=True,
                  help="Output path for the offline HTML dashboard.")
    @click.option("--force", is_flag=True,
                  help="Re-download cached data and overwrite existing dashboard without prompting.")
    @click.option("--yes", "-y", is_flag=True,
                  help="Skip interactive prompts and proceed with flag/default values.")
    @click.option("--skip-fetch", is_flag=True, help="Skip fetching daily health metrics.")
    @click.option("--skip-activities", is_flag=True, help="Skip fetching activities.")
    @click.option("--skip-ui", is_flag=True, help="Skip building the HTML dashboard.")
    @click.option("--open", "open_browser", is_flag=True, help="Open the dashboard in a browser when done.")
    @click.pass_context
    def init_cmd(
        ctx: click.Context,
        from_date: date | None,
        to_date: date | None,
        metrics: str,
        activity_type: str,
        workers: int,
        retries: int,
        delay: float,
        out: Path,
        force: bool,
        yes: bool,
        skip_fetch: bool,
        skip_activities: bool,
        skip_ui: bool,
        open_browser: bool,
    ) -> None:
        """Download Garmin history, prepare coaching storage, and build the local dashboard.

        Interactive by default: checks dashboard overwrite up front, prompts for date
        range and scope, displays the estimated API request count, and asks to proceed.
        Pass --yes (and optionally --force) for non-interactive runs.
        """
        interactive = _is_interactive(yes)
        today = date.today()
        end_d = to_date or today
        start_d = from_date or (end_d - timedelta(days=DEFAULT_INIT_DAYS))

        allow_overwrite = False
        if interactive and not skip_ui:
            allow_overwrite = confirm_overwrite(
                out,
                force=force,
                label="dashboard file",
                allow_prompt=True,
            )

        if interactive:
            click.echo("garminpy setup — press Enter to accept defaults:", err=True)
            start_d = click.prompt("  Start date (YYYY-MM-DD)", default=start_d, type=DATE, err=True)
            end_d = click.prompt("  End date (YYYY-MM-DD)", default=end_d, type=DATE, err=True)
            if not skip_fetch:
                metrics = click.prompt("  Daily metrics ('all' or comma-separated)", default=metrics, err=True)
            if not skip_activities:
                activity_type = click.prompt("  Activity sports ('all' or sport name)", default=activity_type, err=True)
            if not force:
                force = click.confirm("  Force re-download cached data?", default=False, err=True)

        if start_d > end_d:
            raise click.ClickException(f"Start date ({start_d}) cannot be after end date ({end_d}).")

        metric_list = [] if skip_fetch else _parse_metrics(metrics)
        days = (end_d - start_d).days + 1
        data_dir = data_dir_of(ctx)
        token_dir = token_dir_of(ctx)

        # Check dashboard overwrite up front before any auth or downloads.
        if not interactive and not skip_ui:
            allow_overwrite = confirm_overwrite(
                out,
                force=force,
                label="dashboard file",
                allow_prompt=False,
            )

        # Show estimated API request count before starting downloads.
        if not (skip_fetch and skip_activities):
            metric_to_fetch, metric_cached = (
                _count_metric_requests(metric_list, end_d, days, data_dir, today=today, force=force)
                if not skip_fetch
                else (0, 0)
            )
            click.echo(
                _format_request_estimate(
                    metric_to_fetch,
                    metric_cached,
                    include_metrics=not skip_fetch,
                    include_activities=not skip_activities,
                    workers=workers,
                    delay=delay,
                ),
                err=True,
            )
            if interactive and not click.confirm("Proceed with download?", default=True, err=True):
                raise click.ClickException("Aborted.")

        # 1. Verify authentication when any network download is requested
        if not (skip_fetch and skip_activities):
            from garminpy.client import get_client

            try:
                get_client(token_dir)
                click.echo(f"[1/4] Garmin auth OK ({token_dir})", err=True)
            except Exception as e:
                if interactive and click.confirm(f"Garmin auth unavailable ({e}). Run login now?", default=True, err=True):
                    auth_grp = root.commands.get("auth")
                    login_cmd = auth_grp.commands.get("login") if isinstance(auth_grp, click.Group) else None
                    if login_cmd is None:
                        raise click.ClickException("auth login command unavailable.") from e
                    ctx.invoke(login_cmd)
                else:
                    raise click.ClickException(f"Garmin authentication required ({e}). Run `garminpy auth login`.") from e
        else:
            click.echo("[1/4] Skipping auth check (offline mode)", err=True)

        # 2. Fetch daily health metrics
        if not skip_fetch:
            fetch_cmd = root.commands["fetch"]
            click.echo(f"[2/4] Fetching {len(metric_list)} daily metric(s) for {start_d}..{end_d} ({days} days)...", err=True)
            for m in metric_list:
                ctx.invoke(
                    fetch_cmd,
                    metric=m,
                    cdate=end_d,
                    days=days,
                    do_save=True,
                    do_print=False,
                    force=force,
                    workers=workers,
                    retries=retries,
                    delay=delay,
                )
        else:
            click.echo("[2/4] Skipping daily metric fetch", err=True)

        # 3. Fetch activities + details + splits
        if not skip_activities:
            acts_cmd = root.commands["activities"]
            click.echo(f"[3/4] Fetching '{activity_type}' activities from {start_d}..{end_d}...", err=True)
            ctx.invoke(
                acts_cmd,
                from_date=start_d,
                to_date=end_d,
                activity_type=activity_type,
                details=True,
                splits=True,
                force=force,
                workers=workers,
                retries=retries,
                delay=delay,
            )
        else:
            click.echo("[3/4] Skipping activities fetch", err=True)

        # 4. Prepare coach directory & build offline dashboard
        coach_dir = data_dir / "coach"
        coach_dir.mkdir(parents=True, exist_ok=True)
        existing_reports = list_reports(data_dir)
        if existing_reports:
            sports_cnt = len({r["sport"] for r in existing_reports})
            click.echo(
                f"[4/4] Coach store ready ({coach_dir}): {len(existing_reports)} version(s) across {sports_cnt} sport(s).",
                err=True,
            )
        else:
            click.echo(
                f"[4/4] Coach store prepared at {coach_dir}. "
                "To add AI coaching reports, invoke the `sports-coach` skill in your coding agent.",
                err=True,
            )

        if not skip_ui:
            ui_grp = root.commands["ui"]
            build_cmd = ui_grp.commands["build"]
            ctx.invoke(
                build_cmd,
                out=out,
                from_date=start_d,
                to_date=end_d,
                activity_type="all",
                ref_pace="5:50",
                open_browser=open_browser,
                force=allow_overwrite,
            )
