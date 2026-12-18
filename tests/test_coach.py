"""Tests for coach report storage, validation, CLI, and dashboard bundle embedding."""

import json
from datetime import date

import pytest
from click.testing import CliRunner

from garminpy.cli import cli
from garminpy.coach import (
    list_reports,
    load_all_report_versions,
    load_all_reports,
    load_benchmarks,
    load_builtin_glossary,
    load_report,
    load_report_versions,
    save_report,
    validate_report,
)
from garminpy.export import export_bundle


def _sample_report(sport="all"):
    lvl_ov = {
        "headline": "Steady base building",
        "executive_summary": "Training load and recovery are well balanced.",
        "top_priorities": ["Keep easy sessions easy", "Protect sleep consistency"],
        "next_week_focus": "Hold volume steady and add one progressive long session.",
    }
    lvl_dim = {
        "headline": "Balanced readiness",
        "summary": "7-day HRV tracks inside your 30-day normal band.",
        "findings": ["7d HRV is steady", "RHR is stable"],
        "recommendations": ["Continue current cadence"],
    }
    return {
        "sport": sport,
        "period_from": "2026-01-01",
        "period_to": "2026-01-31",
        "overview": {"beginner": lvl_ov, "intermediate": lvl_ov, "expert": lvl_ov},
        "dimensions": [
            {
                "id": "recovery_autonomic",
                "title": "Recovery, Autonomic Readiness & Sleep",
                "status": "good",
                "key_metrics": [{"label": "7d HRV", "value": "64 ms", "delta": "+2 ms"}],
                "levels": {"beginner": lvl_dim, "intermediate": lvl_dim, "expert": lvl_dim},
            }
        ],
        "references": [{"topic": "HRV trends", "citation": "Plews et al. (2013). Sports Med."}],
    }


def test_save_load_and_export_coach_reports(tmp_path):
    p_all = save_report("all", _sample_report("all"), base=tmp_path)
    p_run = save_report("running", _sample_report("running"), base=tmp_path)
    assert p_all.exists() and p_run.exists()
    assert load_report("all", base=tmp_path)["sport_label"] == "All Sports"
    assert load_report("running", base=tmp_path)["sport_label"] == "Running"
    assert set(load_all_reports(tmp_path)) == {"all", "running"}
    assert len(list_reports(tmp_path)) == 2

    b = export_bundle(tmp_path, from_date=date(2026, 1, 1), to_date=date(2026, 1, 31))
    assert set(b["coach_reports"]) == {"all", "running"}


def test_validate_report_rejects_missing_levels():
    bad = _sample_report("running")
    del bad["overview"]["expert"]
    errs = validate_report(bad)
    assert any("expert" in e for e in errs)
    with pytest.raises(ValueError):
        save_report("running", bad, base=pytest.importorskip("pathlib").Path("/tmp/unused"))


def test_coach_cli_save_list_show(tmp_path):
    src = tmp_path / "rep.json"
    src.write_text(json.dumps(_sample_report("cycling")))
    runner = CliRunner()

    r1 = runner.invoke(
        cli,
        ["--data-dir", str(tmp_path), "coach", "save", "cycling", "-i", str(src),
         "--model", "TestModel 1", "--harness", "OpenCode"],
    )
    assert r1.exit_code == 0, r1.output

    r2 = runner.invoke(cli, ["--data-dir", str(tmp_path), "coach", "list", "--json"])
    assert r2.exit_code == 0, r2.output
    data = json.loads(r2.stdout)["data"]
    assert len(data) == 1 and data[0]["sport"] == "cycling"
    assert data[0]["model"] == "TestModel 1" and data[0]["harness"] == "OpenCode"

    r3 = runner.invoke(cli, ["--data-dir", str(tmp_path), "coach", "show", "cycling", "--level", "expert"])
    assert r3.exit_code == 0, r3.output
    assert "Cycling Coaching Report (Expert)" in r3.output
    assert "Model: TestModel 1 (OpenCode)" in r3.output
    assert "Balanced readiness" in r3.output


