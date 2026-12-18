---
name: daily-sync-coach
description: >-
  Run an efficient, low-token end-to-end Garmin Connect update and coaching loop
  in garminpy: incrementally sync the latest metrics and activities, inspect new
  workouts and readiness guardrails, publish a Tier 1 Daily Check-In (and a
  Tier 2 Macro Report refresh only when cadence or physiological triggers fire),
  and atomically refresh the offline HTML dashboard without truncating history.
  Use whenever the user asks to pull/sync their latest Garmin data and get a
  coaching update, daily check-in, or post-workout debrief.
---

# Daily Sync & Two-Tier Coaching Runbook

Run the fast day-to-day **Sync -> Inspect -> Coach -> Rebuild Dashboard** loop in as few tool calls and tokens as possible while maintaining full sports-science rigor.

All evidence standards, schemas, glossary terms, and peer norms are shared from the sibling `sports-coach` skill (single source of truth—never duplicate them):
- Evidence & physiology rules: `../sports-coach/references/sports_science.md`
- Tier 1 Daily Check-In schema: `../sports-coach/references/checkin_schema.md`
- Tier 2 Macro Report schema (with `since_last_report`): `../sports-coach/references/report_schema.md`
- Canonical glossary & benchmarks: `../sports-coach/references/glossary.json`, `../sports-coach/references/benchmarks.json`

## Core Efficiency & Safety Rules
1. **Use `garminpy sync` (never `init` or per-metric `fetch` loops):** `sync` auto-detects per-metric and activity high-water marks, syncs only the 8 `core` analytics metrics (`hrv`, `sleep`, `stats`, `rhr`, `body_battery`, `respiration`, `training_readiness`, `training_status`), range-batches `body_battery` into 1 call per ≤30 days, and runs everything in one shared pool.
2. **Use two-tier coaching (never spam full macro reports daily):**
   - **Default (`recommended_mode == "daily"`):** Save only a compact **Tier 1 Daily Check-In** (`coach checkin save`) with per-workout `session_debriefs`.
   - **When triggered (`recommended_mode == "macro"`, or explicitly requested):** Save today's **Tier 1 Daily Check-In** (if missing) **and** a new versioned **Tier 2 Macro Report** (`coach save all`) containing a `since_last_report` continuity block (`priority_adherence` + `dimension_shifts`).
3. **Never overwrite coaching history silently:** Check `recent_checkins` and `active_macro_report` inside `coach context` first. If a check-in for today or an identical macro version already exists, ask the user before passing `--force`.
4. **Never truncate existing dashboard history:** Before rebuilding `garminpy-dashboard.html`, preserve its existing earliest date (or full store span) via `--ui-from` so daily syncs never shrink an 18-month dashboard back to 180 days.
5. **Strict offline & privacy invariants:** Zero `http://` or `https://` URLs inside check-in or report JSON. Never commit `garminpy-dashboard.html` or files from `~/.local/share/garminpy`.

---

## Fast 5-Step Workflow

### Step 1 — Capture Any Subjective Context (Optional, 0 calls if none given)
If the user mentioned soreness, RPE, travel, illness, sleep quality, or a new race goal in their prompt, record it immediately so both `coach context` and future reviews remember it:
```bash
uv run garminpy coach note "<user note>" [--rpe 1-10] [--soreness 1-5] [--energy 1-5] [--tag <tag>]
uv run garminpy coach profile set [--goal "<goal>"] [--race-date YYYY-MM-DD] [--watchpoint "<watchpoint>"]
```

### Step 2 — Incremental Sync (1 call)
Pull only missing/recent days and new activities:
```bash
uv run garminpy sync --json
```
- If auth fails, stop and tell the user to run `uv run garminpy auth login`.
- Read directly from the JSON output: `new_activities`, `new_health_flags`, `daily_brief` (`readiness`, `guardrails`, `coach_freshness`, `recommended_coach_mode`, `active_priorities`).

### Step 3 — Gather Unified Coaching Context & New-Session Telemetry (1 parallel turn)
Run these in parallel in a single turn:
1. Unified context (automatically lean in `daily` mode, longitudinal in `macro` mode):
   ```bash
   uv run garminpy coach context --mode auto --sport all --days 14 --json
   ```
