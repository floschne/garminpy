# garminpy

Tool for fetching, storing, and analysing Garmin Connect data. CLI-first; coding agents are a primary consumer.

## Quick reference

Global options go BEFORE the subcommand: `--data-dir PATH` (env `GARMINPY_DATA_DIR`, default `~/.local/share/garminpy`) and `--token-dir PATH` (env `GARMINPY_TOKEN_DIR`, default `~/.garminconnect`).

```bash
uv run garminpy --help
uv run garminpy auth login                 # interactive; saves tokens to the token dir
uv run garminpy auth status                # verify tokens work
uv run garminpy fetch <metric>             # fetch today, save to store
uv run garminpy fetch <metric> -d 2025-01-01 -n 30       # 30 days going backwards from -d (skips stored past days)
uv run garminpy fetch <metric> -d 2025-01-01 -n 30 --force  # re-download days already on disk
uv run garminpy fetch <metric> --print --no-save         # one JSON envelope on stdout (data = [{date, data}])
uv run garminpy activities --type running --from 2024-01-01   # index + details + splits (or --type all)
uv run garminpy activities --force                       # re-download details/splits already on disk
uv run garminpy data metrics [--json]                    # stored metrics + date ranges
uv run garminpy data dates <metric> [--json]
uv run garminpy data show <metric> <date>                # always JSON envelope (data = raw payload)
uv run garminpy data dump <metric> -f 2025-01-01 -t 2025-01-31   # always JSON envelope (data = [{date, data}])
```

Network commands (`auth`, `fetch`, `activities`) write status lines to stderr, abort on auth errors or exhausted rate-limit retries, and exit 1 if any day/download failed. `fetch` and `activities` need valid tokens when hitting the network; otherwise they fail with a hint to run `auth login`. `fetch` skips older days already on disk with non-empty data (the last 2 days — today and yesterday — plus empty/corrupt files are always re-fetched) unless `--force`; `activities` merges `list.json` by `activityId` and skips existing non-empty details/splits unless `--force`. Both run downloads in parallel (`--workers/-w`, default 2) with per-request jitter (`--delay`, default 0.75s) and coordinated exponential backoff retries (`--retries`, default 4) on 429/transient errors.

## JSON envelope

Every `--json` command (and `data show/dump`, `fetch --print`) prints exactly ONE document on stdout:

```json
{"meta": {"command": "analyse list", "from": "2026-11-01"|null, "to": null, "type": "running"|null,
          "count": 22|null, "schema_version": 1},
 "data": ...}
```

- Empty results: `data` is `[]` or `{}`, exit 0; human messages go to stderr, never stdout.
- Numbers are numeric with unit suffixes: `pace_s_per_km`, `duration_s`, `distance_km`, `avg_hr_bpm`, `avg_cadence_spm`, `avg_power_w`, `_pct`, `_m`. Dates are ISO strings. NaN/inf become null. Missing values are null, never 0.

## Analyse commands

Activity commands take `--from/-f`, `--to/-t` (YYYY-MM-DD, inclusive), `--type/-T` (default `running`), `--json`.

```bash
uv run garminpy analyse list                          # activities with key stats
uv run garminpy analyse summary                       # aggregate stats (runs_per_week uses inclusive span)
uv run garminpy analyse weekly                        # weekly volume/intensity
uv run garminpy analyse zones                         # HR zone distribution
uv run garminpy analyse progress --window 5           # rolling mean over N consecutive activities
uv run garminpy analyse splits <activity_id>          # per-lap splits (any stored type)
uv run garminpy analyse intervals <activity_id>       # fast/recovery segments from time series
uv run garminpy analyse intervals <id> --fast-threshold 4.8 --slow-threshold 5.8   # min/km; PERSONAL defaults, tune per athlete
uv run garminpy analyse run [<id>|latest]             # full single-run report (splits, stops, artefacts, steady metrics)
uv run garminpy analyse compare <id> [--against ID ...]  # matched-pace comparison
uv run garminpy analyse trend                         # normalised-HR timeline per run
uv run garminpy analyse tendon [--runs] [--daily]     # mechanical-load model + acute:chronic spikes
uv run garminpy analyse load                          # cardiovascular ACWR (Garmin daily ratio + local cross-check)
uv run garminpy analyse efficiency [--by week] [--runs]   # Efficiency Factor by run type + durability gap
uv run garminpy analyse durability [--all-types]      # aerobic decoupling per run
uv run garminpy analyse critical-speed [--by week]    # Critical Speed + D' from best efforts
uv run garminpy analyse recovery --days 30            # HRV/RHR trend; takes --from/--to/--days/--json (no --type)
uv run garminpy health daily|flags [--from D --to D] [--json]   # overnight health table / anomaly flags
uv run garminpy ui build [-o garminpy-dashboard.html] [--type all] [--from D] [--open] [--force]   # offline multi-sport HTML dashboard (refuses overwrite without confirm/--force; never commit)
uv run garminpy sync [--ui] [-o PATH] [--dry-run] [--metrics core|stored|all] [--json]  # fast incremental day-to-day catch-up + daily brief + optional atomic dashboard refresh
uv run garminpy init [--from D] [--to D] [--metrics all] [--type all] [--yes] [--force] [--open]     # interactive-by-default initial backfill: auth, fetch, activities, coach prep, dashboard
uv run garminpy coach context [--mode auto|daily|macro] [--sport all] [--days 14] [--json]           # single-call coaching context (readiness, guardrails, notes, checkins, macro digest)
uv run garminpy coach checkin save --in <checkin.json> [--date D] [--model M] [--harness H] [--force]
uv run garminpy coach checkin list|show [YYYY-MM-DD|latest] [--json]
uv run garminpy coach note "text" [--rpe 1-10] [--soreness 1-5] [--energy 1-5] [--tag T] [--activity ID]
uv run garminpy coach notes [--days 14] [--json]
uv run garminpy coach profile show|set [--goal G] [--race-date D] [--constraint C] [--watchpoint W]
uv run garminpy coach save <all|sport> --in <report.json> [--model M] [--harness H] [--force]        # store versioned multi-level macro coaching report (<sport>/<ts>_<model>.json)
uv run garminpy coach list [--latest-only] [--json]
uv run garminpy coach show <sport> [--version ID] [--level beginner|intermediate|expert] [--json]
```