def test_coach_save_refuses_overwrite_without_force(tmp_path):
    rep1 = _sample_report("running")
    rep1["generated_at"] = "2026-01-15T10:00:00"
    rep1["overview"]["beginner"]["headline"] = "Original headline"
    save_report("running", rep1, base=tmp_path, model="Model A")

    rep2 = _sample_report("running")
    rep2["generated_at"] = "2026-01-15T10:00:00"
    rep2["overview"]["beginner"]["headline"] = "Updated headline"

    # Same timestamp + same model -> same version_id -> refused without force
    with pytest.raises(FileExistsError, match="already exists"):
        save_report("running", rep2, base=tmp_path, model="Model A")
    assert load_report("running", base=tmp_path)["overview"]["beginner"]["headline"] == "Original headline"

    # CLI without --force refuses overwrite in non-interactive runner
    src = tmp_path / "rep2.json"
    src.write_text(json.dumps(rep2))
    runner = CliRunner()
    res_block = runner.invoke(
        cli,
        ["--data-dir", str(tmp_path), "coach", "save", "running", "-i", str(src), "--model", "Model A"],
    )
    assert res_block.exit_code != 0
    assert "already exists" in res_block.output
    assert "--force" in res_block.output
    assert load_report("running", base=tmp_path)["overview"]["beginner"]["headline"] == "Original headline"

    # CLI with --force overwrites identical version cleanly
    res_ok = runner.invoke(
        cli,
        ["--data-dir", str(tmp_path), "coach", "save", "running", "-i", str(src), "--model", "Model A", "--force"],
    )
    assert res_ok.exit_code == 0, res_ok.output
    saved = load_report("running", base=tmp_path)
    assert saved["overview"]["beginner"]["headline"] == "Updated headline"
    assert saved["model"] == "Model A"


def test_coach_versioning_across_models_and_dates_and_legacy_compat(tmp_path):
    # Legacy flat file (<base>/coach/running.json) is still readable alongside versioned files
    legacy = _sample_report("running")
    legacy["generated_at"] = "2026-01-01T08:00:00"
    legacy["model"] = "Legacy Model"
    legacy["overview"]["beginner"]["headline"] = "Legacy Jan 1"
    (tmp_path / "coach").mkdir(parents=True, exist_ok=True)
    (tmp_path / "coach" / "running.json").write_text(json.dumps(legacy))

    r_a = _sample_report("running")
    r_a["generated_at"] = "2026-01-10T09:00:00"
    r_a["overview"]["beginner"]["headline"] = "Jan 10 Gemini"
    save_report("running", r_a, base=tmp_path, model="Gemini 4", harness="Antigravity")

    r_b = _sample_report("running")
    r_b["generated_at"] = "2026-01-10T09:00:00"
    r_b["overview"]["beginner"]["headline"] = "Jan 10 Claude"
    save_report("running", r_b, base=tmp_path, model="Claude Opus 4", harness="Claude Code")

    r_c = _sample_report("running")
    r_c["generated_at"] = "2026-01-20T12:00:00"
    r_c["overview"]["beginner"]["headline"] = "Jan 20 Gemini"
    save_report("running", r_c, base=tmp_path, model="Gemini 4", harness="Antigravity")

    versions = load_report_versions("running", base=tmp_path)
    assert len(versions) == 4
    assert versions[0]["overview"]["beginner"]["headline"] == "Jan 20 Gemini"
    assert versions[-1]["overview"]["beginner"]["headline"] == "Legacy Jan 1"

    # Lookup specific version by substring (model or date)
    claude_rep = load_report("running", base=tmp_path, version="claude-opus-4")
    assert claude_rep is not None and claude_rep["overview"]["beginner"]["headline"] == "Jan 10 Claude"

    # CLI list & show --version
    runner = CliRunner()
    res_list = runner.invoke(cli, ["--data-dir", str(tmp_path), "coach", "list", "--json"])
    assert res_list.exit_code == 0, res_list.output
    rows = json.loads(res_list.stdout)["data"]
    assert len(rows) == 4 and rows[0]["is_latest"] is True

    res_latest = runner.invoke(cli, ["--data-dir", str(tmp_path), "coach", "list", "--latest-only", "--json"])
    assert len(json.loads(res_latest.stdout)["data"]) == 1

    res_show = runner.invoke(
        cli, ["--data-dir", str(tmp_path), "coach", "show", "running", "--version", "claude-opus-4", "--level", "beginner"]
    )
    assert res_show.exit_code == 0 and "Jan 10 Claude" in res_show.output

    # Export bundle includes both latest coach_reports and full coach_history
    b = export_bundle(tmp_path, from_date=date(2026, 1, 1), to_date=date(2026, 1, 31))
    assert b["coach_reports"]["running"]["overview"]["beginner"]["headline"] == "Jan 20 Gemini"
    assert len(b["coach_history"]["running"]) == 4
    assert set(load_all_report_versions(tmp_path)) == {"running"}


