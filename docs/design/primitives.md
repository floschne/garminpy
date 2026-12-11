# Agent-facing analysis primitives (design spec)

Status: being implemented (Dec 2026). This spec is the contract between the parallel
builders. **Do not change a public signature without updating this file.**

## Why

Claude (and other code agents) are a primary consumer of garminpy. In practice, most
run analyses ended up as throwaway inline Python re-implementing the same steps:

1. load the per-second time series from `details.json`,
2. smooth grade-adjusted speed (GAP), detect stops,
3. select "steady" samples: a GAP pace band, a km window, and >=60 s after any stop,
4. compute matched-pace metrics (HR, metres per beat, W/bpm, drift, decoupling),
5. normalise HR to a reference pace so runs at different paces compare,
6. per-km / per-250 m splits with GAP, HR, power, cadence, GCT, stride,
7. HR in the first minutes (start-of-run artefacts, "starts elevated" days),
8. a daily overnight-health table (HRV, RHR, sleep, respiration, stress, SpO2, readiness).

Errors we made by hand and the primitives must prevent: comparing different pace bands
(GCT/stride/HR change with pace), comparing late-run laps with early ones (cardiac drift),
including post-stop HR recovery, and reading optical-HR artefacts as physiology.

Principles:
- **Pure functions over plain dataclasses**, no pandas. Every result is JSON-serialisable
  via `dataclasses.asdict`.
- **Every CLI command has `--json`**; JSON output is stable, documented, and uses SI-ish
  units with explicit suffixes (`_s`, `_m`, `_km`, `_bpm`, `_s_per_km`, `_pct`).
- Missing data is `None`, never 0. Never crash on a run without power/GAP/cadence.
- No personal constants hard-coded in library code (dates, goals, HR zones) — defaults
  may exist but must be parameters.
- Paces are seconds per km (float) internally; formatting only at the CLI edge.

## Module `garminpy/timeseries.py`

```python
@dataclass
class Sample:
    t_s: float                 # sumElapsedDuration (fallback sumDuration)
    t_moving_s: float | None   # sumMovingDuration
    dist_m: float | None       # sumDistance
    hr_bpm: float | None       # directHeartRate
    speed_m_s: float | None    # directSpeed
    gap_m_s: float | None      # directGradeAdjustedSpeed
    power_w: float | None      # directPower
    cadence_spm: float | None  # directDoubleCadence (steps/min)
    gct_ms: float | None       # directGroundContactTime
    stride_cm: float | None    # directStrideLength
    vert_ratio_pct: float | None  # directVerticalRatio
    elevation_m: float | None  # directElevation

@dataclass
class Stop:
    t_start_s: float
    duration_s: float

@dataclass
class Split:
    index: int                 # 0-based
    start_m: float
    end_m: float
    gap_pace_s_per_km: float | None
    pace_s_per_km: float | None
    hr_bpm: float | None
    hr_max_bpm: float | None
    power_w: float | None
    cadence_spm: float | None
    gct_ms: float | None
    stride_cm: float | None
    elevation_delta_m: float | None

@dataclass
class HrArtifact:
    kind: str          # "implausible_jump" | "cadence_lock" | "start_spike"
    t_start_s: float
    t_end_s: float
    detail: str

def load_samples(activity_id: str, activity_type: str = "running",
                 base: Path = DEFAULT_DATA_DIR) -> list[Sample]
def rolling_mean(samples: list[Sample], attr: str, window_s: float = 30) -> list[float | None]
def detect_stops(samples, min_pause_s: float = 5, min_speed_m_s: float = 1.0) -> list[Stop]
def select_steady(samples, *, pace_band_s_per_km: tuple[float, float] | None = None,
                  km_window: tuple[float, float] | None = None,
                  exclude_after_stop_s: float = 60, smooth_s: float = 30) -> list[Sample]
def splits(samples, every_m: float = 1000) -> list[Split]
def hr_at(samples, seconds: list[float], tolerance_s: float = 8) -> dict[float, float | None]
def detect_hr_artifacts(samples) -> list[HrArtifact]
```

Artefact heuristics (documented in code):
- `implausible_jump`: HR changes by >=20 bpm within <=15 s while smoothed speed changes
  by <10 % (e.g. 158 -> 131 in 15 s at constant jog = optical artefact).
