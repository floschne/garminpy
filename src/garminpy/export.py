"""Build the dashboard bundle (schema_version 1, see docs/design/primitives.md)."""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import date, datetime, timedelta
from pathlib import Path

from garminpy.activities import (
    Activity, load_activities, sport_label, sport_metric_mode,
)
from garminpy.coach import (
    load_all_report_versions,
    load_checkins,
    load_context,
    load_notes,
)
from garminpy.compare import run_report
from garminpy.daily import compute_daily_brief
from garminpy.health import daily_health
from garminpy.stats import weekly
from garminpy.store import DEFAULT_DATA_DIR, atomic_write_json, read_json

SCHEMA_VERSION = 1
EXPORT_CACHE_VERSION = 1
# Interval sessions leave only a few in-band samples (warm-up, recovery jogs), whose HR is
# inflated by the preceding reps; require ~10 min of steady running for hr_at_ref.
MIN_STEADY_SAMPLES = 300


def _file_sig(path: Path) -> list[int] | None:
    try:
        st = path.stat()
        return [int(st.st_mtime_ns), int(st.st_size)]
    except OSError:
        return None


def _export_cache_path(base: Path, store_dir: str, aid: str) -> Path:
    safe_dir = store_dir.replace("/", "_")
    return Path(base) / ".cache" / f"export_v{EXPORT_CACHE_VERSION}" / f"{safe_dir}_{aid}.json"


def _load_cached_derived(
    base: Path,
    store_dir: str,
    aid: str,
    *,
    sport: str,
    ref_pace_s_per_km: float | None,
    details_sig: list[int] | None,
    splits_sig: list[int] | None,
) -> dict | None:
    p = _export_cache_path(base, store_dir, aid)
    if not p.exists():
        return None
    cached = read_json(p, default=None, warn=False)
    if not isinstance(cached, dict):
        return None
    if cached.get("cache_version") != EXPORT_CACHE_VERSION:
        return None
    if cached.get("sport") != sport:
        return None
    if cached.get("details_sig") != details_sig or cached.get("splits_sig") != splits_sig:
        return None
    if sport == "running" and cached.get("ref_pace_s_per_km") != ref_pace_s_per_km:
        return None
    return cached


def _save_cached_derived(base: Path, store_dir: str, aid: str, payload: dict) -> None:
    try:
        atomic_write_json(_export_cache_path(base, store_dir, aid), payload)
    except OSError:
        pass


def _r(x, nd=1):
    return None if x is None else round(x, nd)


def _num(v, *, positive: bool = False):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    if positive and v <= 0:
        return None
    return float(v)


def _cycling_decoupling(aid: str, store_dir: str, base: Path) -> float | None:
    """Compute Power:HR aerobic decoupling (%) from cycling details.json (skipping first 10 min)."""
    p = Path(base) / "activities" / store_dir / str(aid) / "details.json"
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text())
    except (OSError, ValueError):
        return None
    idx = {m["key"]: m["metricsIndex"] for m in data.get("metricDescriptors") or [] if "key" in m}
    ip = idx.get("directPower")
    ih = idx.get("directHeartRate")
    it = idx.get("sumDuration") if "sumDuration" in idx else idx.get("sumElapsedDuration")
    if ip is None or ih is None or it is None:
        return None
    pts: list[tuple[float, float, float]] = []
    for row in data.get("activityDetailMetrics") or []:
        m = row.get("metrics") or []
        if max(ip, ih, it) >= len(m):
            continue
        t, pw, hr = m[it], m[ip], m[ih]
        if isinstance(t, (int, float)) and isinstance(pw, (int, float)) and isinstance(hr, (int, float)):
            if t >= 600 and pw > 0 and hr > 40:
                pts.append((float(t), float(pw), float(hr)))
    if len(pts) < 120:
        return None
    mid_t = (pts[0][0] + pts[-1][0]) / 2.0
    h1 = [q for q in pts if q[0] <= mid_t]
    h2 = [q for q in pts if q[0] > mid_t]
    if len(h1) < 40 or len(h2) < 40:
        return None
    ef1 = (sum(q[1] for q in h1) / len(h1)) / (sum(q[2] for q in h1) / len(h1))
    ef2 = (sum(q[1] for q in h2) / len(h2)) / (sum(q[2] for q in h2) / len(h2))
    if ef1 <= 0:
        return None
    return round((ef1 - ef2) / ef1 * 100.0, 1)


