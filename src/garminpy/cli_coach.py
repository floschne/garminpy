"""`garminpy coach` commands: save, list, and inspect versioned AI sports-coaching reports."""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import click

from garminpy.cli_common import DATE, confirm_overwrite, data_dir_of, emit, json_option
from garminpy.coach import (
    LEVELS,
    checkin_path,
    coach_path,
    list_reports,
    load_checkin,
    load_checkins,
    load_context,
    load_notes,
    load_report,
    normalize_sport_key,
    prepare_checkin,
    prepare_report,
    save_checkin,
    save_context,
    save_note,
    save_report,
)
from garminpy.daily import build_coach_context


def register(root: click.Group) -> None:
    @root.group()
    def coach() -> None:
        """Manage versioned multi-level sports-coaching reports shown in the dashboard UI."""

    @coach.command("save")
    @click.argument("sport", default="all")
    @click.option("--in", "-i", "in_path", type=str, required=True,
                  help="Path to coaching report JSON file, or '-' to read from stdin.")
    @click.option("--model", "-m", default=None,
                  help="Human-readable model name that generated the report (overrides JSON 'model').")
    @click.option("--harness", default=None,
                  help="Agent harness that generated the report, e.g. Antigravity, Claude Code, Cursor.")
    @click.option("--force", "-f", is_flag=True,
                  help="Overwrite an identical existing coaching report version without prompting.")
    @click.pass_context
    def coach_save(ctx, sport: str, in_path: str, model: str | None, harness: str | None, force: bool) -> None:
        """Validate and save a versioned coaching report JSON for SPORT ('all', 'running', 'cycling', ...)."""
        try:
            key = normalize_sport_key(sport)
        except ValueError as e:
            raise click.ClickException(str(e)) from e

        try:
            raw = sys.stdin.read() if in_path == "-" else Path(in_path).read_text(encoding="utf-8")
            payload = json.loads(raw)
        except OSError as e:
            raise click.ClickException(f"Could not read {in_path}: {e}") from e
        except json.JSONDecodeError as e:
            raise click.ClickException(f"Invalid JSON in {in_path}: {e}") from e

        if not isinstance(payload, dict):
            raise click.ClickException("Report root must be a JSON object.")

        prepared = prepare_report(key, payload, model=model, harness=harness)
        base = data_dir_of(ctx)
        target = coach_path(key, base, version_id=prepared["version_id"])
        allow_overwrite = confirm_overwrite(
            target,
            force=force,
            label=f"coaching report version '{prepared['version_id']}' for '{key}'",
            allow_prompt=(in_path != "-"),
        )

        try:
            out = save_report(key, prepared, base=base, model=model, harness=harness, force=allow_overwrite)
        except (ValueError, FileExistsError) as e:
            raise click.ClickException(str(e)) from e

        click.echo(f"Saved coaching report for '{key}' ({prepared['version_id']}) -> {out}", err=True)
        click.echo(str(out))

    @coach.command("list")
    @click.option("--latest-only", is_flag=True, help="Show only the latest version per sport.")
    @json_option
    @click.pass_context
    def coach_list(ctx, latest_only: bool, as_json: bool) -> None:
        """List stored coaching report versions."""
        rows = list_reports(data_dir_of(ctx), latest_only=latest_only)

        def text():
            for r in rows:
                mark = "*" if r.get("is_latest") else " "
                span = ""
                if r.get("period_from") or r.get("period_to"):
                    span = f" ({r.get('period_from') or '?'}..{r.get('period_to') or '?'})"
                who = ""
                if r.get("model"):
                    who = f"  by {r['model']}" + (f" ({r['harness']})" if r.get("harness") else "")
                vid = r.get("version_id") or "-"
                click.echo(
                    f"{mark} {r['sport']:<14} {vid:<30} {r['dimensions']} dims{span}{who}"
                )

        emit(rows, as_json, text, command="coach list", empty_msg="No stored coaching reports.")

    @coach.command("show")
    @click.argument("sport", default="all")
    @click.option("--version", "-v", default=None,
                  help="Specific version id (or unique substring); defaults to latest.")
    @click.option("--level", "-l", type=click.Choice(LEVELS, case_sensitive=False),
                  default="intermediate", show_default=True,
                  help="Audience level for text output.")
    @json_option
    @click.pass_context
    def coach_show(ctx, sport: str, version: str | None, level: str, as_json: bool) -> None:
        """Display a stored coaching report (latest or specific version)."""
        try:
            rep = load_report(sport, base=data_dir_of(ctx), version=version)
        except ValueError as e:
            raise click.ClickException(str(e)) from e
        if rep is None:
            hint = f" version '{version}'" if version else ""
            raise click.ClickException(f"No coaching report stored for '{sport}'{hint}.")

        def text():
            ov = (rep.get("overview") or {}).get(level, {})
            click.echo(f"=== {rep.get('sport_label', sport)} Coaching Report ({level.title()}) ===")
            if rep.get("version_id"):
                click.echo(f"Version: {rep['version_id']}")
            if rep.get("period_from") or rep.get("period_to"):
                click.echo(f"Period: {rep.get('period_from') or '?'} .. {rep.get('period_to') or '?'}")
            if rep.get("model"):
                click.echo(
                    f"Model: {rep['model']}" + (f" ({rep['harness']})" if rep.get("harness") else "")
                )
            click.echo(f"\n{ov.get('headline', '')}\n{ov.get('executive_summary', '')}\n")
            if ov.get("top_priorities"):
                click.echo("Top priorities:")
                for i, p in enumerate(ov["top_priorities"], 1):
                    click.echo(f"  {i}. {p}")
            if ov.get("next_week_focus"):
                click.echo(f"\nNext-week focus: {ov['next_week_focus']}")
            for dim in rep.get("dimensions") or []:
                dl = (dim.get("levels") or {}).get(level, {})
                click.echo(f"\n--- {dim.get('title')} [{dim.get('status', 'info').upper()}] ---")
                click.echo(f"{dl.get('headline', '')}\n{dl.get('summary', '')}")
                for f in dl.get("findings") or []:
                    click.echo(f"  • {f}")
                for rec in dl.get("recommendations") or []:
                    click.echo(f"  → {rec}")

        emit(rep, as_json, text, command="coach show", type_=sport, count=1)

    @coach.command("context")
    @click.option("--mode", "-m", type=click.Choice(["auto", "daily", "macro"], case_sensitive=False),
                  default="auto", show_default=True,
                  help="Context depth: 'auto' chooses daily vs macro based on staleness/triggers.")
    @click.option("--sport", "-s", default="all", show_default=True,
                  help="Target sport scope ('all', 'running', 'cycling', ...).")
    @click.option("--days", "-n", type=click.IntRange(min=1, max=90), default=14, show_default=True,
                  help="Days of recent activities and notes to include.")
    @json_option
    @click.pass_context
    def coach_context(ctx, mode: str, sport: str, days: int, as_json: bool) -> None:
        """Build a single-call coaching context bundle (readiness, guardrails, notes, history)."""
        try:
            payload = build_coach_context(data_dir_of(ctx), mode=mode.lower(), sport=sport, days=days)
        except ValueError as e:
            raise click.ClickException(str(e)) from e

        def text():
            b = payload["daily_brief"]
            rd = b["readiness"]
            gr = b["guardrails"]
            click.echo(f"=== Coach Context ({payload['sport']}) as of {payload['as_of']} ===")
            click.echo(f"Recommended mode: {payload['recommended_mode']} (effective: {payload['effective_mode']})")
            click.echo(f"Readiness [{rd['status'].upper()}]: {rd['headline']}")
            if gr.get("long_run_cap_km"):
                click.echo(f"Long-run 110% cap: {gr['long_run_cap_km']} km (30d max {gr['longest_run_30d_km']} km)")
            if gr.get("latest_acwr") is not None:
                click.echo(f"Garmin ACWR: {gr['latest_acwr']} ({gr.get('acwr_status') or 'n/a'})")
            click.echo(f"Recent activities ({days}d): {len(payload['recent_activities'])}")
            for f in b.get("coach_freshness") or []:
                status = "REFRESH DUE" if f["refresh_recommended"] else "up to date"
                reasons = "; ".join(f["refresh_reasons"]) if f["refresh_reasons"] else ""
                click.echo(f"  Report [{f['sport']}]: {status}" + (f" ({reasons})" if reasons else ""))

        emit(payload, as_json, text, command="coach context", type_=sport, count=1)

    # ── Tier 1: Daily Check-Ins ──────────────────────────────────────────────

    @coach.group("checkin")
    def coach_checkin() -> None:
        """Manage Tier 1 daily check-ins and post-workout session debriefs."""

    @coach_checkin.command("save")
    @click.option("--in", "-i", "in_path", type=str, required=True,
                  help="Path to check-in JSON file, or '-' to read from stdin.")
    @click.option("--date", "-d", "cdate", type=DATE, default=None,
                  help="Check-in date (YYYY-MM-DD). Overrides JSON 'date'; defaults to JSON or today.")
    @click.option("--model", "-m", default=None, help="Human-readable model name.")
    @click.option("--harness", default=None, help="Agent harness name.")
    @click.option("--force", "-f", is_flag=True, help="Overwrite an existing check-in for the same date.")
    @click.pass_context
    def checkin_save(ctx, in_path: str, cdate: date | None, model: str | None, harness: str | None, force: bool) -> None:
        """Validate and save a Tier 1 daily check-in."""
        try:
            raw = sys.stdin.read() if in_path == "-" else Path(in_path).read_text(encoding="utf-8")
            payload = json.loads(raw)
        except OSError as e:
            raise click.ClickException(f"Could not read {in_path}: {e}") from e
        except json.JSONDecodeError as e:
            raise click.ClickException(f"Invalid JSON in {in_path}: {e}") from e

        if not isinstance(payload, dict):
            raise click.ClickException("Check-in root must be a JSON object.")

        try:
            prepared = prepare_checkin(payload, cdate=cdate, model=model, harness=harness)
        except ValueError as e:
            raise click.ClickException(str(e)) from e

        base = data_dir_of(ctx)
        target = checkin_path(prepared["date"], base)
        allow_overwrite = confirm_overwrite(
            target,
            force=force,
            label=f"daily check-in for '{prepared['date']}'",
            allow_prompt=(in_path != "-"),
        )
        try:
            out = save_checkin(prepared, base=base, model=model, harness=harness, force=allow_overwrite)
        except (ValueError, FileExistsError) as e:
            raise click.ClickException(str(e)) from e

        click.echo(f"Saved daily check-in for {prepared['date']} -> {out}", err=True)
        click.echo(str(out))

    @coach_checkin.command("list")
    @click.option("--days", "-n", type=click.IntRange(min=1, max=365), default=30, show_default=True,
                  help="Show check-ins from the last N days.")
    @json_option
    @click.pass_context
    def checkin_list(ctx, days: int, as_json: bool) -> None:
        """List stored daily check-ins."""
        items = load_checkins(data_dir_of(ctx), days=days)

        def text():
            for c in items:
                deb = len(c.get("session_debriefs") or [])
                who = f"  by {c['model']}" if c.get("model") else ""
                click.echo(
                    f"{c['date']}  [{str(c.get('readiness', 'info')).upper():<6}]  "
                    f"{c.get('headline', '')}" + (f" ({deb} debrief)" if deb else "") + who
                )

        emit(items, as_json, text, command="coach checkin list", empty_msg="No stored daily check-ins.")

    @coach_checkin.command("show")
    @click.argument("cdate", default="latest")
    @click.option("--level", "-l", type=click.Choice(LEVELS, case_sensitive=False),
                  default="intermediate", show_default=True,
                  help="Audience level for text output when multi-level overrides exist.")
    @json_option
    @click.pass_context
    def checkin_show(ctx, cdate: str, level: str, as_json: bool) -> None:
        """Show the latest or a specific date's daily check-in."""
        try:
            item = load_checkin(cdate, data_dir_of(ctx))
        except ValueError as e:
            raise click.ClickException(str(e)) from e
        if item is None:
            raise click.ClickException(f"No daily check-in stored for '{cdate}'.")

        def text():
            lvl_block = (item.get("levels") or {}).get(level) or {}
            summary = lvl_block.get("summary") or item.get("summary", "")
            action = lvl_block.get("today_action") or item.get("today_action", "")
            click.echo(f"=== Daily Check-In {item['date']} [{str(item.get('readiness', 'info')).upper()}] ===")
            if item.get("model"):
                click.echo(f"Model: {item['model']}" + (f" ({item['harness']})" if item.get("harness") else ""))
            click.echo(f"\n{item.get('headline', '')}\n{summary}")
            click.echo(f"\nToday's action: {action}")
            if item.get("priority_alignment"):
                click.echo(f"Priority alignment: {item['priority_alignment']}")
            for d in item.get("session_debriefs") or []:
                click.echo(
                    f"\n  • [{str(d.get('verdict', 'info')).upper()}] {d.get('title') or d.get('activity_id')}: "
                    f"{d.get('summary', '')}"
                )
                if d.get("takeaway"):
                    click.echo(f"    → {d['takeaway']}")

        emit(item, as_json, text, command="coach checkin show", count=1)

    # ── Subjective Athlete Notes ─────────────────────────────────────────────

    @coach.command("note")
    @click.argument("text")
    @click.option("--date", "-d", "cdate", type=DATE, default=None, help="Note date (default: today).")
    @click.option("--rpe", type=click.IntRange(1, 10), default=None, help="Session or day RPE (1-10).")
    @click.option("--soreness", type=click.IntRange(1, 5), default=None, help="Muscle/tendon soreness (1-5).")
    @click.option("--energy", type=click.IntRange(1, 5), default=None, help="Subjective energy (1-5).")
    @click.option("--tag", "tags", multiple=True, help="Tag (repeatable, e.g. --tag niggle --tag travel).")
    @click.option("--activity", "activity_id", default=None, help="Optional Garmin activity ID to link.")
    @click.pass_context
    def coach_note(ctx, text: str, cdate: date | None, rpe: int | None, soreness: int | None,
                   energy: int | None, tags: tuple[str, ...], activity_id: str | None) -> None:
        """Record a lightweight subjective athlete note (feel, soreness, RPE, travel, illness)."""
        target_d = cdate or date.today()
        entry = {
            "text": text,
            "rpe": rpe,
            "soreness": soreness,
            "energy": energy,
            "tags": list(tags),
            "activity_id": activity_id,
        }
        try:
            out = save_note(target_d, entry, base=data_dir_of(ctx))
        except ValueError as e:
            raise click.ClickException(str(e)) from e
        click.echo(f"Saved note for {target_d} -> {out}", err=True)
        click.echo(str(out))

    @coach.command("notes")
    @click.option("--days", "-n", type=click.IntRange(min=1, max=365), default=14, show_default=True,
                  help="Show notes from the last N days.")
    @json_option
    @click.pass_context
    def coach_notes(ctx, days: int, as_json: bool) -> None:
        """List recent subjective athlete notes."""
        items = load_notes(data_dir_of(ctx), days=days)

        def text():
            for n in items:
                meta = []
                if n.get("rpe") is not None:
                    meta.append(f"RPE {n['rpe']}/10")
                if n.get("soreness") is not None:
                    meta.append(f"soreness {n['soreness']}/5")
                if n.get("energy") is not None:
                    meta.append(f"energy {n['energy']}/5")
                if n.get("tags"):
                    meta.append("#" + " #".join(n["tags"]))
                if n.get("activity_id"):
                    meta.append(f"act:{n['activity_id']}")
                suffix = f" ({', '.join(meta)})" if meta else ""
                click.echo(f"{n['date']}{suffix}: {n['text']}")

        emit(items, as_json, text, command="coach notes", empty_msg="No subjective notes recorded.")

    # ── Athlete Profile / Context ────────────────────────────────────────────

    @coach.group("profile")
    def coach_profile() -> None:
        """View or update local athlete context (goals, race dates, constraints, watchpoints)."""

    @coach_profile.command("show")
    @json_option
    @click.pass_context
    def profile_show(ctx, as_json: bool) -> None:
        """Show stored athlete context."""
        data = load_context(data_dir_of(ctx)) or {}

        def text():
            if data.get("goals"):
                click.echo("Goals:")
                for g in data["goals"]:
                    if isinstance(g, dict):
                        td = f" ({g['target_date']})" if g.get("target_date") else ""
                        click.echo(f"  • {g.get('name', g)}{td}")
                    else:
                        click.echo(f"  • {g}")
            if data.get("constraints"):
                click.echo("Constraints:")
                for c in data["constraints"]:
                    click.echo(f"  • {c}")
            if data.get("watchpoints"):
                click.echo("Injury / watchpoints:")
                for w in data["watchpoints"]:
                    click.echo(f"  • {w}")
            if data.get("preferred_level"):
                click.echo(f"Preferred level: {data['preferred_level']}")
            if data.get("updated_at"):
                click.echo(f"Updated: {data['updated_at']}")

        emit(data, as_json, text, command="coach profile show", empty_msg="No athlete profile configured yet.")

    @coach_profile.command("set")
    @click.option("--in", "-i", "in_path", type=str, default=None,
                  help="Replace/merge profile from a JSON file (or '-' for stdin).")
    @click.option("--goal", "goals", multiple=True, help="Add a training goal (repeatable).")
    @click.option("--race-date", "race_date", type=DATE, default=None,
                  help="Attach target race date to the added --goal.")
    @click.option("--constraint", "constraints", multiple=True,
                  help="Add a schedule/training constraint (repeatable).")
    @click.option("--watchpoint", "watchpoints", multiple=True,
                  help="Add an injury/niggle watchpoint (repeatable).")
    @click.option("--level", "preferred_level", type=click.Choice(LEVELS, case_sensitive=False),
                  default=None, help="Preferred default explanation level.")
    @click.pass_context
    def profile_set(ctx, in_path: str | None, goals: tuple[str, ...], race_date: date | None,
                    constraints: tuple[str, ...], watchpoints: tuple[str, ...],
                    preferred_level: str | None) -> None:
        """Update local athlete context stored at <data-dir>/coach/context.json."""
        base = data_dir_of(ctx)
        current = load_context(base) or {}
        if in_path is not None:
            try:
                raw = sys.stdin.read() if in_path == "-" else Path(in_path).read_text(encoding="utf-8")
                loaded = json.loads(raw)
            except (OSError, json.JSONDecodeError) as e:
                raise click.ClickException(f"Could not load profile JSON: {e}") from e
            if not isinstance(loaded, dict):
                raise click.ClickException("Profile JSON root must be an object.")
            current.update(loaded)

        if goals:
            existing_goals = list(current.get("goals") or [])
            for g in goals:
                item: dict = {"name": g.strip()}
                if race_date:
                    item["target_date"] = race_date.isoformat()
                existing_goals.append(item)
            current["goals"] = existing_goals
        if constraints:
            existing_c = list(current.get("constraints") or [])
            for c in constraints:
                if c.strip() and c.strip() not in existing_c:
                    existing_c.append(c.strip())
            current["constraints"] = existing_c
        if watchpoints:
            existing_w = list(current.get("watchpoints") or [])
            for w in watchpoints:
                if w.strip() and w.strip() not in existing_w:
                    existing_w.append(w.strip())
            current["watchpoints"] = existing_w
        if preferred_level:
            current["preferred_level"] = preferred_level.lower()

        if not current:
            raise click.ClickException("Nothing to save. Pass --goal, --constraint, --watchpoint, --level, or --in.")

        try:
            out = save_context(current, base)
        except ValueError as e:
            raise click.ClickException(str(e)) from e
        click.echo(f"Saved athlete profile -> {out}", err=True)
        click.echo(str(out))
