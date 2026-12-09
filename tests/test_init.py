"""Tests for `garminpy init` workflow, defaults, flags, and overwrite safety."""

from __future__ import annotations

from click.testing import CliRunner

from garminpy import cli_fetch, cli_init
from garminpy.cli import cli


def test_init_offline_prepares_coach_dir_and_dashboard_with_overwrite_guard(tmp_path):
    out = tmp_path / "dash.html"
    runner = CliRunner()

    r1 = runner.invoke(
        cli,
        [
            "--data-dir", str(tmp_path),
            "init",
            "--from", "2026-01-01",
            "--to", "2026-01-10",
            "--skip-fetch",
            "--skip-activities",
            "--yes",
            "-o", str(out),
        ],
    )
    assert r1.exit_code == 0, r1.output
    assert (tmp_path / "coach").is_dir()
    assert out.exists()

    # Running again without --force refuses to overwrite existing dashboard
    r2 = runner.invoke(
        cli,
        [
            "--data-dir", str(tmp_path),
            "init",
            "--from", "2026-01-01",
            "--to", "2026-01-10",
            "--skip-fetch",
            "--skip-activities",
            "--yes",
            "-o", str(out),
        ],
    )
    assert r2.exit_code != 0
    assert "already exists" in r2.output and "--force" in r2.output

    # With --force it overwrites cleanly
    r3 = runner.invoke(
        cli,
        [
            "--data-dir", str(tmp_path),
            "init",
            "--from", "2026-01-01",
            "--to", "2026-01-10",
            "--skip-fetch",
            "--skip-activities",
            "--yes",
            "--force",
            "-o", str(out),
        ],
    )
    assert r3.exit_code == 0, r3.output


def test_init_rejects_invalid_date_range_and_unknown_metric(tmp_path):
    runner = CliRunner()
    r1 = runner.invoke(
        cli,
        ["--data-dir", str(tmp_path), "init", "--from", "2026-02-10", "--to", "2026-02-01", "--yes", "--skip-ui"],
    )
    assert r1.exit_code != 0
    assert "cannot be after" in r1.output

    r2 = runner.invoke(
        cli,
        ["--data-dir", str(tmp_path), "init", "--metrics", "not_a_metric", "--yes", "--skip-activities", "--skip-ui"],
    )
    assert r2.exit_code != 0
    assert "Unknown metric" in r2.output


def test_init_fetches_metrics_and_activities_with_fake_client(tmp_path, monkeypatch):
    class FakeClient:
        def get_hrv_data(self, ds):
            return {"hrvSummary": {"lastNightAvg": 62}, "date": ds}

        def get_activities_by_date(self, start, end, activitytype=None):
            return []

    fake = FakeClient()
    monkeypatch.setattr("garminpy.client.get_client", lambda *_a, **_kw: fake)
    monkeypatch.setattr(cli_fetch, "get_authed_client", lambda _ctx: fake)
    monkeypatch.setattr(cli_fetch, "_sleep", lambda _s: None)

    out = tmp_path / "dash.html"
    runner = CliRunner()
    res = runner.invoke(
        cli,
        [
            "--data-dir", str(tmp_path),
            "init",
            "--from", "2026-01-01",
            "--to", "2026-01-02",
            "--metrics", "hrv",
            "--type", "all",
            "--workers", "1",
            "--delay", "0",
            "--yes",
            "-o", str(out),
        ],
    )
    assert res.exit_code == 0, res.output
    assert "Estimated API requests: 2 daily metric request(s) + 1 activity list" in res.output
    assert (tmp_path / "hrv" / "2026-01-01.json").exists()
    assert (tmp_path / "hrv" / "2026-01-02.json").exists()
    assert (tmp_path / "coach").is_dir()
    assert out.exists()


def test_init_existing_dashboard_fails_before_download(tmp_path, monkeypatch):
    out = tmp_path / "dash.html"
    out.write_text("<html>existing</html>")

    called = []

    def _boom(*_a, **_kw):
        called.append("get_client")
        raise AssertionError("network/auth must not be called when dashboard exists without --force")

    monkeypatch.setattr("garminpy.client.get_client", _boom)
    monkeypatch.setattr(cli_fetch, "get_authed_client", _boom)

    runner = CliRunner()
    res = runner.invoke(
        cli,
        [
            "--data-dir", str(tmp_path),
            "init",
            "--from", "2026-01-01",
            "--to", "2026-01-05",
            "--metrics", "hrv",
            "--yes",
            "-o", str(out),
        ],
    )
    assert res.exit_code != 0
    assert "already exists" in res.output and "--force" in res.output
    assert called == []
    assert not (tmp_path / "hrv").exists()


def test_init_default_window_is_30_days_and_reports_cached_estimate(tmp_path, monkeypatch):
    calls: list[str] = []

    class FakeClient:
        def get_hrv_data(self, ds):
            calls.append(ds)
            return {"hrvSummary": {"lastNightAvg": 62}, "date": ds}

        def get_activities_by_date(self, start, end, activitytype=None):
            return []

    fake = FakeClient()
    monkeypatch.setattr("garminpy.client.get_client", lambda *_a, **_kw: fake)
    monkeypatch.setattr(cli_fetch, "get_authed_client", lambda _ctx: fake)
    monkeypatch.setattr(cli_fetch, "_sleep", lambda _s: None)

    runner = CliRunner()
    r1 = runner.invoke(
        cli,
        [
            "--data-dir", str(tmp_path),
            "init",
            "--metrics", "hrv",
            "--yes",
            "--skip-ui",
        ],
    )
    assert r1.exit_code == 0, r1.output
    assert len(calls) == 31  # 30 days ago through today inclusive
    assert "Estimated API requests: 31 daily metric request(s) + 1 activity list + 2 per uncached activity" in r1.output
    assert "2 worker(s), ~0.75s delay" in r1.output

    # Second run caches the older 29 days and only plans to re-fetch the last 2 days
    calls.clear()
    r2 = runner.invoke(
        cli,
        [
            "--data-dir", str(tmp_path),
            "init",
            "--metrics", "hrv",
            "--skip-activities",
            "--skip-ui",
            "--yes",
        ],
    )
    assert r2.exit_code == 0, r2.output
    assert "Estimated API requests: 2 daily metric request(s) (29 cached)" in r2.output
    assert len(calls) == 2


def test_init_interactive_shows_estimate_and_can_abort_before_download(tmp_path, monkeypatch):
    called = []
    monkeypatch.setattr(cli_init, "_is_interactive", lambda _yes: True)
    monkeypatch.setattr("garminpy.client.get_client", lambda *_a, **_kw: called.append("auth"))

    runner = CliRunner()
    # Answers: start date, end date, metrics, sports, force=n, proceed=n
    res = runner.invoke(
        cli,
        ["--data-dir", str(tmp_path), "init", "--skip-ui"],
        input="2026-01-01\n2026-01-05\nhrv\nall\nn\nn\n",
    )
    assert res.exit_code != 0
    assert "Estimated API requests: 5 daily metric request(s) + 1 activity list" in res.output
    assert "Aborted." in res.output
    assert called == []
