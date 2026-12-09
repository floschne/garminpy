# garminpy

A local-first CLI and offline multi-sport dashboard for downloading, storing, and analysing your Garmin Connect data. Everything lives on your machine as plain JSON — no cloud server, no database, and zero network requests inside the generated dashboard.

> [!WARNING]
> **All code in this repository is 100% AI-generated.** No line was written by hand. It has an automated test suite and has been used on real Garmin data, but it has not been reviewed line by line by a human. Read the code before relying on it, and expect rough edges.

## ✨ Features

- 🏃 **Multi-Sport Offline Dashboard** — Filter across all sports or drill into specific disciplines (`Running`, `Cycling` → `Gravel Cycling`, `Road Biking`, `Mountain Biking`, `Hiking`, `Skiing`, `Strength`, `Swimming`, and more) inside one self-contained HTML file.
- 📊 **Rich Sport Telemetry** — Track running efficiency & cardiac drift (`HR@ref`, decoupling, GCT, stride), cycling power (`eFTP`, Normalized Power, `EF W/bpm`, `IF`, `VI`, `5s–60m` Peak Power Curve, Power Zones `Z1–Z7`, `Pw:Hr` decoupling, `Grit/Flow`), and alpine stats (`VAM`, peak altitude, vertical descent).
- 📈 **Interactive Trends & Overnight Health** — Explore 25+ activity metrics alongside HRV, resting HR, and sleep with clickable hide/show legends, smooth day-by-day hover crosshairs, and Average, Rolling Mean/Median, Linear, and Quadratic trend fits.
- 🏆 **Age-Group & Sportiness Benchmarks** — Compare your VO2max, resting HR, HRV, weekly volume, sleep, running pace, and cycling `W/kg` against peer-reviewed norms from **Average Adult** up to **Trained**, **Competitive**, and **Elite** (FRIEND 2022, Quer 2020, McKay 2022, Coggan & Allen, WMA, Walsh 2021 — bundled offline).
- 🧠 **Multi-Level AI Coaching & Version History** — View evidence-based coaching reports tailored to **Beginner**, **Intermediate**, or **Expert** depth, switch across saved versions by AI model and date, and hover over highlighted sports-science terms for level-adapted definitions.
- ⚡ **Fast, Safe Local Sync** — Guided `garminpy init` setup with parallel downloads, jitter, automatic rate-limit retries, automatic skipping of already-cached history, and overwrite confirmations so nothing is clobbered silently.
- 🔒 **Private by Design** — Your health and GPS data stay in `~/.local/share/garminpy`; the HTML dashboard works completely offline.

---

## 🚀 Installation

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

**Install as a CLI tool:**

```bash
uv tool install git+https://github.com/floschne/garminpy
garminpy --help
```

**Or run from a local clone:**

```bash
git clone https://github.com/floschne/garminpy.git
cd garminpy
uv sync
uv run garminpy --help
```

## ⚡ Quick Start

### Guided setup (`garminpy init`)

Log in, download daily health metrics and activities across all sports, prepare coaching storage, and build your offline dashboard in one step:

```bash
garminpy init --open
```

By default, `garminpy init` defaults to the last 30 days, shows an estimated API request count before downloading, and prompts you interactively for date range, metrics, sports, and overwrite confirmations. Cached older days and activities are skipped automatically (the last 2 days and empty files are always re-fetched) unless you pass `--force`.

For non-interactive / scripted runs:

```bash
garminpy init --from 2025-06-01 --yes --open             # use flags/defaults without prompting
garminpy init --from 2025-06-01 --yes --force --open     # re-download cached data & overwrite dashboard
```

### Step-by-step commands

```bash
garminpy auth login                                       # save OAuth tokens to ~/.garminconnect
garminpy activities --type all --from 2025-06-01          # download activities + time series + splits
garminpy fetch hrv -d "$(date +%F)" -n 90                 # back-fill 90 days of a daily metric
garminpy ui build --from 2025-06-01 --open                # build & open garminpy-dashboard.html
```

