"""Tests for metric presets, range batching, incremental sync planning, and `garminpy sync`."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from click.testing import CliRunner

from garminpy import cli_fetch, cli_sync
from garminpy.cli import cli
from garminpy.metrics import CORE_METRICS, fetch_metric_range, resolve_metrics
from garminpy.store import save
from garminpy.sync import plan_sync, run_sync


def test_resolve_metrics_presets_and_dedup():
    assert resolve_metrics("core") == list(CORE_METRICS)
    assert len(resolve_metrics("all")) == 14
    assert resolve_metrics("core,spo2") == [*CORE_METRICS, "spo2"]
    assert resolve_metrics("stored", stored=["hrv", "sleep"]) == ["hrv", "sleep"]
    # Empty store falls back to CORE_METRICS
    assert resolve_metrics("stored", stored=[]) == list(CORE_METRICS)


def test_fetch_metric_range_body_battery_and_fallback():
    class RangeClient:
        def __init__(self):
            self.calls = []

        def get_body_battery(self, start, end):
            self.calls.append((start, end))
            return [
                {"date": "2026-03-01", "charged": 70},
                {"date": "2026-03-02", "charged": 80},
            ]

    c = RangeClient()
    res = fetch_metric_range(c, "body_battery", date(2026, 3, 1), date(2026, 3, 3))
    assert len(c.calls) == 1
    assert res == {
        date(2026, 3, 1): [{"date": "2026-03-01", "charged": 70}],
        date(2026, 3, 2): [{"date": "2026-03-02", "charged": 80}],
    }

    # Fallback when payload lacks date keys
    class BadClient:
        def get_body_battery(self, start, end):
            return [{"charged": 55}]

    assert fetch_metric_range(BadClient(), "body_battery", date(2026, 3, 1), date(2026, 3, 2)) is None


def test_plan_sync_high_water_marks_and_batching(tmp_path):
    today = date(2026, 3, 10)
    # Seed hrv up to 2026-03-05 (5-day gap) and body_battery up to 2026-03-05
    save("hrv", date(2026, 3, 5), {"hrvSummary": {"lastNightAvg": 65}}, base=tmp_path)
    save("body_battery", date(2026, 3, 5), [{"date": "2026-03-05", "charged": 72}], base=tmp_path)

    plan = plan_sync(tmp_path, metrics=["hrv", "body_battery"], today=today, lookback_days=2)
    by_m = {w.metric: w for w in plan.metrics}

    # 2026-03-05 is cached (< lookback cutoff 03-09), so 03-06..03-10 = 5 days to fetch
    assert by_m["hrv"].start_date == date(2026, 3, 5)
    assert by_m["hrv"].cached_days == 1
    assert by_m["hrv"].dates_to_fetch == [date(2026, 3, d) for d in range(6, 11)]
    assert by_m["hrv"].estimated_requests == 5

    # body_battery batches all 5 days into 1 range request
    assert by_m["body_battery"].batched is True
    assert by_m["body_battery"].estimated_requests == 1
    assert plan.estimated_metric_requests == 6


def test_sync_cli_dry_run_makes_zero_network_calls(tmp_path, monkeypatch):
    def boom(*_a, **_kw):
        raise AssertionError("network/auth should not be called on --dry-run")

    monkeypatch.setattr(cli_sync, "get_authed_client", boom)
    runner = CliRunner()
    res = runner.invoke(
        cli,
        ["--data-dir", str(tmp_path), "sync", "--dry-run", "--to", "2026-03-10", "--json"],
    )
    assert res.exit_code == 0, res.output
    doc = json.loads(res.stdout)
    assert doc["meta"]["command"] == "sync"
    assert len(doc["data"]["metrics"]) == len(CORE_METRICS)
    bb = [m for m in doc["data"]["metrics"] if m["metric"] == "body_battery"][0]
    assert bb["batched"] is True and bb["estimated_requests"] == 1


def test_sync_cli_fetches_incrementally_and_rebuilds_ui(tmp_path, monkeypatch):
    class FakeClient:
        def __init__(self):
            self.bb_calls = 0
            self.hrv_calls = []

        def get_hrv_data(self, ds):
            self.hrv_calls.append(ds)
            return {"hrvSummary": {"lastNightAvg": 66, "weeklyAvg": 64, "status": "BALANCED"}}

        def get_body_battery(self, start, end):
            self.bb_calls += 1
            s = date.fromisoformat(start)
            e = date.fromisoformat(end)
            out = []
            cur = s
            while cur <= e:
                out.append({"date": cur.isoformat(), "charged": 75})
                cur += timedelta(days=1)
            return out

        def get_activities_by_date(self, start, end, activitytype=None):
            return [
                {
                    "activityId": 9001,
                    "activityName": "Morning Tempo",
                    "startTimeLocal": "2026-03-10 07:30:00",
                    "activityType": {"typeKey": "running"},
                    "distance": 10000.0,
                    "duration": 3000.0,
                    "averageHR": 152.0,
                    "activityTrainingLoad": 115.0,
                }
            ]

        def get_activity_details(self, aid):
            return {"metricDescriptors": [], "activityDetailMetrics": []}

        def get_activity_splits(self, aid):
            return {"lapDTOs": []}

    fake = FakeClient()
    monkeypatch.setattr(cli_sync, "get_authed_client", lambda _ctx: fake)
    monkeypatch.setattr(cli_fetch, "_sleep", lambda _s: None)

    out_html = tmp_path / "dash.html"
    runner = CliRunner()
    res = runner.invoke(
        cli,
        [
            "--data-dir", str(tmp_path),
            "sync",
            "--metrics", "hrv,body_battery",
            "--to", "2026-03-10",
            "--from", "2026-03-08",
            "-o", str(out_html),
            "--json",
        ],
    )
    assert res.exit_code == 0, res.output
    doc = json.loads(res.stdout)
    data = doc["data"]
    assert fake.bb_calls == 1
    assert len(fake.hrv_calls) == 3
    assert len(data["new_activities"]) == 1
    assert data["new_activities"][0]["id"] == "9001"
    assert data["daily_brief"]["readiness"]["status"] in ("green", "yellow", "red", "unknown")
    assert Path(data["dashboard_path"]).exists()

    # Second run on same day: activity 9001 is no longer "new", and dashboard refreshes atomically without prompt
    res2 = runner.invoke(
        cli,
        [
            "--data-dir", str(tmp_path),
            "sync",
            "--metrics", "hrv,body_battery",
            "--to", "2026-03-10",
            "-o", str(out_html),
            "--json",
        ],
    )
    assert res2.exit_code == 0, res2.output
    doc2 = json.loads(res2.stdout)
    assert doc2["data"]["new_activities"] == []
    assert out_html.exists()