def _lap_splits(a: Activity) -> list[dict]:
    out = []
    for i, lap in enumerate(a.laps):
        dist_km = lap.distance_m / 1000 if lap.distance_m and lap.distance_m > 0 else None
        dur_s = lap.duration_s if lap.duration_s and lap.duration_s > 0 else None
        speed_kmh = (dist_km / (dur_s / 3600)) if dist_km and dur_s else None
        pace_s = lap.pace_min_per_km * 60 if lap.pace_min_per_km is not None else None
        out.append({
            "index": i,
            "distance_km": _r(dist_km, 2),
            "duration_s": _r(dur_s, 0),
            "gap_pace_s_per_km": _r(pace_s, 1),
            "speed_kmh": _r(speed_kmh, 1),
            "hr_bpm": _r(lap.avg_hr, 1),
            "power_w": _r(lap.avg_power, 0),
            "cadence_spm": _r(lap.avg_cadence, 0),
            "gct_ms": _r(lap.ground_contact_time, 0),
            "stride_cm": _r(lap.avg_stride_length, 1),
            "elevation_gain_m": _r(lap.elevation_gain, 0),
        })
    return out


def export_bundle(base: Path = DEFAULT_DATA_DIR, *, activity_type: str = "all",
                  from_date: date | None = None, to_date: date | None = None,
                  ref_pace_s_per_km: float = 350, today: date | None = None,
                  use_cache: bool = True, **steady_kwargs) -> dict:
    """Collect activities across selected sports, weekly volume and overnight health
    into one JSON-serialisable dict for ``ui.build_dashboard``."""
    today = today or date.today()
    to_date = to_date or today
    from_date = from_date or (to_date - timedelta(days=180))
    acts = load_activities(activity_type, base, from_date, to_date)
    can_cache = bool(use_cache and not steady_kwargs)

    activities = []
    sport_counts: Counter[str] = Counter()
    subtypes: dict[str, Counter[str]] = defaultdict(Counter)

    for a in acts:
        sport = a.sport
        sport_counts[sport] += 1
        subtypes[sport][a.activity_type] += 1

        dist_km = a.distance_km
        raw = a.raw or {}
        norm_p = _num(a.norm_power, positive=True)
        avg_p = _num(a.avg_power, positive=True)
        avg_hr = _num(a.avg_hr, positive=True)
        ef_w_bpm = ((norm_p or avg_p) / avg_hr) if (norm_p or avg_p) and avg_hr else None
        vi = (norm_p / avg_p) if norm_p and avg_p else None
        max_spd = _num(raw.get("maxSpeed"), positive=True)
        max_spd_kmh = max_spd * 3.6 if max_spd is not None else None
        mov_s = _num(a.moving_duration_s, positive=True) or _num(a.duration_s, positive=True)
        egain = _num(a.elevation_gain, positive=True)
        vam = (egain / (mov_s / 3600.0)) if egain and egain >= 50 and mov_s and mov_s >= 600 else None
        p_zones = [_r(_num(raw.get(f"powerTimeInZone_{z}")), 0) or 0 for z in range(1, 8)]
        hr_zones = [_r(a.hr_zones_seconds.get(z), 0) or 0 for z in range(1, 6)]

        hr_at_ref_bpm: float | None = None
        decoup: float | None = None
        splits_out: list[dict] | None = None

        if sport == "running":
            store_dir = a.store_type or "running"
            act_dir = Path(base) / "activities" / store_dir / str(a.id)
            d_sig = _file_sig(act_dir / "details.json")
            s_sig = _file_sig(act_dir / "splits.json")
            cached = (
                _load_cached_derived(
                    base, store_dir, a.id, sport="running",
                    ref_pace_s_per_km=ref_pace_s_per_km, details_sig=d_sig, splits_sig=s_sig,
                )
                if can_cache
                else None
            )
            if cached is not None:
                hr_at_ref_bpm = cached.get("hr_at_ref_bpm")
                decoup = cached.get("decoupling_pct")
                splits_out = cached.get("splits")
            else:
                rep = None
                try:
                    rep = run_report(a.id, store_dir, base, ref_pace_s_per_km=ref_pace_s_per_km, **steady_kwargs)
                except FileNotFoundError:
                    rep = None
                except Exception as e:  # one malformed activity must not kill the export
                    print(f"warning: skipping details of {a.id}: {e}", file=sys.stderr)
                    rep = None

                if rep and rep.splits:
                    splits_out = [
                        {
                            "index": s.index,
                            "distance_km": _r((s.end_m - s.start_m) / 1000, 2),
                            "gap_pace_s_per_km": _r(s.gap_pace_s_per_km),
                            "speed_kmh": _r(3600 / s.gap_pace_s_per_km, 1) if s.gap_pace_s_per_km else None,
                            "hr_bpm": _r(s.hr_bpm),
                            "power_w": _r(s.power_w, 0),
                            "cadence_spm": _r(s.cadence_spm, 0),
                            "gct_ms": _r(s.gct_ms, 0),
                            "stride_cm": _r(s.stride_cm),
                            "elevation_gain_m": _r(s.elevation_delta_m, 0),
                        }
                        for s in rep.splits
                    ]
                else:
                    splits_out = _lap_splits(a)
                hr_at_ref_bpm = (
                    _r(rep.steady.hr_at_ref_bpm)
                    if rep and rep.steady and rep.steady.n_samples >= MIN_STEADY_SAMPLES
                    else None
                )
                decoup = _r(rep.decoupling_pct) if rep else None
                if can_cache and d_sig is not None:
                    _save_cached_derived(
                        base, store_dir, a.id,
                        {
                            "cache_version": EXPORT_CACHE_VERSION,
                            "sport": "running",
                            "ref_pace_s_per_km": ref_pace_s_per_km,
                            "details_sig": d_sig,
                            "splits_sig": s_sig,
                            "hr_at_ref_bpm": hr_at_ref_bpm,
                            "decoupling_pct": decoup,
                            "splits": splits_out,
                        },
                    )
        else:
            splits_out = _lap_splits(a)
            if sport == "cycling" and avg_p and avg_hr and (a.duration_s or 0) >= 1800:
                store_dir = a.store_type or "cycling"
                act_dir = Path(base) / "activities" / store_dir / str(a.id)
                d_sig = _file_sig(act_dir / "details.json")
                cached = (
                    _load_cached_derived(
                        base, store_dir, a.id, sport="cycling",
                        ref_pace_s_per_km=None, details_sig=d_sig, splits_sig=None,
                    )
                    if can_cache
                    else None
                )
                if cached is not None:
                    decoup = cached.get("decoupling_pct")
                else:
                    decoup = _cycling_decoupling(a.id, store_dir, base)
                    if can_cache and d_sig is not None:
                        _save_cached_derived(
                            base, store_dir, a.id,
                            {
                                "cache_version": EXPORT_CACHE_VERSION,
                                "sport": "cycling",
                                "details_sig": d_sig,
                                "splits_sig": None,
                                "decoupling_pct": decoup,
                            },
                        )

        if splits_out is None:
            splits_out = _lap_splits(a)

        activities.append({
            "id": a.id,
            "date": a.date.isoformat(),
            "name": a.name,
            "sport": sport,
            "sport_label": sport_label(sport),
            "activity_type": a.activity_type,
            "activity_type_label": sport_label(a.activity_type),
            "distance_km": _r(dist_km, 2),
            "duration_s": _r(a.duration_s, 0),
            "elevation_gain_m": _r(a.elevation_gain, 0),
            "elevation_loss_m": _r(a.elevation_loss, 0),
            "max_elevation_m": _r(_num(raw.get("maxElevation")), 0),
            "vam_m_per_h": _r(vam, 0),
            "calories": _r(a.calories, 0),
            "pace_s_per_km": _r(a.duration_s / dist_km, 1) if dist_km else None,
            "speed_kmh": _r(a.speed_kmh, 1),
            "max_speed_kmh": _r(max_spd_kmh, 1),
            "avg_hr_bpm": _r(a.avg_hr, 1),
            "max_hr_bpm": _r(a.max_hr, 0),
            "avg_power_w": _r(avg_p, 0),
            "norm_power_w": _r(norm_p, 0),
            "max_power_w": _r(_num(raw.get("maxPower"), positive=True), 0),
            "max_20min_power_w": _r(_num(raw.get("max20MinPower") or raw.get("maxAvgPower_1200"), positive=True), 0),
            "peak_power_5s_w": _r(_num(raw.get("maxAvgPower_5"), positive=True), 0),
            "peak_power_1m_w": _r(_num(raw.get("maxAvgPower_60"), positive=True), 0),
            "peak_power_5m_w": _r(_num(raw.get("maxAvgPower_300"), positive=True), 0),
            "peak_power_60m_w": _r(_num(raw.get("maxAvgPower_3600"), positive=True), 0),
            "intensity_factor": _r(_num(raw.get("intensityFactor"), positive=True), 2),
            "variability_index": _r(vi, 2),
            "ef_w_per_bpm": _r(ef_w_bpm, 2),
            "avg_cadence": _r(a.avg_cadence, 0),
            "avg_gct_ms": _r(_num(a.avg_ground_contact_time, positive=True), 0),
            "avg_stride_cm": _r(_num(a.avg_stride_length, positive=True), 1),
            "training_load": _r(a.training_load, 0),
            "aerobic_te": _r(_num(a.training_effect_aerobic, positive=True), 1),
            "anaerobic_te": _r(_num(a.training_effect_anaerobic, positive=True), 1),
            "te_label": raw.get("trainingEffectLabel") if isinstance(raw.get("trainingEffectLabel"), str) else None,
            "vo2max": _r(_num(a.vo2max, positive=True), 1),
            "avg_respiration_brpm": _r(_num(raw.get("avgRespirationRate"), positive=True), 1),
            "body_battery_delta": _r(_num(raw.get("differenceBodyBattery")), 0),
            "grit": _r(_num(raw.get("grit"), positive=True), 1),
            "flow": _r(_num(raw.get("avgFlow"), positive=True), 1),
            "jump_count": _r(_num(raw.get("jumpCount"), positive=True), 0),
            "temp_min_c": _r(_num(raw.get("minTemperature")), 0),
            "temp_max_c": _r(_num(raw.get("maxTemperature")), 0),
            "hr_zones_s": hr_zones if sum(hr_zones) > 0 else None,
            "power_zones_s": p_zones if sum(p_zones) > 0 else None,
            "hr_at_ref_bpm": hr_at_ref_bpm,
            "decoupling_pct": decoup,
            "splits": splits_out,
        })

    sports = [
        {
            "key": skey,
            "label": sport_label(skey),
            "metric_mode": sport_metric_mode(skey),
            "count": count,
            "subtypes": [
                {"key": st, "label": sport_label(st), "count": sc}
                for st, sc in sorted(subtypes[skey].items(), key=lambda kv: (-kv[1], kv[0]))
            ],
        }
        for skey, count in sorted(sport_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]

    runs = [a for a in activities if a["sport"] == "running"]

    coach_history = load_all_report_versions(base)
    coach_reports = {k: v[0] for k, v in coach_history.items() if v}
    daily_brief = asdict(compute_daily_brief(base, today=to_date))
    coach_checkins = load_checkins(base, days=30, today=to_date)
    coach_notes = load_notes(base, days=30, today=to_date)
    athlete_context = load_context(base)

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "ref_pace_s_per_km": ref_pace_s_per_km,
        "sports": sports,
        "activities": activities,
        "runs": runs,
        "weekly": [{"week": w.week, "runs": w.runs, "distance_km": w.distance_km,
                    "duration_s": w.duration_s, "training_load": w.training_load} for w in weekly(acts)],
        "health": [asdict(d) for d in daily_health(base, from_date, to_date)],
        "coach_reports": coach_reports,
        "coach_history": coach_history,
        "daily_brief": daily_brief,
        "coach_checkins": coach_checkins,
        "coach_notes": coach_notes,
        "athlete_context": athlete_context,
    }