- `cadence_lock`: |HR - cadence| <= 3 (or |HR - cadence/2| <= 3) for >= 30 s while HR is
  >= 15 bpm off its rolling 2-min median.
- `start_spike`: within the first 6 min, HR rises above the median of minutes 6-10 by
  >= 15 bpm and then drops by >= 15 bpm within 30 s.

## Module `garminpy/compare.py`

```python
DEFAULT_HR_PACE_SLOPE = -0.178   # bpm per (s/km); pooled within-run estimate from one athlete. Recompute yours with pooled_hr_pace_slope().
                                 # Negative: slower pace (more s/km) -> lower HR.

@dataclass
class SteadyMetrics:
    activity_id: str
    date: str                  # ISO
    n_samples: int
    pace_s_per_km: float       # mean GAP pace of the selection
    hr_bpm: float
    m_per_beat: float          # GAP speed * 60 / HR
    w_per_bpm: float | None
    cadence_spm: float | None
    gct_ms: float | None
    stride_cm: float | None
    hr_at_ref_bpm: float | None  # normalised to ref pace
    ref_pace_s_per_km: float | None
    drift_bpm: float | None    # mean HR km [a,a+1) -> km [b,b+1) inside the selection
    decoupling_pct: float | None  # (EF_first_half - EF_second_half)/EF_first_half*100

def steady_metrics(activity_id, samples, *, pace_band_s_per_km=(320, 385),
                   km_window=(1.5, 8.3), ref_pace_s_per_km=350,
                   slope=DEFAULT_HR_PACE_SLOPE, drift_kms=(2.0, 5.5),
                   min_samples=60, activity_date: str = "") -> SteadyMetrics | None
def decoupling_pct(samples, *, km_window, pace_band_s_per_km=None) -> float | None
def normalise_hr(hr_bpm, pace_s_per_km, ref_pace_s_per_km=350, slope=DEFAULT_HR_PACE_SLOPE) -> float
def pooled_hr_pace_slope(sample_sets: list[list[Sample]], **select_kwargs) -> float | None

@dataclass
class RunReport:            # everything an agent needs for "analyse my run from today"
    activity_id: str; date: str; name: str
    distance_km: float; duration_s: float; moving_s: float | None
    avg_hr_bpm: float | None; max_hr_bpm: float | None; training_load: float | None
    splits: list[Split]
    stops: list[Stop]
    hr_at_minutes: dict      # {"2": 135, "3": 129, ...}
    artifacts: list[HrArtifact]
    steady: SteadyMetrics | None
    decoupling_pct: float | None
    avg_hr_excluding_artifacts_bpm: float | None   # time-weighted

def run_report(activity_id, activity_type="running", base=DEFAULT_DATA_DIR, **steady_kwargs) -> RunReport
def trend(activity_ids_with_dates, **steady_kwargs) -> list[SteadyMetrics]   # timeline
```

CLI (new commands on the existing `analyse` group, provided via `register(analyse_group)`
in `garminpy/cli_runs.py`; `cli.py` is wired by the integrator):
- `analyse run [ACTIVITY_ID|latest] [--every 1000] [--json]`
- `analyse compare ACTIVITY_ID [--against ID ...] [--from D --to D] [--band 5:20-6:00]
  [--km 1.5-8.3] [--ref-pace 5:50] [--json]` -> target vs references table
- `analyse trend [--from D --to D] [--since D] [--band ...] [--km ...] [--ref-pace ...]
  [--min-km 5] [--json]` -> per-run normalised HR timeline, with `days_since` if `--since`

## Module `garminpy/health.py`

