"""Zero-token deterministic daily readiness, guardrails, coach freshness, and agent context builder."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from garminpy.activities import Activity, load_activities, sport_label
from garminpy.coach import (
    load_all_report_versions,
    load_checkins,
    load_context,
    load_notes,
    normalize_sport_key,
)
from garminpy.health import HealthDay, HealthFlag, daily_health, health_flags
from garminpy.load import current_garmin_load, garmin_load_series
from garminpy.recovery import recovery_series
from garminpy.stats import summarize, weekly, zones
from garminpy.store import DEFAULT_DATA_DIR
from garminpy.tendon import detect_spikes, tendon_series

# Parameterized coaching cadence & guardrail defaults (evidence-grounded, overridable).
DEFAULT_MACRO_CADENCE_DAYS = 14
DEFAULT_ACTIVE_CADENCE_DAYS = 7
DEFAULT_ACTIVE_SESSIONS_THRESHOLD = 5
DEFAULT_LONG_RUN_FACTOR = 1.10
DEFAULT_SHORT_SLEEP_H = 6.5
DEFAULT_HRV_DROP_PCT = -8.0


def _r(x: float | None, nd: int = 1) -> float | None:
    return None if x is None else round(float(x), nd)


def _mean(vals: list[float]) -> float | None:
    return sum(vals) / len(vals) if vals else None


@dataclass
class ReadinessSignal:
    date: str | None = None
    status: str = "unknown"  # "green" | "yellow" | "red" | "unknown"
    headline: str = "Insufficient recent overnight health data"
    hrv_ms: float | None = None
    hrv_7d_ms: float | None = None
    hrv_28d_ms: float | None = None
    hrv_delta_pct: float | None = None
    rhr_bpm: float | None = None
    rhr_7d_bpm: float | None = None
    rhr_delta_bpm: float | None = None
    sleep_h: float | None = None
    sleep_7d_h: float | None = None
    readiness_score: float | None = None
    body_battery_charged: float | None = None
    active_flags: list[dict] = field(default_factory=list)


@dataclass
class GuardrailStatus:
    long_run_cap_km: float | None = None
    longest_run_30d_km: float | None = None
    recent_spike_runs: list[dict] = field(default_factory=list)
    days_since_last_run: int | None = None
    latest_acwr: float | None = None
    acwr_status: str | None = None
    load_7d: float | None = None
    load_28d_weekly_avg: float | None = None
    sessions_7d: int = 0
    hours_7d: float = 0.0


@dataclass
class CoachFreshness:
    sport: str
    latest_version_id: str | None = None
    generated_at: str | None = None
    period_to: str | None = None
    days_behind: int | None = None
    new_activities_since: int = 0
    refresh_recommended: bool = False
    refresh_reasons: list[str] = field(default_factory=list)


@dataclass
class DailyBrief:
    as_of: str
    readiness: ReadinessSignal
    guardrails: GuardrailStatus
    recent_activities: list[dict] = field(default_factory=list)
    coach_freshness: list[CoachFreshness] = field(default_factory=list)
    recommended_coach_mode: str = "daily"  # "daily" | "macro"
    active_priorities: list[str] = field(default_factory=list)
    next_week_focus: str | None = None
    latest_checkin_date: str | None = None
    latest_note: dict | None = None


def _compute_readiness(
    days: list[HealthDay],
    flags: list[HealthFlag],
    *,
    as_of: date,
    short_sleep_h: float = DEFAULT_SHORT_SLEEP_H,
    hrv_drop_pct: float = DEFAULT_HRV_DROP_PCT,
) -> ReadinessSignal:
    recent_window = [h for h in days if date.fromisoformat(h.date) <= as_of]
    # Latest day with at least one key overnight signal
    latest: HealthDay | None = None
    for h in reversed(recent_window):
        if any(
            v is not None
            for v in (h.hrv_last_night_ms, h.rhr_bpm, h.sleep_h, h.readiness_score, h.body_battery_charged)
        ):
            latest = h
            break

    if latest is None:
        return ReadinessSignal()

    ref_d = date.fromisoformat(latest.date)
    d7 = [h for h in recent_window if ref_d - timedelta(days=6) <= date.fromisoformat(h.date) <= ref_d]
    d28 = [h for h in recent_window if ref_d - timedelta(days=27) <= date.fromisoformat(h.date) <= ref_d]

    hrv_7 = _mean([h.hrv_last_night_ms for h in d7 if h.hrv_last_night_ms is not None])
    hrv_28 = _mean([h.hrv_last_night_ms for h in d28 if h.hrv_last_night_ms is not None])
    rhr_7 = _mean([h.rhr_bpm for h in d7 if h.rhr_bpm is not None])
    rhr_28 = _mean([h.rhr_bpm for h in d28 if h.rhr_bpm is not None])
    sleep_7 = _mean([h.sleep_h for h in d7 if h.sleep_h is not None])

    hrv_delta_pct = None
    if hrv_7 is not None and hrv_28 is not None and hrv_28 > 0:
        hrv_delta_pct = (hrv_7 - hrv_28) / hrv_28 * 100.0
    elif latest.hrv_last_night_ms is not None and hrv_28 is not None and hrv_28 > 0:
        hrv_delta_pct = (latest.hrv_last_night_ms - hrv_28) / hrv_28 * 100.0

    rhr_delta = None
    rhr_base = rhr_28 if rhr_28 is not None else rhr_7
    if latest.rhr_bpm is not None and rhr_base is not None:
        rhr_delta = latest.rhr_bpm - rhr_base

    flag_cutoff = ref_d - timedelta(days=2)
    active_flags = [
        f for f in flags if flag_cutoff <= date.fromisoformat(f.date) <= ref_d
    ]
    flag_kinds = {f.kind for f in active_flags}

    # Traffic-light logic grounded in multi-day trend-over-noise principles
    reasons: list[str] = []
    if "multi_day" in flag_kinds:
        status = "red"
        headline = "Recovery alert — multi-day elevated RHR & suppressed HRV"
    elif (
        rhr_delta is not None
        and rhr_delta >= 4.0
        and hrv_delta_pct is not None
        and hrv_delta_pct <= -12.0
    ):
        status = "red"
        headline = f"Recovery alert — RHR +{rhr_delta:.0f} bpm with HRV {hrv_delta_pct:.0f}% vs 28d"
    else:
        if "hrv_low" in flag_kinds:
            reasons.append("HRV dip")
        if "rhr_elevated" in flag_kinds:
            reasons.append("elevated RHR")
        if hrv_delta_pct is not None and hrv_delta_pct <= hrv_drop_pct:
            reasons.append(f"7d HRV {hrv_delta_pct:.0f}% vs 28d")
        if latest.sleep_h is not None and latest.sleep_h < short_sleep_h:
            reasons.append(f"short sleep ({latest.sleep_h:.1f}h)")
        if "sleep_fragmented" in flag_kinds:
            reasons.append("fragmented sleep")

        if reasons:
            status = "yellow"
            headline = "Caution — " + ", ".join(reasons[:3])
        else:
            status = "green"
            parts = []
            if latest.hrv_last_night_ms is not None:
                parts.append(f"HRV {latest.hrv_last_night_ms:.0f} ms")
            if latest.rhr_bpm is not None:
                parts.append(f"RHR {latest.rhr_bpm:.0f} bpm")
            if latest.sleep_h is not None:
                parts.append(f"sleep {latest.sleep_h:.1f}h")
            headline = "Ready — " + (", ".join(parts) if parts else "overnight markers within baseline")

    return ReadinessSignal(
        date=latest.date,
        status=status,
        headline=headline,
        hrv_ms=_r(latest.hrv_last_night_ms, 0),
        hrv_7d_ms=_r(hrv_7, 1),
        hrv_28d_ms=_r(hrv_28, 1),
        hrv_delta_pct=_r(hrv_delta_pct, 1),
        rhr_bpm=_r(latest.rhr_bpm, 0),
        rhr_7d_bpm=_r(rhr_7, 1),
        rhr_delta_bpm=_r(rhr_delta, 1),
        sleep_h=_r(latest.sleep_h, 2),
        sleep_7d_h=_r(sleep_7, 2),
        readiness_score=_r(latest.readiness_score, 0),
        body_battery_charged=_r(latest.body_battery_charged, 0),
        active_flags=[asdict(f) for f in active_flags],
    )


def _compute_guardrails(
    all_acts: list[Activity],
    base: Path,
    *,
    as_of: date,
    long_run_factor: float = DEFAULT_LONG_RUN_FACTOR,
) -> GuardrailStatus:
    acts_upto = [a for a in all_acts if a.date <= as_of]
    w7_start = as_of - timedelta(days=6)
    w28_start = as_of - timedelta(days=27)
    w30_start = as_of - timedelta(days=29)

    acts_7 = [a for a in acts_upto if a.date >= w7_start]
    acts_28 = [a for a in acts_upto if a.date >= w28_start]

    load_7 = sum(a.training_load for a in acts_7 if a.training_load is not None)
    has_load_7 = any(a.training_load is not None for a in acts_7)
    load_28 = sum(a.training_load for a in acts_28 if a.training_load is not None)
    has_load_28 = any(a.training_load is not None for a in acts_28)
    hours_7 = sum((a.duration_s or 0.0) for a in acts_7) / 3600.0

    runs = [a for a in acts_upto if a.sport == "running"]
    runs_30 = [a for a in runs if a.date >= w30_start and a.distance_km > 0]
    longest_30 = max((a.distance_km for a in runs_30), default=None)
    long_run_cap = (longest_30 * long_run_factor) if longest_30 is not None else None
    days_since_run = (as_of - runs[-1].date).days if runs else None

    recent_spikes: list[dict] = []
    if runs:
        t_series = tendon_series(runs, to_date=as_of)
        spikes = detect_spikes(runs, t_series, from_date=w7_start, to_date=as_of)
        for sp in spikes:
            if sp.kind == "long_run_jump":
                recent_spikes.append(asdict(sp))

    g_series = garmin_load_series(base, to_date=as_of, today=as_of)
    cur_g = current_garmin_load(g_series)
    latest_acwr = cur_g.acwr if (cur_g and not cur_g.stale) else None
    acwr_status = cur_g.status if (cur_g and not cur_g.stale) else None

    return GuardrailStatus(
        long_run_cap_km=_r(long_run_cap, 1),
        longest_run_30d_km=_r(longest_30, 1),
        recent_spike_runs=recent_spikes,
        days_since_last_run=days_since_run,
        latest_acwr=_r(latest_acwr, 2),
        acwr_status=acwr_status,
        load_7d=_r(load_7, 0) if has_load_7 else None,
        load_28d_weekly_avg=_r(load_28 / 4.0, 0) if has_load_28 else None,
        sessions_7d=len(acts_7),
        hours_7d=round(hours_7, 2),
    )


def _activity_digest(a: Activity) -> dict:
    return {
        "id": a.id,
        "date": a.date.isoformat(),
        "name": a.name,
        "sport": a.sport,
        "sport_label": sport_label(a.sport),
        "activity_type": a.activity_type,
        "distance_km": _r(a.distance_km, 2) if a.distance_km > 0 else None,
        "duration_s": _r(a.duration_s, 0) if a.duration_s > 0 else None,
        "elevation_gain_m": _r(a.elevation_gain, 0) if a.elevation_gain else None,
        "avg_hr_bpm": _r(a.avg_hr, 1),
        "max_hr_bpm": _r(a.max_hr, 0),
        "avg_power_w": _r(a.avg_power, 0),
        "norm_power_w": _r(a.norm_power, 0),
        "training_load": _r(a.training_load, 0),
        "aerobic_te": _r(a.training_effect_aerobic, 1),
        "vo2max": _r(a.vo2max, 1),
    }


def _evaluate_coach_freshness(
    all_reports: dict[str, list[dict]],
    all_acts: list[Activity],
    flags: list[HealthFlag],
    guardrails: GuardrailStatus,
    *,
    as_of: date,
    macro_cadence_days: int = DEFAULT_MACRO_CADENCE_DAYS,
    active_cadence_days: int = DEFAULT_ACTIVE_CADENCE_DAYS,
    active_sessions_threshold: int = DEFAULT_ACTIVE_SESSIONS_THRESHOLD,
) -> list[CoachFreshness]:
    keys = sorted(all_reports.keys())
    if "all" not in keys:
        keys.insert(0, "all")

    out: list[CoachFreshness] = []
    for sport_key in keys:
        vers = all_reports.get(sport_key) or []
        if not vers:
            scoped = all_acts if sport_key == "all" else [
                a for a in all_acts if a.sport == sport_key or a.activity_type == sport_key
            ]
            reasons = ["No macro coaching report stored yet"] if scoped else []
            out.append(
                CoachFreshness(
                    sport=sport_key,
                    new_activities_since=len(scoped),
                    refresh_recommended=bool(scoped),
                    refresh_reasons=reasons,
                )
            )
            continue

        latest = vers[0]
        p_to_str = latest.get("period_to") or (str(latest.get("generated_at") or "")[:10] or None)
        p_to: date | None = None
        if p_to_str:
            try:
                p_to = date.fromisoformat(p_to_str[:10])
            except ValueError:
                p_to = None

        days_behind = max(0, (as_of - p_to).days) if p_to is not None else None
        if sport_key == "all":
            scoped_acts = all_acts
        else:
            scoped_acts = [a for a in all_acts if a.sport == sport_key or a.activity_type == sport_key]
        new_acts = sum(1 for a in scoped_acts if p_to is None or a.date > p_to)

        reasons = []
        if days_behind is not None and days_behind >= macro_cadence_days:
            reasons.append(f"{days_behind} days since last macro review")
        elif (
            days_behind is not None
            and days_behind >= active_cadence_days
            and new_acts >= active_sessions_threshold
        ):
            reasons.append(f"{new_acts} new sessions over {days_behind} days since last review")

        recent_multi = [
            f for f in flags
            if f.kind == "multi_day"
            and (p_to is None or date.fromisoformat(f.date) > p_to)
            and date.fromisoformat(f.date) >= as_of - timedelta(days=3)
        ]
        if recent_multi:
            reasons.append("Multi-day recovery alert active (elevated RHR + suppressed HRV)")

        if sport_key in ("all", "running") and guardrails.recent_spike_runs:
            post_spikes = [
                sp for sp in guardrails.recent_spike_runs
                if p_to is None or date.fromisoformat(str(sp["date"])) > p_to
            ]
            if post_spikes:
                reasons.append("Single-session long-run spike (>110% of 30d max)")

        out.append(
            CoachFreshness(
                sport=sport_key,
                latest_version_id=latest.get("version_id"),
                generated_at=latest.get("generated_at"),
                period_to=p_to.isoformat() if p_to else None,
                days_behind=days_behind,
                new_activities_since=new_acts,
                refresh_recommended=bool(reasons),
                refresh_reasons=reasons,
            )
        )
    return out


def compute_daily_brief(
    base: Path = DEFAULT_DATA_DIR,
    *,
    today: date | None = None,
    macro_cadence_days: int = DEFAULT_MACRO_CADENCE_DAYS,
    active_cadence_days: int = DEFAULT_ACTIVE_CADENCE_DAYS,
    active_sessions_threshold: int = DEFAULT_ACTIVE_SESSIONS_THRESHOLD,
    long_run_factor: float = DEFAULT_LONG_RUN_FACTOR,
) -> DailyBrief:
    """Compute a zero-token deterministic daily readiness, guardrails, and staleness brief."""
    as_of = today or date.today()
    health_start = as_of - timedelta(days=60)
    h_days = daily_health(base, from_date=health_start, to_date=as_of)
    h_flags = health_flags(h_days) if h_days else []

    readiness = _compute_readiness(h_days, h_flags, as_of=as_of)
    all_acts = load_activities("all", base, to_date=as_of)
    guardrails = _compute_guardrails(all_acts, base, as_of=as_of, long_run_factor=long_run_factor)

    recent_cutoff = as_of - timedelta(days=2)
    recent_acts = [
        _activity_digest(a)
        for a in reversed(all_acts)
        if recent_cutoff <= a.date <= as_of
    ]

    all_reports = load_all_report_versions(base)
    freshness = _evaluate_coach_freshness(
        all_reports,
        all_acts,
        h_flags,
        guardrails,
        as_of=as_of,
        macro_cadence_days=macro_cadence_days,
        active_cadence_days=active_cadence_days,
        active_sessions_threshold=active_sessions_threshold,
    )

    all_fresh = next((f for f in freshness if f.sport == "all"), None)
    rec_mode = "macro" if (all_fresh and all_fresh.refresh_recommended) else "daily"

    active_priorities: list[str] = []
    next_week_focus: str | None = None
    all_vers = all_reports.get("all") or []
    if all_vers:
        ov = (all_vers[0].get("overview") or {}).get("intermediate") or (
            all_vers[0].get("overview") or {}
        ).get("beginner") or {}
        if isinstance(ov.get("top_priorities"), list):
            active_priorities = [str(x) for x in ov["top_priorities"]]
        if isinstance(ov.get("next_week_focus"), str):
            next_week_focus = ov["next_week_focus"]

    checkins = load_checkins(base, days=30, today=as_of)
    notes = load_notes(base, days=14, today=as_of)

    return DailyBrief(
        as_of=as_of.isoformat(),
        readiness=readiness,
        guardrails=guardrails,
        recent_activities=recent_acts,
        coach_freshness=freshness,
        recommended_coach_mode=rec_mode,
        active_priorities=active_priorities,
        next_week_focus=next_week_focus,
        latest_checkin_date=checkins[0]["date"] if checkins else None,
        latest_note=notes[0] if notes else None,
    )


def _macro_digest(rep: dict | None) -> dict | None:
    if not rep:
        return None
    ov = (rep.get("overview") or {}).get("intermediate") or (rep.get("overview") or {}).get("beginner") or {}
    return {
        "sport": rep.get("sport"),
        "version_id": rep.get("version_id"),
        "generated_at": rep.get("generated_at"),
        "model": rep.get("model"),
        "period_from": rep.get("period_from"),
        "period_to": rep.get("period_to"),
        "headline": ov.get("headline"),
        "top_priorities": ov.get("top_priorities") or [],
        "next_week_focus": ov.get("next_week_focus"),
        "dimensions": [
            {
                "id": d.get("id"),
                "title": d.get("title"),
                "status": d.get("status"),
                "key_metrics": d.get("key_metrics") or [],
            }
            for d in (rep.get("dimensions") or [])
        ],
    }


def build_coach_context(
    base: Path = DEFAULT_DATA_DIR,
    *,
    mode: str = "auto",
    sport: str = "all",
    days: int = 14,
    today: date | None = None,
) -> dict[str, Any]:
    """Assemble a single token-efficient coaching context bundle for daily or macro reviews."""
    as_of = today or date.today()
    sport_key = normalize_sport_key(sport)
    brief = compute_daily_brief(base, today=as_of)

    sport_fresh = next((f for f in brief.coach_freshness if f.sport == sport_key), None)
    if sport_fresh is None:
        sport_fresh = next((f for f in brief.coach_freshness if f.sport == "all"), None)
    recommended = "macro" if (sport_fresh and sport_fresh.refresh_recommended) else "daily"
    effective_mode = recommended if mode == "auto" else mode

    all_reports = load_all_report_versions(base)
    active_rep = (all_reports.get(sport_key) or all_reports.get("all") or [None])[0]

    recent_from = as_of - timedelta(days=max(1, days) - 1)
    recent_acts_objs = load_activities(sport_key, base, from_date=recent_from, to_date=as_of)
    recent_acts = [_activity_digest(a) for a in reversed(recent_acts_objs)]

    ctx: dict[str, Any] = {
        "as_of": as_of.isoformat(),
        "sport": sport_key,
        "requested_mode": mode,
        "recommended_mode": recommended,
        "effective_mode": effective_mode,
        "daily_brief": asdict(brief),
        "athlete_context": load_context(base),
        "recent_notes": load_notes(base, days=max(14, days), today=as_of),
        "recent_checkins": load_checkins(base, days=14, today=as_of)[:7],
        "active_macro_report": _macro_digest(active_rep),
        "recent_activities": recent_acts,
    }

    if effective_mode == "macro":
        macro_from = as_of - timedelta(days=180)
        macro_acts = load_activities(sport_key, base, from_date=macro_from, to_date=as_of)
        summ = summarize(macro_acts)
        wks = weekly(macro_acts)
        zns = zones(macro_acts)
        h_days = daily_health(base, from_date=as_of - timedelta(days=90), to_date=as_of)
        h_flags = health_flags(h_days) if h_days else []
        rec_days = recovery_series(base, from_date=as_of - timedelta(days=30), to_date=as_of, today=as_of)

        macro_block: dict[str, Any] = {
            "period_from": macro_from.isoformat(),
            "period_to": as_of.isoformat(),
            "summary": asdict(summ) if summ else None,
            "weekly": [asdict(w) for w in wks[-16:]],
            "zones": [asdict(z) for z in zns],
            "health_flags_90d": [asdict(f) for f in h_flags[-30:]],
            "recovery_30d": [asdict(r) for r in rec_days[-14:]],
        }

        if sport_key in ("all", "running"):
            all_runs = load_activities("running", base, to_date=as_of)
            if all_runs:
                t_ser = tendon_series(all_runs, from_date=macro_from, to_date=as_of)
                t_spikes = detect_spikes(all_runs, t_ser, from_date=macro_from, to_date=as_of)
                g_load = garmin_load_series(base, from_date=as_of - timedelta(days=30), to_date=as_of, today=as_of)
                macro_block["running_signals"] = {
                    "tendon_spikes": [asdict(s) for s in t_spikes[-10:]],
                    "garmin_load_recent": [asdict(g) for g in g_load[-7:]],
                }
        ctx["macro_analytics"] = macro_block

    return ctx
