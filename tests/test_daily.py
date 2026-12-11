"""Tests for zero-token daily brief, guardrails, coach freshness, and agent context builder."""

from __future__ import annotations

from datetime import date, timedelta

from garminpy.coach import save_checkin, save_context, save_note, save_report
from garminpy.daily import build_coach_context, compute_daily_brief
from garminpy.store import save
from tests.conftest import write_activity


def _seed_health_baseline(base, end_date: date, n_days: int = 20, *, hrv: float = 65.0, rhr: float = 50.0, sleep_h: float = 7.8):
    for i in range(n_days):
        d = end_date - timedelta(days=n_days - 1 - i)
        save("hrv", d, {"hrvSummary": {"lastNightAvg": hrv, "weeklyAvg": hrv, "status": "BALANCED"}}, base=base)
        save(
            "sleep",
            d,
            {
                "restingHeartRate": rhr,
                "dailySleepDTO": {"sleepTimeSeconds": int(sleep_h * 3600), "awakeSleepSeconds": 600},
            },
            base=base,
        )


def _sample_macro_report(period_to: str) -> dict:
    lvl = {
        "headline": "Solid aerobic progress",
        "summary": "Steady progression.",
        "findings": ["Good consistency"],
        "recommendations": ["Keep easy runs easy"],
    }
    ov = {
        "headline": "Building smoothly",
        "executive_summary": "Aerobic efficiency improving.",
        "top_priorities": ["Keep 80% in Zone 2"],
        "next_week_focus": "Cap long run at 16 km.",
    }
    return {
        "sport": "all",
        "period_from": "2026-01-01",
        "period_to": period_to,
        "generated_at": f"{period_to}T08:00:00",
        "overview": {"beginner": ov, "intermediate": ov, "expert": ov},
        "dimensions": [
            {
                "id": "fitness_aerobic",
                "title": "Aerobic Fitness",
                "status": "good",
                "levels": {"beginner": lvl, "intermediate": lvl, "expert": lvl},
            }
        ],
    }


def test_daily_brief_readiness_green_yellow_red(tmp_path):
    today = date(2026, 3, 25)
    _seed_health_baseline(tmp_path, today, n_days=20, hrv=66.0, rhr=50.0, sleep_h=7.8)
    b_green = compute_daily_brief(tmp_path, today=today)
    assert b_green.readiness.status == "green"
    assert b_green.readiness.hrv_ms == 66.0
    assert b_green.readiness.rhr_bpm == 50.0

    # Short sleep triggers yellow
    save("sleep", today, {"restingHeartRate": 50.0, "dailySleepDTO": {"sleepTimeSeconds": int(5.5 * 3600)}}, base=tmp_path)
    b_yellow = compute_daily_brief(tmp_path, today=today)
    assert b_yellow.readiness.status == "yellow"

    # Multi-day elevated RHR + suppressed HRV triggers red
    for d in (today - timedelta(days=1), today):
        save("hrv", d, {"hrvSummary": {"lastNightAvg": 42.0, "weeklyAvg": 55.0, "status": "LOW"}}, base=tmp_path)
        save("sleep", d, {"restingHeartRate": 56.0, "dailySleepDTO": {"sleepTimeSeconds": int(7.5 * 3600)}}, base=tmp_path)
    b_red = compute_daily_brief(tmp_path, today=today)
    assert b_red.readiness.status == "red"
    assert any(f["kind"] == "multi_day" for f in b_red.readiness.active_flags)


def test_daily_brief_guardrails_and_freshness_triggers(tmp_path):
    today = date(2026, 3, 25)
    _seed_health_baseline(tmp_path, today, n_days=20)
    # 10 km baseline runs
    write_activity(tmp_path, "101", duration_s=3000, speed=10000 / 3000, date="2026-03-05 08:00:00")
    write_activity(tmp_path, "102", duration_s=3000, speed=10000 / 3000, date="2026-03-18 08:00:00")

    # Save fresh macro report on 2026-03-22 -> daily mode recommended
    save_report("all", _sample_macro_report("2026-03-22"), base=tmp_path, model="Gemini 4")
    brief = compute_daily_brief(tmp_path, today=today)
    assert brief.guardrails.longest_run_30d_km == 10.0
    assert brief.guardrails.long_run_cap_km == 11.0
    assert brief.recommended_coach_mode == "daily"
    assert brief.active_priorities == ["Keep 80% in Zone 2"]

    # Jump to 20 km run on 2026-03-24 -> single-session >110% spike triggers macro refresh
    write_activity(tmp_path, "103", duration_s=6000, speed=20000 / 6000, date="2026-03-24 08:00:00")
    brief_spike = compute_daily_brief(tmp_path, today=today)
    assert brief_spike.guardrails.recent_spike_runs
    assert brief_spike.recommended_coach_mode == "macro"
    all_fresh = [f for f in brief_spike.coach_freshness if f.sport == "all"][0]
    assert all_fresh.refresh_recommended is True
    assert any("spike" in r.lower() for r in all_fresh.refresh_reasons)


def test_build_coach_context_auto_daily_and_macro(tmp_path):
    today = date(2026, 3, 25)
    _seed_health_baseline(tmp_path, today, n_days=14)
    write_activity(tmp_path, "201", duration_s=3000, speed=10000 / 3000, date="2026-03-24 08:00:00")
    save_report("all", _sample_macro_report("2026-03-23"), base=tmp_path, model="Gemini 4")
    save_context({"goals": [{"name": "Sub-40 10K", "target_date": "2026-06-01"}]}, base=tmp_path)
    save_note(today, {"text": "Legs felt fresh", "rpe": 5, "tags": ["easy"]}, base=tmp_path)
    save_checkin(
        {
            "date": "2026-03-24",
            "readiness": "green",
            "headline": "Good to go",
            "summary": "HRV solid.",
            "today_action": "Easy 45 min.",
        },
        base=tmp_path,
    )

    ctx_daily = build_coach_context(tmp_path, mode="auto", sport="all", days=14, today=today)
    assert ctx_daily["recommended_mode"] == "daily"
    assert ctx_daily["effective_mode"] == "daily"
    assert ctx_daily["athlete_context"]["goals"][0]["name"] == "Sub-40 10K"
    assert len(ctx_daily["recent_notes"]) == 1
    assert len(ctx_daily["recent_checkins"]) == 1
    assert "macro_analytics" not in ctx_daily

    ctx_macro = build_coach_context(tmp_path, mode="macro", sport="all", days=14, today=today)
    assert ctx_macro["effective_mode"] == "macro"
    assert "macro_analytics" in ctx_macro
    assert ctx_macro["macro_analytics"]["summary"]["count"] == 1