```python
@dataclass
class HealthDay:
    date: str
    hrv_last_night_ms: float | None; hrv_weekly_ms: float | None; hrv_status: str | None
    rhr_bpm: float | None
    sleep_h: float | None; awake_min: float | None; sleep_score: float | None
    respiration_brpm: float | None
    stress_avg: float | None
    body_battery_charged: float | None
    spo2_pct: float | None
    readiness_score: float | None; readiness_level: str | None

@dataclass
class HealthFlag:
    date: str; kind: str; detail: str   # e.g. "rhr_elevated", "hrv_low", "sleep_fragmented"

def daily_health(base=DEFAULT_DATA_DIR, from_date=None, to_date=None) -> list[HealthDay]
def health_flags(days: list[HealthDay], baseline_days: int = 28) -> list[HealthFlag]
```
Store shapes (verified Dec 2026): `hrv/<d>.json` -> `hrvSummary.{lastNightAvg,weeklyAvg,status}`;
`sleep/<d>.json` -> `dailySleepDTO.{sleepTimeSeconds,awakeSleepSeconds,sleepScores.overall.value}`,
top-level `restingHeartRate`; `stats/<d>.json` -> `restingHeartRate`, `averageStressLevel`;
`respiration/<d>.json` -> `avgSleepRespirationValue`; `spo2/<d>.json` -> `avgSleepSpO2`
(fallback `averageSpO2`); `body_battery/<d>.json` -> list, `[0].charged`;
`training_readiness/<d>.json` -> list or dict, `[0].{score,level}`.
Handle every shape defensively (missing file, list vs dict, null).
Deviation: `training_readiness` lists hold several unordered entries/day; the one with
`inputContext == AFTER_WAKEUP_RESET` is used (else earliest timestamp), not `[0]`.
Garmin `-1` sentinels are treated as None. `multi_day` is emitted on day 2+ of a run.

CLI via `register(cli_root)` in `garminpy/cli_health.py`:
- `health daily [--from D --to D] [--json]`
- `health flags [--from D --to D] [--baseline 28] [--json]`

## Module `garminpy/ui/` (local HTML dashboard)

`build_dashboard(bundle: dict) -> str` returns ONE self-contained HTML file (inline CSS/JS,
no network, hand-rolled SVG charts, light+dark via `prefers-color-scheme`). CLI:
`ui build [-o garminpy-dashboard.html] [--from D]` (wired by integrator; the bundle is
produced by `garminpy/export.py::export_bundle`, written by the integrator).

Bundle schema (`schema_version: 1`):
```json
{
  "schema_version": 1, "generated_at": "ISO", "ref_pace_s_per_km": 350,
  "runs": [{"id": "...", "date": "YYYY-MM-DD", "name": "...", "distance_km": 10.0,
            "duration_s": 3400, "pace_s_per_km": 340, "avg_hr_bpm": 143, "max_hr_bpm": 153,
            "training_load": 116, "hr_at_ref_bpm": 143.2, "decoupling_pct": 0.7,
            "splits": [{"index": 0, "gap_pace_s_per_km": 337, "hr_bpm": 128,
                        "power_w": 301, "cadence_spm": 181, "gct_ms": 245, "stride_cm": 94.9}]}],
  "weekly": [{"week": "2026-W48", "runs": 5, "distance_km": 56.7, "training_load": 679}],
  "health": [ HealthDay as dict ]
}
```
Views: runs table (sortable, click -> drilldown with per-km pace/HR chart), normalised-HR
trend (hr_at_ref_bpm over date), weekly volume bars, overnight health (HRV, RHR, sleep).

## Wave-2 contracts (fixes to existing modules, Dec 2026)

File ownership is exclusive; only the owner edits a file.

| owner | files |
|---|---|
| CLI agent | `cli.py`, new `cli_common.py`, `cli_auth.py`, `cli_fetch.py`, `cli_data.py`, `cli_analyse.py`, `cli_models.py`, `cli_plan.py`, `store.py`, `client.py`, `metrics.py`, `tests/test_cli_*.py` (except `test_cli_runs.py`), `tests/test_store.py` |
| models agent | `load.py`, `tendon.py`, `recovery.py`, new `windows.py`, `tests/test_load.py`, `tests/test_tendon.py`, `tests/test_recovery.py`, `tests/test_windows.py` |
| planner agent | `planner.py`, `tests/test_planner.py` |
| time-series agent | `activities.py`, `intervals.py`, `durability.py`, `efficiency.py`, `criticalspeed.py`, matching tests |
| publication agent | `README.md`, `.gitignore`, `pyproject.toml`, `uv.lock` |

Shared rules:
- Library functions return dataclasses (or lists of them). The CLI serialises JSON with
  `dataclasses.asdict` (plus `date`->ISO via a shared encoder), so library owners may ADD
  fields freely but must not rename/remove fields without updating the CLI call site note
  in their report.
- JSON output envelope (all commands): `{"meta": {"command": str, "from": ISO|None,
  "to": ISO|None, "type": str|None, "count": int|None, "schema_version": 1}, "data": ...}`.
  Numbers are numeric (`pace_s_per_km`, `duration_s`); no formatted strings in JSON except
  where a `_fmt` suffix makes it explicit. Empty results -> `data: []` (or `{}`), exit 0;
  diagnostics go to stderr.
