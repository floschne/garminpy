# Daily Check-In & Session Debrief JSON Schema (`schema_version: 1`)

Pass this compact JSON to `uv run garminpy coach checkin save --in <file.json> --model "<model>" --harness "<harness>"`.

Tier 1 check-ins live under `<data-dir>/coach/checkins/<YYYY-MM-DD>.json`. They are intentionally lightweight and fast so day-to-day readiness checks and post-workout debriefs never spam macro report versions or overreact to single-night noise.

```json
{
  "schema_version": 1,
  "date": "2026-12-11",
  "generated_at": "2026-12-11T08:15:00",
  "model": "Human-readable model name",
  "harness": "Antigravity / Claude Code / Cursor / OpenCode / Pi",
  "readiness": "green",
  "headline": "Short actionable headline for today",
  "summary": "2-3 sentence synthesis of overnight HRV/RHR/sleep vs 7d/28d baseline, recent load, and any subjective athlete note.",
  "today_action": "One concrete prescription or micro-adjustment for today/tomorrow (e.g., proceed as planned, swap threshold for Z2, keep run <= 14.5 km).",
  "priority_alignment": "Optional 1-sentence check against the active macro report's top priorities and next-week focus.",
  "session_debriefs": [
    {
      "activity_id": "123456789",
      "sport": "running",
      "title": "Morning Easy 10k",
      "verdict": "good",
      "summary": "1-2 sentence objective interpretation (HR@ref, decoupling, intensity distribution, power/pace execution).",
      "takeaway": "One concrete takeaway or recovery spacing note (e.g., allow 48h before next impact session)."
    }
  ],
  "macro_refresh_needed": false,
  "macro_refresh_reason": null,
  "levels": {
    "beginner": {
      "summary": "Plain-English 2-sentence summary with zero jargon.",
      "today_action": "Simple, directly doable action for today."
    },
    "intermediate": {
      "summary": "Practical coaching summary citing real numbers vs 7d/28d baselines.",
      "today_action": "Quantified session/recovery adjustment."
    },
    "expert": {
      "summary": "Mechanistic summary referencing 7d vs 28d HRV/RHR trends, decoupling, and mechanical/internal load.",
      "today_action": "Specific physiological prescription and guardrail."
    }
  }
}
```

## Validation Rules
- Required top-level strings: `date` (`YYYY-MM-DD`), `readiness` (`"green"`, `"yellow"`, `"red"`, or `"info"`), `headline`, `summary`, `today_action`.
- `session_debriefs` (optional list): each item requires `activity_id` (string), `summary` (string), and `verdict` (`"good"`, `"caution"`, `"attention"`, or `"info"`). Matching `activity_id` entries automatically appear in that activity's drilldown view in the dashboard UI.
- `levels` (optional object): when included, each level (`beginner`, `intermediate`, `expert`) provides `summary` and `today_action` so switching the UI detail toggle adapts the daily check-in too.
- **Offline requirement**: Never include `http://` or `https://` URLs anywhere in check-in text.
- **Overwrite safety**: `garminpy coach checkin save` refuses to overwrite an existing check-in for the same date unless confirmed or invoked with `--force`.