## 🛠️ Everyday CLI Commands

| Command | What it does |
|---|---|
| `garminpy init` | Guided setup: auth check, fetch metrics & activities, prepare coach store, build dashboard |
| `garminpy fetch <metric>` | Fetch daily metrics (`stats`, `heart_rate`, `steps`, `floors`, `sleep`, `stress`, `body_battery`, `respiration`, `spo2`, `hrv`, `training_readiness`, `training_status`, `hydration`, `rhr`) |
| `garminpy activities --type all` | Download activity index, per-second time series, and lap splits across sports |
| `garminpy data metrics\|show\|dump` | Inspect locally stored health metrics and date ranges |
| `garminpy analyse list\|summary\|weekly\|zones` | Activity tables, aggregate stats, weekly volume, and HR zone breakdowns (`--type all` or any sport) |
| `garminpy analyse run [id\|latest]` | Single-run report: splits, stops, optical-HR artefact detection, steady metrics, decoupling |
| `garminpy analyse compare\|trend\|durability\|efficiency\|tendon\|load\|critical-speed\|recovery` | Longitudinal fitness, mechanical/cardiovascular load, durability, and recovery models |
| `garminpy health daily\|flags` | Overnight health table and multi-day anomaly flags |
| `garminpy coach list\|show\|save` | Manage versioned multi-level coaching reports stored per sport, date, and model |
| `garminpy ui build [--open] [--force]` | Build the offline single-file HTML dashboard |
| `garminpy plan generate -r YYYY-MM-DD -g H:MM` | Research-grounded marathon plan generator (`plan evidence` lists citations) |

Run `<command> --help` on any subcommand for full options. Existing coaching versions and dashboard files are never overwritten silently unless confirmed or passed `--force`.

## 📁 Data Layout & Privacy

All downloaded data lives outside the repository under `~/.local/share/garminpy` (override with `--data-dir` or `GARMINPY_DATA_DIR`; auth tokens live in `~/.garminconnect` or `GARMINPY_TOKEN_DIR`):

```text
<data dir>/
  <metric>/<YYYY-MM-DD>.json                       daily health metrics
  activities/<type>/list.json                      activity index
  activities/<type>/<id>/{summary,details,splits}.json
  coach/<sport>/<YYYY-MM-DD_HHMMSS>_<model>.json   versioned coaching reports
```

Keep `<data dir>`, `~/.garminconnect`, and `garminpy-dashboard.html` out of git — they contain private health and GPS data.

## 🤖 Using with Coding Agents

Every CLI command supports `--json` with a stable `{meta, data}` envelope, and the repository includes a reusable cross-harness `sports-coach` skill. See [AGENTS.md](AGENTS.md) and [.agents/skills/sports-coach/SKILL.md](.agents/skills/sports-coach/SKILL.md) for agent instructions, JSON contracts, and skill workflows.

## 🧪 Development

```bash
uv sync
uv run pytest -q
```

See [docs/design/primitives.md](docs/design/primitives.md) for module contracts and design notes.

---

## ⚠️ Disclaimer

- **Not affiliated with Garmin:** `garminpy` is an independent project and is not affiliated with or endorsed by Garmin.
- **Unofficial API:** It relies on the unofficial [`garminconnect`](https://github.com/cyberjunky/python-garminconnect) library, which may break without notice and may conflict with Garmin's Terms of Service. Use it only with **your own account**, keep download rates moderate, and use it at your own risk.
- **Not medical advice:** Fitness estimates, load ratios, benchmarks, coaching reports, and training plans are educational heuristics — consult a qualified healthcare or sports-medicine professional for injuries or health concerns.

## License

MIT — see [LICENSE](LICENSE).

## Acknowledgements

- [python-garminconnect](https://github.com/cyberjunky/python-garminconnect) for the Garmin Connect API client.
- [garth](https://github.com/matin/garth) for Garmin SSO authentication and token handling.