- History before `--from`: load/tendon functions accept keyword args
  `from_date: date | None = None, to_date: date | None = None` and the CLI passes the FULL
  activity history (unfiltered). Functions compute rolling windows on full history,
  extend the daily series to `to_date or date.today()`, and only filter OUTPUT rows/events
  to [from_date, to_date]. Applies to: `tendon_series`, `detect_spikes`, `weekly_rollup`,
  `computed_load_series`, `weekly_load`, `detect_load_spikes`.
- `garmin_load_series` rows gain `age_days: int` and `stale: bool` (older than 3 days vs
  today); ACWR rows gain `ratio_reliable: bool`.
- `today` is injectable everywhere (`today: date | None = None` -> `date.today()`).
- `plan generate`: `--race-date` and `--goal-time` are required; past race date -> UsageError.
  `generate_plan(...)` raises `ValueError` for race_date <= plan start.

## Day-to-Day Sync, Daily Brief & Two-Tier Coaching (Dec 2026)

### Module `garminpy/metrics.py`
- `CORE_METRICS`: 8 daily metrics actively consumed by analytics/UI (`hrv`, `sleep`, `stats`, `rhr`, `body_battery`, `respiration`, `training_readiness`, `training_status`).
- `resolve_metrics(spec: str, *, stored: list[str] | None = None) -> list[str]`: resolves `"core"`, `"stored"`, `"all"`, or comma-separated combinations.
- `fetch_metric_range(client, metric, start_date, end_date, *, chunk_days=30) -> dict[date, Any] | None`: range-batches `body_battery` into ≤30-day slices and returns per-day `[item]` payloads (or `None` to trigger per-day fallback).

### Module `garminpy/sync.py` & `garminpy/cli_sync.py`
- `plan_sync(data_dir, *, metrics, today=None, ...) -> SyncPlan`: computes per-metric and activity high-water marks, respecting `lookback_days` (default 2) and `max_gap_days` (default 30).
- `run_sync(client, plan, data_dir, ...) -> SyncSummary`: executes range-batched metrics, per-day metrics, and activity list/details/splits through one shared `_FetchPool` and returns a structured delta (`new_activities`, `new_health_flags`, `daily_brief`).
- CLI: `garminpy sync [--metrics core|stored|all] [--dry-run] [--ui] [-o PATH] [--ui-days 180] [--json]`.

### Module `garminpy/daily.py`
- Dataclasses: `ReadinessSignal`, `GuardrailStatus`, `CoachFreshness`, `DailyBrief`.
- `compute_daily_brief(base=DEFAULT_DATA_DIR, *, today=None, ...) -> DailyBrief`: zero-token deterministic readiness traffic light, 110% long-run cap & spike check, Garmin ACWR, coach report staleness & refresh triggers.
- `build_coach_context(base=DEFAULT_DATA_DIR, *, mode="auto", sport="all", days=14, today=None) -> dict`: single-call agent context combining `daily_brief`, `athlete_context`, `recent_notes`, `recent_checkins`, `active_macro_report`, `recent_activities`, and (in `macro` mode) longitudinal analytics.

### Module `garminpy/coach.py` (Two-Tier Extensions)
- Tier 1 check-ins (`<data-dir>/coach/checkins/<YYYY-MM-DD>.json`): `validate_checkin`, `prepare_checkin`, `save_checkin`, `load_checkin`, `load_checkins`.
- Athlete context (`<data-dir>/coach/context.json`): `load_context`, `save_context`.
- Subjective notes (`<data-dir>/coach/notes/<YYYY-MM-DD>.json`): `save_note`, `load_notes`.
- Tier 2 macro reports accept optional `since_last_report` continuity block (`previous_version_id`, `summary`, `priority_adherence`, `dimension_shifts`).

### Export Cache (`garminpy/export.py`)
- Per-activity derived running/cycling time-series fields cached under `<data-dir>/.cache/export_v1/` keyed by `(cache_version, sport, ref_pace_s_per_km, details_sig, splits_sig)`.
- Bundle (`schema_version: 1`) gains additive fields `daily_brief`, `coach_checkins`, `coach_notes`, `athlete_context`.
- `build_dashboard_file` writes atomically via `store.atomic_write_text`.
