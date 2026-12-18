# Coaching Report JSON Schema & Audience-Level Rubric

## Required JSON Schema (`schema_version: 1`)

Pass this JSON to `uv run garminpy coach save <sport> --in <file.json>`.

```json
{
  "schema_version": 1,
  "sport": "all",
  "sport_label": "All Sports",
  "model": "Claude Opus 4 / Gemini 4 / GPT-5 (human-readable model name)",
  "harness": "Antigravity / Claude Code / Cursor / OpenCode / Pi",
  "generated_at": "2026-12-09T02:20:00",
  "period_from": "2025-06-10",
  "period_to": "2026-12-09",
  "disclaimer": "Educational sports-science coaching interpretation based on wearable data; not medical advice.",
  "overview": {
    "beginner": {
      "headline": "Short motivating headline in plain language",
      "executive_summary": "2–4 sentences explaining the big picture in everyday terms.",
      "top_priorities": [
        "Clear, simple action #1",
        "Clear, simple action #2",
        "Clear, simple action #3"
      ],
      "next_week_focus": "Concrete, friendly focus for the next 7 days."
    },
    "intermediate": {
      "headline": "Clear coaching headline with key trend",
      "executive_summary": "3–4 sentences summarizing fitness, load, recovery, and key limiter with real numbers.",
      "top_priorities": ["...", "...", "..."],
      "next_week_focus": "Actionable weekly structure / guardrail."
    },
    "expert": {
      "headline": "Precise physiological assessment headline",
      "executive_summary": "3–5 sentences integrating autonomic trends, mechanical/internal load dissociation, durability/resilience, and intensity distribution with exact metrics and caveats.",
      "top_priorities": ["...", "...", "..."],
      "next_week_focus": "Specific physiological prescription with intensity/spacing targets."
    }
  },
  "dimensions": [
    {
      "id": "fitness_aerobic",
      "title": "Aerobic Fitness & Performance Trajectory",
      "status": "good",
      "key_metrics": [
        {"label": "Metric Name", "value": "154 bpm", "delta": "-4 bpm vs 90d ago"}
      ],
      "levels": {
        "beginner": {
          "headline": "...",
          "summary": "...",
          "findings": ["..."],
          "recommendations": ["..."]
        },
        "intermediate": {
          "headline": "...",
          "summary": "...",
          "findings": ["..."],
          "recommendations": ["..."]
        },
        "expert": {
          "headline": "...",
          "summary": "...",
          "findings": ["..."],
          "recommendations": ["..."]
        }
      }
    }
  ],
  "references": [
    {
      "citation": "Frandsen SB et al. (2025). How much running is too much? Br J Sports Med 59(17):1203-1210.",
      "topic": "Single-session mechanical spikes vs ACWR"
    }
  ],
  "since_last_report": {
    "previous_version_id": "2026-11-25_090000_claude-opus-4",
    "previous_period_to": "2026-11-25",
    "days_elapsed": 14,
    "new_activities": 9,
    "summary": "2-3 sentence progress delta summarizing key physiological shifts since the prior macro report.",
    "priority_adherence": [
      {
        "priority": "Keep 80% of runs under 152 bpm",
        "status": "met",
        "note": "7 of 8 runs stayed strictly in Zone 1-2."
      }
    ],
    "dimension_shifts": [
      {
        "id": "recovery_autonomic",
        "from_status": "caution",
        "to_status": "good",
        "note": "7-day HRV stabilized +6 ms above prior dip."
      }
    ]
  },
  "glossary": [
    {
      "id": "optional_custom_term",
      "term": "Custom Term",
      "aliases": ["optional alias"],
      "case_sensitive_aliases": ["CT"],
      "category": "Optional Category",
      "beginner": "Plain-English tooltip explanation for beginners.",
      "intermediate": "Practical coaching tooltip explanation.",
      "expert": "Mechanistic / statistical tooltip explanation (no http/https URLs)."
    }
  ]
}
```

