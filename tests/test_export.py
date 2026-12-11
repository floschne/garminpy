import json
from datetime import date

from click.testing import CliRunner

from garminpy.cli import cli
from garminpy.export import export_bundle
from tests.conftest import write_activity


def test_export_bundle_shape(tmp_path):
    write_activity(tmp_path, "1", duration_s=3000, date="2026-01-10 08:00:00")
    write_activity(tmp_path, "2", duration_s=2400, date="2026-01-12 08:00:00")
    b = export_bundle(tmp_path, from_date=date(2026, 1, 1), to_date=date(2026, 1, 31))
    assert b["schema_version"] == 1
    assert [r["id"] for r in b["runs"]] == ["1", "2"]
    r = b["runs"][0]
    for k in ("date", "distance_km", "pace_s_per_km", "hr_at_ref_bpm", "decoupling_pct", "splits"):
        assert k in r
    assert r["splits"] and "gap_pace_s_per_km" in r["splits"][0]
    assert b["weekly"] and b["weekly"][0]["week"].startswith("2026-W")
    assert len(b["health"]) == 31
    json.dumps(b)  # serialisable


def test_export_empty_store(tmp_path):
    b = export_bundle(tmp_path, from_date=date(2026, 1, 1), to_date=date(2026, 1, 2))
    assert b["runs"] == [] and b["weekly"] == []


def test_ui_build_cli(tmp_path):
    write_activity(tmp_path, "1", duration_s=3000, date="2026-01-10 08:00:00")
    out = tmp_path / "dash.html"
    res = CliRunner().invoke(cli, ["--data-dir", str(tmp_path), "ui", "build", "-o", str(out),
                                   "--from", "2026-01-01", "--to", "2026-01-31"])
    assert res.exit_code == 0, res.output
    html = out.read_text()
    assert html.startswith("<!") or "<html" in html[:500].lower()
    assert '"schema_version": 1' in html or '"schema_version":1' in html


def test_export_bundle_multi_sport(tmp_path):
    write_activity(tmp_path, "1", duration_s=3000, date="2026-01-10 08:00:00", atype="running", name="Morning Run")
    write_activity(tmp_path, "2", duration_s=3600, speed=7.0, date="2026-01-12 08:00:00", atype="cycling", name="Gravel Ride")
    # Tag activity 2 as gravel_cycling and attach lap splits + rich cycling metrics
    p = tmp_path / "activities" / "cycling" / "2"
    s = json.loads((p / "summary.json").read_text())
    s["activityType"] = {"typeKey": "gravel_cycling", "parentTypeId": 2}
    s["avgPower"] = 210.0
    s["normPower"] = 240.0
    s["max20MinPower"] = 260.0
    s["intensityFactor"] = 0.88
    s["grit"] = 42.5
    s["avgFlow"] = 3.1
    s["elevationGain"] = 450.0
    s["elevationLoss"] = 440.0
    s["maxElevation"] = 980.0
    (p / "summary.json").write_text(json.dumps(s))
    (p / "splits.json").write_text(json.dumps({"lapDTOs": [
        {"lapIndex": 1, "distance": 5000.0, "duration": 720.0, "averageHR": 145.0, "averagePower": 215.0}
    ]}))

    b = export_bundle(tmp_path, from_date=date(2026, 1, 1), to_date=date(2026, 1, 31))
    assert [a["id"] for a in b["activities"]] == ["1", "2"]
    assert [r["id"] for r in b["runs"]] == ["1"]
    assert {sp["key"] for sp in b["sports"]} == {"running", "cycling"}
    ride = b["activities"][1]
    assert ride["sport"] == "cycling" and ride["activity_type"] == "gravel_cycling"
    assert ride["speed_kmh"] is not None and ride["avg_power_w"] == 210.0
    assert ride["norm_power_w"] == 240.0 and ride["max_20min_power_w"] == 260.0
    assert ride["intensity_factor"] == 0.88 and ride["variability_index"] == 1.14
    assert ride["ef_w_per_bpm"] == round(240.0 / 140.0, 2)
    assert ride["grit"] == 42.5 and ride["flow"] == 3.1 and ride["max_elevation_m"] == 980.0
    assert ride["splits"] and ride["splits"][0]["speed_kmh"] == 25.0
    assert ride["hr_at_ref_bpm"] is None

    # Single-sport filter still works
    b_cyc = export_bundle(tmp_path, activity_type="cycling", from_date=date(2026, 1, 1), to_date=date(2026, 1, 31))
    assert [a["id"] for a in b_cyc["activities"]] == ["2"]
    assert b_cyc["runs"] == []


def test_export_cache_hit_and_invalidation(tmp_path, monkeypatch):
    from garminpy import export as export_mod
    from garminpy.store import list_metrics

    write_activity(tmp_path, "1", duration_s=3000, date="2026-01-10 08:00:00")

    calls = 0
    orig_run_report = export_mod.run_report

    def counted_run_report(*args, **kwargs):
        nonlocal calls
        calls += 1
        return orig_run_report(*args, **kwargs)

    monkeypatch.setattr(export_mod, "run_report", counted_run_report)

    b1 = export_bundle(tmp_path, from_date=date(2026, 1, 1), to_date=date(2026, 1, 31))
    assert calls == 1
    assert (tmp_path / ".cache" / "export_v1").is_dir()
    # .cache must never show up in stored metrics
    assert list_metrics(tmp_path) == []

    # Second call hits cache -> zero calls to run_report
    b2 = export_bundle(tmp_path, from_date=date(2026, 1, 1), to_date=date(2026, 1, 31))
    assert calls == 1
    assert b2["runs"][0]["hr_at_ref_bpm"] == b1["runs"][0]["hr_at_ref_bpm"]
    assert b2["runs"][0]["splits"] == b1["runs"][0]["splits"]

    # Changing ref_pace invalidates cache
    export_bundle(tmp_path, from_date=date(2026, 1, 1), to_date=date(2026, 1, 31), ref_pace_s_per_km=320)
    assert calls == 2

    # Modifying details.json invalidates cache
    det = tmp_path / "activities" / "running" / "1" / "details.json"
    det.write_text(det.read_text() + " ")
    export_bundle(tmp_path, from_date=date(2026, 1, 1), to_date=date(2026, 1, 31), ref_pace_s_per_km=320)
    assert calls == 3