2. Recent 10-day health table (to distinguish single-night travel/sleep blips from multi-day trends):
   ```bash
   uv run garminpy health daily --from <10d_ago> --json
   ```
3. **Only if `new_activities` is non-empty:**
   - For each new running activity:
     ```bash
     uv run garminpy analyse run <activity_id> --json
     ```
   - For new cycling / mountain / multi-sport activities (to inspect NP, VI, IF, power zones, Grit/Flow, cadence, elevation, decoupling, and catch device FTP miscalibration):
     ```bash
     uv run python -c "import json; from datetime import date; from garminpy.export import export_bundle; b = export_bundle(from_date=date.fromisoformat('<earliest_new_date>'), to_date=date.today()); ids = {<new_ids>}; print(json.dumps([a for a in b['activities'] if a['id'] in ids], indent=2))"
     ```
4. If `garminpy-dashboard.html` already exists, detect its earliest embedded date (so Step 5 preserves the full span):
   ```bash
   uv run python -c "import json, re; from pathlib import Path; p = Path('garminpy-dashboard.html'); m = re.search(r'<script id=\"bundle\" type=\"application/json\">(.*?)</script>', p.read_text(), re.S) if p.exists() else None; b = json.loads(m.group(1)) if m else {}; dates = [h['date'] for h in b.get('health', []) if h.get('date')]; print(min(dates) if dates else '')"
   ```

### Step 4 — Author & Save Coaching Update(s)
Read `../sports-coach/references/sports_science.md` and `../sports-coach/references/checkin_schema.md` (plus `report_schema.md` if `recommended_mode == "macro"`).

1. **Always produce a Tier 1 Daily Check-In (`<today>.json`)** unless one for today already exists and the user did not ask to replace it:
   - Ground `readiness` (`green` / `yellow` / `red`) in 7d vs 28d HRV/RHR/sleep trends and active flags—never overreact to a single noisy night.
   - Include a `session_debriefs` entry for every meaningful newly synced workout (linked by exact string `activity_id` so it renders inside the dashboard's Activity Drilldown).
   - Provide concise `levels` (`beginner`, `intermediate`, `expert`) using canonical terms from `glossary.json` (matching short uppercase acronyms like `HRV`, `RHR`, `NP`, `IF`, `VI`, `EF`, `GCT`, `VAM`, `PPG` case-sensitively) and zero URLs.
   - Save without `--force` (only add `--force` after explicit user confirmation):
     ```bash
     uv run garminpy coach checkin save --in /tmp/checkin.json --model "<model name>" --harness "<harness>"
     ```
2. **Only when `recommended_mode == "macro"` (or user explicitly asked for a full/sport macro report):**
   - Author the 6-dimension × 3-level macro report JSON matching `../sports-coach/references/report_schema.md`.
   - Populate `since_last_report` using `active_macro_report` from `coach context` (`previous_version_id`, `previous_period_to`, `days_elapsed`, `new_activities`, honest `priority_adherence` statuses, and `dimension_shifts`).
   - Save as a new timestamped version (preserving history):
     ```bash
     uv run garminpy coach save <all|sport> --in /tmp/macro.json --model "<model name>" --harness "<harness>"
     ```

### Step 5 — Fast Cached Atomic Dashboard Rebuild & Concise Summary
1. Rebuild the offline dashboard using the mtime-keyed `.cache/export_v1/` cache (sub-second on repeat runs) while preserving the earliest date detected in Step 3:
   ```bash
   uv run garminpy sync --skip-fetch --skip-activities --ui [--ui-from <earliest_date>]
   ```
2. Verify the saved entry (`uv run garminpy coach checkin list --days 7` and, if macro refreshed, `uv run garminpy coach list`).
3. Present a concise summary in chat covering:
   - What synced (metric days + new activities)
   - Today's readiness traffic light & concrete action
   - Key debrief takeaways for each new workout (including any data-quality/device-calibration catches)
   - Next 7 days focus & a clickable link to `garminpy-dashboard.html`