## Optional `glossary` & Highlighting Rules
- The dashboard UI automatically loads the canonical glossary from `references/glossary.json` (mirrored in `src/garminpy/ui/glossary.json`) and highlights matching terms in the Coach tab with styled, level-aware tooltips.
- You may include an optional top-level `"glossary"` array to add sport-specific terms or override a built-in explanation for this report.
- Each entry requires `"term"` and at least one definition (`"beginner"`, `"intermediate"`, `"expert"`, or `"short"`). Short uppercase acronyms (`<=3` chars) or entries listed in `"case_sensitive_aliases"` match case-sensitively so common words (e.g. `"if"`) are never falsely highlighted.
- **Offline requirement:** Never include `http://` or `https://` URLs in `references`, `glossary`, or prose — the dashboard enforces a strict no-network invariant.

## Overwrite Safety
- `garminpy coach save` refuses to overwrite an existing `<sport>.json` report unless confirmed interactively or invoked with `--force`. Always check `garminpy coach list --json` and ask the user before overwriting an existing report.

## Valid Status Values
- `"good"` — Positive trajectory, well-controlled risk, solid baseline.
- `"caution"` — Mixed signal or emerging imbalance worth adjusting proactively.
- `"attention"` — Clear limiter, spike, or multi-day recovery/load warning needing immediate action.
- `"info"` — Observational / context / data-quality note.

## Standard 6 Dimensions
Include all 6 dimensions (adapt metrics and interpretation to `sport="all"` or the specific `sport`):
1. `fitness_aerobic` — **Aerobic Fitness & Performance Trajectory**
2. `load_injury` — **Training Load, Progression & Injury Risk**
3. `recovery_autonomic` — **Recovery, Autonomic Readiness & Sleep**
4. `durability_intensity` — **Durability, Resilience & Intensity Distribution**
5. `multimodal_strength` — **Cross-Training, Concurrent Strength & Biomechanics**
6. `data_quality` — **Data Integrity & Measurement Caveats**

## Writing Rubric by Level

### Beginner (`beginner`)
- **Audience:** Everyday active person or newer athlete who wants clear, encouraging, zero-jargon guidance.
- **Style:** Plain English, short sentences, concrete everyday analogies (e.g., "think of your heart as a car engine — running the same speed at a lower heart rate means your engine is running more efficiently"; "your lungs get fitter faster than your tendons, so sudden long-run jumps can irritate joints even when breathing feels easy").
- **Avoid:** Unexplained acronyms (RMSSD, ACWR, SWC, Pa:Hr, TID, RFD, PPG). If mentioning HRV or Zones, explain them in 5 words ("HRV, a measure of overnight recovery").
- **Recommendations:** 2–3 simple, directly doable habits.

### Intermediate (`intermediate`)
- **Audience:** Committed recreational endurance/multi-sport athlete familiar with Zone 2, tempo, HRV, resting HR, cardiac drift, training load, and deload weeks.
- **Style:** Practical coach-to-athlete voice; cite the athlete's real numbers, trends, and dates; give concrete session structures and guardrails (e.g., "keep your next long run ≤16.5 km", "target ≥7.5 h sleep and keep 80% of runs under 152 bpm").
- **Recommendations:** 2–4 specific, quantified training adjustments.

### Expert (`expert`)
- **Audience:** Experienced endurance athlete, coach, or sports-science-literate reader who wants full mechanistic rigor.
- **Style:** Domain terminology ($\ln\text{RMSSD}$ 7d vs 30d SWC & CV, mechanical vs. internal load dissociation, Frandsen 2025 single-session hazard ratio, Impellizzeri ACWR coupling critique, Maunder/Jones physiological resilience, $\text{Pa:Hr}$ aerobic decoupling, pyramidal vs. polarized TID, collagen remodeling window 36–72 h, Schumann 2022 concurrent RFD interference, optical PPG cadence-lock/motion artifacts).
- **Include:** Exact statistical figures, literature citations, confidence caveats, and nuanced trade-offs.
