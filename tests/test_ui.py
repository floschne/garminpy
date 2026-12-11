import json
import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest
from click.testing import CliRunner

from garminpy.cli import cli
from garminpy.ui import build_dashboard, build_dashboard_file

FIX = Path(__file__).parent / "fixtures" / "sample_bundle.json"


@pytest.fixture(scope="module")
def bundle():
    return json.loads(FIX.read_text())


class P(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []  # (attrs, text)
        self.resources = []
        self._cur = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "script":
            self._cur = [a, ""]
            self.scripts.append(self._cur)
        if tag in ("script", "img", "link", "iframe") and (a.get("src") or a.get("href")):
            self.resources.append((tag, a.get("src") or a.get("href")))

    def handle_endtag(self, tag):
        if tag == "script":
            self._cur = None

    def handle_data(self, data):
        if self._cur is not None:
            self._cur[1] += data


def parse(html):
    p = P()
    p.feed(html)
    return p


def embedded(html):
    p = parse(html)
    blocks = [t for a, t in p.scripts if a.get("type") == "application/json"]
    assert len(blocks) == 1
    return json.loads(blocks[0])


def test_roundtrip(bundle):
    html = build_dashboard(bundle)
    assert html.startswith("<!doctype html>")
    assert embedded(html) == bundle


def test_no_network(bundle):
    html = build_dashboard(bundle)
    assert parse(html).resources == []
    assert "http://" not in html and "https://" not in html


def test_empty_and_none():
    for b in ({}, {"schema_version": 1, "runs": [], "weekly": [], "health": []},
              {"runs": [{"id": "1", "date": "2026-01-01", "name": None, "distance_km": None,
                         "pace_s_per_km": None, "splits": None}], "health": [{"date": "2026-01-01"}]}):
        assert embedded(build_dashboard(b)) == b


def test_script_escape():
    b = {"runs": [{"id": "1", "date": "2026-01-01", "name": "</script><script>alert(1)</script><!--"}]}
    html = build_dashboard(b)
    assert embedded(html) == b
    assert len([1 for a, _ in parse(html).scripts]) == 2
    assert "<script>alert" not in html


def test_file(tmp_path, bundle):
    target = tmp_path / "sub" / "d.html"
    out = build_dashboard_file(bundle, target)
    assert out.exists() and embedded(out.read_text()) == bundle
    with pytest.raises(FileExistsError, match="already exists"):
        build_dashboard_file(bundle, target)
    out2 = build_dashboard_file(bundle, target, force=True)
    assert out2 == target


def test_ui_build_cli_overwrite_guard(tmp_path):
    out = tmp_path / "dash.html"
    runner = CliRunner()
    r1 = runner.invoke(cli, ["--data-dir", str(tmp_path), "ui", "build", "-o", str(out)])
    assert r1.exit_code == 0, r1.output
    assert out.exists()

    # Second run without --force must refuse to overwrite in non-interactive mode
    r2 = runner.invoke(cli, ["--data-dir", str(tmp_path), "ui", "build", "-o", str(out)])
    assert r2.exit_code != 0
    assert "already exists" in r2.output and "--force" in r2.output

    # With --force it succeeds
    r3 = runner.invoke(cli, ["--data-dir", str(tmp_path), "ui", "build", "-o", str(out), "--force"])
    assert r3.exit_code == 0, r3.output


@pytest.mark.skipif(shutil.which("node") is None, reason="node missing")
def test_js_syntax(tmp_path, bundle):
    js = [t for a, t in parse(build_dashboard(bundle)).scripts if not a.get("type")][0]
    f = tmp_path / "x.js"
    f.write_text(js)
    r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.mark.skipif(shutil.which("node") is None, reason="node missing")
def test_js_polyfit_accuracy(tmp_path, bundle):
    js = [t for a, t in parse(build_dashboard(bundle)).scripts if not a.get("type")][0]
    m_isn = re.search(r"^function isn\(.*$", js, re.M)
    m_mean = re.search(r"^function mean\(.*$", js, re.M)
    m_poly = re.search(r"^function polyFit\(pairs,deg\)\{.*?\n\}", js, re.S | re.M)
    assert m_isn and m_mean and m_poly, "polyFit helpers not found in template.html"
    harness = (
        "\n".join([m_isn.group(0), m_mean.group(0), m_poly.group(0)])
        + """
const linPts = [0,10,20,30,40,50].map(d => [20500 + d, 150 - 0.1 * d]);
const f1 = polyFit(linPts, 1);
if (!f1 || Math.abs(f1.slope30 - (-3.0)) > 1e-6 || Math.abs(f1.r2 - 1.0) > 1e-9) {
  throw new Error("Linear fit failed: " + JSON.stringify(f1));
}
const quadPts = [0,10,20,30,40,50].map(d => [20500 + d, 100 + 0.5 * d - 0.02 * d * d]);
const f2 = polyFit(quadPts, 2);
if (!f2 || Math.abs(f2.evalAt(20525) - (100 + 0.5*25 - 0.02*625)) > 1e-6 || Math.abs(f2.r2 - 1.0) > 1e-9) {
  throw new Error("Quadratic fit failed: " + JSON.stringify(f2));
}
if (polyFit([[20500, 1], [20501, 2]], 2) !== null) {
  throw new Error("Expected null for underdetermined quadratic fit");
}
"""
    )
    f = tmp_path / "polyfit_test.js"
    f.write_text(harness)
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.mark.skipif(shutil.which("node") is None, reason="node missing")
def test_js_glossary_highlighting(tmp_path, bundle):
    js = [t for a, t in parse(build_dashboard(bundle)).scripts if not a.get("type")][0]
    m_glos = re.search(r"^var BUILTIN_GLOSSARY=.*?;$", js, re.M)
    m_esc = re.search(r"^function esc\(s\)\{.*$", js, re.M)
    m_tip = re.search(r"^function tipAttrs\(.*?\n\}", js, re.S | re.M)
    m_hl = re.search(r"^function escapeRe\(.*?\nfunction highlightTerms\(.*?\n\}", js, re.S | re.M)
    assert m_glos and m_esc and m_tip and m_hl, "glossary helpers missing from template.html"
    harness = (
        "var B={};\n"
        + m_glos.group(0)
        + "\n"
        + m_esc.group(0)
        + "\n"
        + m_tip.group(0)
        + "\n"
        + m_hl.group(0)
        + """
const g = compileGlossary([{
  id: "custom_x",
  term: "Nordic Curl",
  category: "Strength",
  beginner: "Easy hamstring exercise.",
  expert: "Eccentric biceps femoris loading."
}]);
const found = {};
const sample = "Check if your IF is 0.78, eFTP is 264 W, Pw:Hr decoupling is 5%, blood flow is fine, Flow is 2.2, Garmin Grit is 88, and <script>Nordic Curl</script>.";
const beg = highlightTerms(sample, g, "beginner", found);
const exp = highlightTerms(sample, g, "expert", {});
if (!beg.includes('class="term"') || !beg.includes(">IF</span>")) throw new Error("Missing IF highlight: " + beg);
if (beg.includes(">if</span>")) throw new Error("Falsely highlighted lowercase 'if': " + beg);
if (beg.includes("blood <span")) throw new Error("Falsely highlighted lowercase 'flow': " + beg);
if (!beg.includes(">Flow</span>") || !beg.includes(">Garmin Grit</span>")) throw new Error("Missing Flow/Garmin Grit highlight: " + beg);
if (!beg.includes(">eFTP</span>") || !beg.includes(">Pw:Hr</span>")) throw new Error("Missing eFTP/Pw:Hr: " + beg);
if (!beg.includes(">Nordic Curl</span>")) throw new Error("Missing custom term highlight: " + beg);
if (beg.includes("<script>")) throw new Error("Failed to escape HTML: " + beg);
if (!beg.includes("Easy hamstring exercise.") || !exp.includes("Eccentric biceps femoris loading.")) {
  throw new Error("Level-aware definitions mismatch");
}
if (!found.eftp || !found.if || !found.custom_x) throw new Error("foundMap incomplete: " + Object.keys(found));
"""
    )
    f = tmp_path / "glossary_test.js"
    f.write_text(harness)
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.mark.skipif(shutil.which("node") is None, reason="node missing")
def test_js_eval_benchmark(tmp_path, bundle):
    js = [t for a, t in parse(build_dashboard(bundle)).scripts if not a.get("type")][0]
    m_isn = re.search(r"^function isn\(.*$", js, re.M)
    m_ev = re.search(r"^function evalBenchmark\(.*?\n\}", js, re.S | re.M)
    m_bm = re.search(r"^var BENCHMARKS=.*?;$", js, re.M)
    assert m_isn and m_ev and m_bm, "benchmark helpers missing from UI bundle"
    harness = (
        "\n".join([m_bm.group(0), m_isn.group(0), m_ev.group(0)])
        + """
const vo2Cuts = BENCHMARKS.metrics.vo2max.by_sex.male["30-39"];
const resVo2 = evalBenchmark(55.4, vo2Cuts, true, 1);
if (!resVo2 || resVo2.tierIdx !== 3 || !resVo2.isBetter || Math.abs(resVo2.targetRef - 39.7) > 1e-6) {
  throw new Error("VO2max evalBenchmark mismatch: " + JSON.stringify(resVo2));
}
const rhrCuts = BENCHMARKS.metrics.rhr.by_sex.male["30-39"];
const resRhr = evalBenchmark(48, rhrCuts, false, 1);
if (!resRhr || resRhr.tierIdx !== 4 || !resRhr.isBetter || resRhr.diff >= 0) {
  throw new Error("RHR (lower-is-better) evalBenchmark mismatch: " + JSON.stringify(resRhr));
}
"""
    )
    f = tmp_path / "bench_test.js"
    f.write_text(harness)
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.mark.skipif(shutil.which("node") is None, reason="node missing")
def test_js_benchmark_timeline(tmp_path, bundle):
    js = [t for a, t in parse(build_dashboard(bundle)).scripts if not a.get("type")][0]
    m_bm = re.search(r"^var BENCHMARKS=.*?;$", js, re.M)
    m_helpers = re.search(r"^function isn\(.*?\nfunction sumOf\([^\n]*", js, re.S | re.M)
    m_bench = re.search(
        r"^function evalBenchmark\(.*?\nfunction benchmarkTimeline\(.*?\n\}",
        js,
        re.S | re.M,
    )
    assert m_bm and m_helpers and m_bench, "benchmark timeline helpers missing from UI bundle"
    harness = (
        "\n".join([m_bm.group(0), m_helpers.group(0), m_bench.group(0)])
        + """
const acts = [
  {date: "2026-01-10", sport: "running", duration_s: 3600, distance_km: 10, pace_s_per_km: 360, vo2max: 45},
  {date: "2026-01-20", sport: "cycling", duration_s: 7200, max_20min_power_w: 220},
  {date: "2026-03-10", sport: "running", duration_s: 5400, distance_km: 15, pace_s_per_km: 300, vo2max: 55},
  {date: "2026-03-20", sport: "cycling", duration_s: 10800, max_20min_power_w: 290},
  {date: "2026-03-25", sport: "cycling", duration_s: 10800, max_20min_power_w: 280}
];
const health = [];
for (let i = 0; i < 90; i++) {
  const d = day("2026-01-01") + i;
  const improving = i >= 50;
  health.push({
    date: dayStr(d),
    rhr_bpm: improving ? 48 : 62,
    hrv_last_night_ms: improving ? 78 : 48,
    sleep_h: improving ? 8.1 : 6.8
  });
}
const opts = {age: "30-39", sex: "male", peerIdx: 1, weight: 75, bm: BENCHMARKS, peakDays: 60};
const tl = benchmarkTimeline(day("2026-01-25"), day("2026-03-30"), acts, acts, health, Object.assign({stepDays: 7}, opts));
if (tl.length < 8) throw new Error("Expected weekly timeline points, got " + tl.length);
const first = tl[0], last = tl[tl.length - 1];
if (!isn(first.composite) || !isn(last.composite)) throw new Error("Missing composite scores");
if (last.composite <= first.composite + 10) {
  throw new Error("Expected composite improvement over time: " + first.composite + " -> " + last.composite);
}
if (first.values.vo2max !== 45 || last.values.vo2max !== 55) {
  throw new Error("VO2max timeline mismatch: " + first.values.vo2max + " -> " + last.values.vo2max);
}
if (last.values.rhr >= first.values.rhr) {
  throw new Error("Expected RHR drop over time: " + first.values.rhr + " -> " + last.values.rhr);
}
if (!(last.values.eftp > first.values.eftp)) {
  throw new Error("Expected eFTP W/kg gain over time: " + first.values.eftp + " -> " + last.values.eftp);
}
if (last.date !== "2026-03-30") throw new Error("Timeline must include exact end date");
"""
    )
    f = tmp_path / "bench_timeline_test.js"
    f.write_text(harness)
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.mark.skipif(shutil.which("node") is None, reason="node missing")
def test_js_syntax_valid_with_two_tier_coaching_bundle(tmp_path, bundle):
    rich = dict(bundle)
    rich["daily_brief"] = {
        "as_of": "2026-03-10",
        "readiness": {"status": "green", "headline": "Ready — HRV 68 ms", "hrv_ms": 68, "rhr_bpm": 49, "active_flags": []},
        "guardrails": {"long_run_cap_km": 16.5, "longest_run_30d_km": 15.0, "sessions_7d": 4, "hours_7d": 4.2},
        "coach_freshness": [{"sport": "all", "days_behind": 15, "new_activities_since": 7, "refresh_recommended": True, "refresh_reasons": ["15 days since last macro review"]}],
        "recommended_coach_mode": "macro",
    }
    rich["coach_checkins"] = [
        {
            "date": "2026-03-10",
            "readiness": "green",
            "headline": "Good to go",
            "summary": "HRV solid.",
            "today_action": "Easy 45 min.",
            "session_debriefs": [{"activity_id": "1", "title": "Easy Run", "verdict": "good", "summary": "Controlled HR.", "takeaway": "Nice execution."}],
        }
    ]
    rich["coach_notes"] = [{"date": "2026-03-10", "text": "Felt smooth", "rpe": 5, "activity_id": "1"}]
    rich["athlete_context"] = {"goals": [{"name": "Half Marathon", "target_date": "2026-10-15"}], "watchpoints": ["Left calf"]}

    html = build_dashboard(rich)
    assert "http://" not in html and "https://" not in html
    assert embedded(html)["daily_brief"]["recommended_coach_mode"] == "macro"
    js = [t for a, t in parse(html).scripts if not a.get("type")][0]
    js_file = tmp_path / "dash_check.js"
    js_file.write_text(js)
    r = subprocess.run(["node", "--check", str(js_file)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