def test_load_benchmarks_dataset():
    bm = load_benchmarks()
    assert bm["age_groups"] == ["20-29", "30-39", "40-49", "50-59", "60-69", "70-79"]
    assert len(bm["sportiness_tiers"]) == 6
    assert "vo2max" in bm["metrics"] and "rhr" in bm["metrics"] and "hrv" in bm["metrics"]
    assert "cycling_power_profile" in bm


def test_validate_optional_glossary_and_builtin_glossary():
    glos = load_builtin_glossary()
    assert len(glos) >= 20
    assert all(isinstance(g.get("term"), str) and g["term"].strip() for g in glos)
    assert all(g.get("beginner") and g.get("intermediate") and g.get("expert") for g in glos)

    rep = _sample_report("cycling")
    rep["glossary"] = [
        {
            "id": "sweet_spot_test",
            "term": "Sweet Spot",
            "aliases": ["SST"],
            "category": "Cycling Power",
            "beginner": "A strong, steady pace.",
            "intermediate": "88–93% of FTP.",
            "expert": "Upper Zone 3 / lower Zone 4.",
        }
    ]
    assert validate_report(rep) == []

    bad = _sample_report("cycling")
    bad["glossary"] = [{"term": "", "aliases": "not-a-list"}]
    errs = validate_report(bad)
    assert any("glossary[0].term" in e for e in errs)
    assert any("glossary[0].aliases" in e for e in errs)
    assert any("must define at least one" in e for e in errs)


def test_macro_report_since_last_report_and_reserved_keys():
    rep = _sample_report("all")
    rep["since_last_report"] = {
        "previous_version_id": "2026-01-01_080000_gemini-4",
        "previous_period_to": "2026-01-01",
        "days_elapsed": 14,
        "new_activities": 8,
        "summary": "Aerobic efficiency improved while HRV stabilized.",
        "priority_adherence": [{"priority": "Keep easy runs easy", "status": "met", "note": "7/8 in Z2"}],
        "dimension_shifts": [{"id": "recovery_autonomic", "from_status": "caution", "to_status": "good"}],
    }
    assert validate_report(rep) == []

    bad = _sample_report("all")
    bad["since_last_report"] = {
        "summary": "",
        "priority_adherence": [{"priority": "x", "status": "bogus"}],
        "dimension_shifts": [{"id": "fitness_aerobic", "from_status": "bad", "to_status": "good"}],
    }
    errs = validate_report(bad)
    assert any("since_last_report.summary" in e for e in errs)
    assert any("priority_adherence[0].status" in e for e in errs)
    assert any("from_status" in e for e in errs)


