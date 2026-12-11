"""`garminpy sync`: fast incremental day-to-day download, delta brief, and optional dashboard refresh."""

from __future__ import annotations

import webbrowser
from datetime import date, timedelta
from pathlib import Path

import click

from garminpy.cli_common import DATE, data_dir_of, emit, get_authed_client, json_option
from garminpy.cli_fetch import (
    DEFAULT_DELAY,
    DEFAULT_RETRIES,
    DEFAULT_WORKERS,
    REFETCH_DAYS,
    _network_options,
)
from garminpy.export import export_bundle
from garminpy.metrics import resolve_metrics
from garminpy.store import list_metrics
from garminpy.sync import (
    DEFAULT_MAX_GAP_DAYS,
    DEFAULT_NEW_METRIC_DAYS,
    format_sync_plan,
    plan_sync,
    run_sync,
)
from garminpy.ui import build_dashboard_file

DEFAULT_UI_OUT = Path("garminpy-dashboard.html")
DEFAULT_UI_DAYS = 180


def register(root: click.Group) -> None:
    @root.command("sync")
    @click.option("--metrics", default="core", show_default=True,
                  help="Metrics to sync: 'core' (8 analytics metrics), 'stored', 'all', or comma-separated list.")
    @click.option("--type", "-T", "activity_type", default="all", show_default=True,
                  help="Activity type(s) to sync: 'all' or sport name.")
    @click.option("--lookback", type=click.IntRange(min=1, max=14), default=REFETCH_DAYS, show_default=True,
                  help="Recent days always refreshed (default: 2 = today and yesterday).")
    @click.option("--max-gap", "max_gap_days", type=click.IntRange(min=1, max=365),
                  default=DEFAULT_MAX_GAP_DAYS, show_default=True,
                  help="Cap automatic catch-up window per metric (days).")
    @click.option("--from", "-f", "from_date", type=DATE, default=None,
                  help="Override automatic catch-up start date (YYYY-MM-DD).")
    @click.option("--to", "-t", "to_date", type=DATE, default=None,
                  help="End date (YYYY-MM-DD, default: today).")
    @click.option("--dry-run", is_flag=True,
                  help="Show planned catch-up windows and estimated API requests without hitting the network.")
    @click.option("--skip-fetch", is_flag=True, help="Skip fetching daily health metrics.")
    @click.option("--skip-activities", is_flag=True, help="Skip fetching activities.")
    @click.option("--force", is_flag=True, help="Re-download cached metric days and activity details/splits.")
    @click.option("--ui", "rebuild_ui", is_flag=True,
                  help="Atomically rebuild the offline HTML dashboard after syncing.")
    @click.option("-o", "--out", "out", type=click.Path(path_type=Path), default=None,
                  help="Dashboard output path (implies --ui; default: garminpy-dashboard.html).")
    @click.option("--ui-from", "ui_from", type=DATE, default=None,
                  help="Start date for rebuilt dashboard (default: --ui-days before --to).")
    @click.option("--ui-days", type=click.IntRange(min=1, max=3650), default=DEFAULT_UI_DAYS, show_default=True,
                  help="Window length (days) for rebuilt dashboard when --ui-from is omitted.")
    @click.option("--ref-pace", default="5:50", show_default=True,
                  help="Reference pace (m:ss per km) for normalised running HR in dashboard.")
    @click.option("--open", "open_browser", is_flag=True,
                  help="Open rebuilt dashboard in a browser (implies --ui).")
    @_network_options
    @json_option
    @click.pass_context
    def sync_cmd(
        ctx: click.Context,
        metrics: str,
        activity_type: str,
        lookback: int,
        max_gap_days: int,
        from_date: date | None,
        to_date: date | None,
        dry_run: bool,
        skip_fetch: bool,
        skip_activities: bool,
        force: bool,
        rebuild_ui: bool,
        out: Path | None,
        ui_from: date | None,
        ui_days: int,
        ref_pace: str,
        open_browser: bool,
        workers: int,
        retries: int,
        delay: float,
        as_json: bool,
    ) -> None:
        """Incrementally sync new Garmin data, compute daily guardrails, and optionally refresh the dashboard.

        Auto-detects per-metric and activity high-water marks from the local store,
        fetches only the core analytics metrics by default, range-batches body_battery,
        and runs all downloads through one shared worker pool. Non-interactive by default.
        """
        data_dir = data_dir_of(ctx)
        today = to_date or date.today()
        if from_date and from_date > today:
            raise click.ClickException(f"--from ({from_date}) cannot be after --to ({today}).")

        try:
            metric_list = [] if skip_fetch else resolve_metrics(metrics, stored=list_metrics(data_dir))
        except ValueError as e:
            raise click.ClickException(str(e)) from e

        do_ui = bool(rebuild_ui or out is not None or open_browser)
        ui_out = out or DEFAULT_UI_OUT
        ref_s = 350.0
        if do_ui:
            try:
                m_str, s_str = ref_pace.split(":")
                ref_s = int(m_str) * 60 + int(s_str)
            except ValueError:
                raise click.BadParameter("use m:ss, e.g. 5:50", param_hint="--ref-pace")

        plan = plan_sync(
            data_dir,
            metrics=metric_list,
            today=today,
            from_date=from_date,
            to_date=today,
            lookback_days=lookback,
            default_days=DEFAULT_NEW_METRIC_DAYS,
            max_gap_days=max_gap_days,
            include_metrics=not skip_fetch,
            include_activities=not skip_activities,
            activity_type=activity_type,
            force=force,
        )

        if dry_run:
            emit(
                plan.to_dict(),
                as_json,
                lambda: click.echo(format_sync_plan(plan, workers=workers, delay=delay)),
                command="sync",
                from_date=from_date,
                to_date=today,
                type_=activity_type,
                count=1,
            )
            return

        need_network = (plan.estimated_metric_requests > 0) or plan.include_activities
        client = get_authed_client(ctx) if need_network else None

        try:
            summary = run_sync(
                client,
                plan,
                data_dir,
                workers=workers,
                retries=retries,
                delay=delay,
                force=force,
            )
        except RuntimeError as e:
            raise click.ClickException(str(e)) from e

        if do_ui:
            dash_from = ui_from or (today - timedelta(days=ui_days))
            bundle = export_bundle(
                data_dir,
                activity_type="all",
                from_date=dash_from,
                to_date=today,
                ref_pace_s_per_km=ref_s,
                today=today,
            )
            written = build_dashboard_file(bundle, ui_out, force=True)
            summary.dashboard_path = str(written.resolve())
            click.echo(
                f"Updated dashboard -> {written} ({len(bundle.get('activities', []))} activities, "
                f"{len(bundle.get('health', []))} health days)",
                err=True,
            )
            if open_browser:
                webbrowser.open(written.resolve().as_uri())

        def text() -> None:
            rd = summary.daily_brief.get("readiness") or {}
            gr = summary.daily_brief.get("guardrails") or {}
            click.echo(
                f"Sync complete ({summary.today}): {summary.metrics_fetched}/{summary.metrics_requested} metric day(s), "
                f"{len(summary.new_activities)} new activity(ies)."
            )
            if rd.get("headline"):
                click.echo(f"Readiness [{str(rd.get('status', 'unknown')).upper()}]: {rd['headline']}")
            if gr.get("long_run_cap_km"):
                click.echo(f"Long-run 110% cap: {gr['long_run_cap_km']} km")
            for act in summary.new_activities:
                dist = f" {act['distance_km']} km" if act.get("distance_km") else ""
                click.echo(f"  + {act['date']} {act['name']} ({act['sport_label']}{dist})")
            if summary.daily_brief.get("recommended_coach_mode") == "macro":
                click.echo("Coach note: macro coaching refresh recommended (run `garminpy coach context`).")
            if summary.dashboard_path:
                click.echo(f"Dashboard: {summary.dashboard_path}")

        emit(
            summary,
            as_json,
            text,
            command="sync",
            from_date=from_date,
            to_date=today,
            type_=activity_type,
            count=1,
        )

        if summary.metrics_failed or summary.activities_failed:
            ctx.exit(1)