### Recipes for agents

- "Analyse my run from today": `analyse run latest --json` (splits, stops, HR at minutes 2/3/5/8/12, optical-HR artefacts, steady matched-pace metrics, decoupling, artefact-free avg HR). Refresh first with `activities --from <today>`.
- "Am I fitter than in September?": `analyse compare <id> --from 2026-09-01 --to 2026-09-30 --band 5:20-6:00 --km 1.5-8.3 --json`. Never compare different pace bands or late-run vs early-run laps.
- Comeback / fitness timeline: `analyse trend --from D --since <return date> --json` (`hr_at_ref_bpm`, lower = fitter; ignore sessions with few steady samples, i.e. intervals).
- Overnight health / illness vs one-night dips: `health daily --json` and `health flags --json` (`multi_day` = RHR up + HRV down >= 2 nights).

`tendon` and `load` compute rolling windows over the FULL stored history and only filter output to `--from/--to`, so `--from` never truncates the baseline.

## Plan commands

Research-grounded plan generator (long-run 110% rule as primary governor; ACWR as a contested secondary guardrail). `--race-date` and `--goal-time` are REQUIRED; past race dates are rejected.

```bash
uv run garminpy plan generate -r 2027-04-25 -g 3:30            # week-by-week plan
uv run garminpy plan generate -r 2027-04-25 -g 3:30 --mode guardrails   # per-week upper bounds only
uv run garminpy plan generate -r 2027-04-25 -g 3:30 -l 21 -k 50 --json  # long-run cap, weekly-volume ceiling
uv run garminpy plan evidence [--json]                          # cited evidence base
```

## Available metrics

`stats`, `heart_rate`, `steps`, `floors`, `sleep`, `stress`, `body_battery`, `respiration`, `spo2`, `hrv`, `training_readiness`, `training_status`, `hydration`, `rhr`

## Project layout

```
src/garminpy/
  cli.py            root group (--data-dir, --token-dir) + wiring
  cli_common.py     date ParamType, shared options, JSON envelope (emit), loaders, confirm_overwrite
  cli_auth.py cli_fetch.py cli_data.py cli_init.py cli_sync.py cli_coach.py cli_analyse.py cli_models.py cli_plan.py
  cli_runs.py       analyse run/compare/trend      cli_health.py   health group
  stats.py          list/summary/weekly/progress/zones/splits aggregation (dataclasses)
  client.py metrics.py store.py sync.py daily.py coach.py  Garmin client, metric presets/batching, store, sync engine, zero-token daily brief, two-tier coach store
  activities.py timeseries.py compare.py intervals.py health.py export.py cli_ui.py
  ui/               modular offline UI assets (template.html, styles.css, lib.js, views.js, glossary.json, benchmarks.json, dashboard.py)
  tendon.py load.py windows.py efficiency.py durability.py criticalspeed.py recovery.py planner.py
```

## Data layout

```
<data-dir>/
  <metric>/<YYYY-MM-DD>.json                daily health metrics
  activities/<type>/list.json               activity index (merged by activityId)
  activities/<type>/<id>/{summary,details,splits}.json
  coach/context.json                        athlete profile (goals, constraints, watchpoints)
  coach/notes/<YYYY-MM-DD>.json             subjective athlete notes (RPE, soreness, tags)
  coach/checkins/<YYYY-MM-DD>.json          Tier 1 daily check-ins & session debriefs
  coach/<sport>/<version_id>.json           Tier 2 versioned macro coaching reports (legacy coach/<sport>.json also read)
  .cache/export_v1/<type>_<id>.json         mtime-keyed derived export cache (auto-invalidated, ignored by data metrics)
```

Corrupt or empty JSON files produce a warning on stderr and are treated as missing.

## Design notes

- Library functions return dataclasses; the CLI serialises with the shared encoder. Pure computation lives outside `cli_*.py`.
- Contracts between modules: `docs/design/primitives.md`.
- Auth tokens live in the token dir; data in the data dir. No config files.

## Development

- `uv` for deps; run tests with `uv run pytest -q`.
- CLI tests use `CliRunner` over synthetic data (`synth_store` fixture) and a fake client; never hit the network or copy real data into the repo.