def test_coach_checkin_note_profile_and_context_cli(tmp_path):
    runner = CliRunner()
    ck_file = tmp_path / "ck.json"
    ck_payload = {
        "date": "2026-03-10",
        "readiness": "green",
        "headline": "Fresh and ready for aerobic volume",
        "summary": "Overnight HRV 68 ms (+4% vs 28d) and RHR 49 bpm.",
        "today_action": "Run 50 min easy in Z2.",
        "priority_alignment": "On track for 80% easy target.",
        "session_debriefs": [
            {
                "activity_id": "101",
                "sport": "running",
                "title": "Morning Easy 10k",
                "verdict": "good",
                "summary": "Low decoupling (2.1%) and controlled HR.",
                "takeaway": "Good aerobic stimulus; ready for strides tomorrow.",
            }
        ],
        "levels": {
            "beginner": {"summary": "You slept well and recovered nicely.", "today_action": "Take an easy 50 min jog."},
            "intermediate": {"summary": "HRV +4% vs 28d, RHR steady.", "today_action": "50 min Zone 2 run."},
            "expert": {"summary": "Autonomic markers within SWC.", "today_action": "50 min below LT1."},
        },
    }
    ck_file.write_text(json.dumps(ck_payload))

    r1 = runner.invoke(
        cli,
        ["--data-dir", str(tmp_path), "coach", "checkin", "save", "--in", str(ck_file), "--model", "Gemini 4", "--harness", "Antigravity"],
    )
    assert r1.exit_code == 0, r1.output

    # Overwrite guard for same date without --force
    r2 = runner.invoke(
        cli, ["--data-dir", str(tmp_path), "coach", "checkin", "save", "--in", str(ck_file)]
    )
    assert r2.exit_code != 0 and "--force" in r2.output

    r3 = runner.invoke(
        cli, ["--data-dir", str(tmp_path), "coach", "checkin", "save", "--in", str(ck_file), "--force"]
    )
    assert r3.exit_code == 0, r3.output

    r_show = runner.invoke(
        cli, ["--data-dir", str(tmp_path), "coach", "checkin", "show", "latest", "--level", "beginner"]
    )
    assert r_show.exit_code == 0 and "You slept well" in r_show.output

    # Subjective note & profile
    rn = runner.invoke(
        cli,
        ["--data-dir", str(tmp_path), "coach", "note", "Slight calf tightness", "--date", "2026-03-10",
         "--rpe", "6", "--soreness", "2", "--tag", "niggle", "--activity", "101"],
    )
    assert rn.exit_code == 0, rn.output
    rns = runner.invoke(cli, ["--data-dir", str(tmp_path), "coach", "notes", "--days", "365", "--json"])
    assert rns.exit_code == 0 and len(json.loads(rns.stdout)["data"]) == 1

    rp = runner.invoke(
        cli,
        ["--data-dir", str(tmp_path), "coach", "profile", "set", "--goal", "Half Marathon",
         "--race-date", "2026-10-15", "--watchpoint", "Left Achilles", "--level", "intermediate"],
    )
    assert rp.exit_code == 0, rp.output
    rps = runner.invoke(cli, ["--data-dir", str(tmp_path), "coach", "profile", "show", "--json"])
    assert rps.exit_code == 0
    prof = json.loads(rps.stdout)["data"]
    assert prof["goals"][0]["name"] == "Half Marathon"
    assert prof["watchpoints"] == ["Left Achilles"]

    # Checkins/notes/context never pollute macro report versions
    assert load_all_report_versions(tmp_path) == {}

    # coach context CLI works cleanly
    rc = runner.invoke(cli, ["--data-dir", str(tmp_path), "coach", "context", "--json"])
    assert rc.exit_code == 0, rc.output
    ctx_doc = json.loads(rc.stdout)["data"]
    assert ctx_doc["athlete_context"]["goals"][0]["name"] == "Half Marathon"
    assert "daily_brief" in ctx_doc
