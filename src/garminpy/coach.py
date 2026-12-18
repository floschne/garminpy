"""Local versioned store and schema validation for AI sports-coaching reports.

Versioned reports live under ``<data-dir>/coach/<sport>/<version_id>.json``
(outside the repo, alongside health/activity data), allowing multiple versions
across different models and generation dates. Legacy flat files at
``<data-dir>/coach/<sport>.json`` are read seamlessly for backwards compatibility.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from importlib import resources
from pathlib import Path
from typing import Any

from garminpy.activities import sport_label
from garminpy.store import DEFAULT_DATA_DIR, atomic_write_json, read_json

COACH_SCHEMA_VERSION = 1
CHECKIN_SCHEMA_VERSION = 1
CONTEXT_SCHEMA_VERSION = 1
LEVELS: tuple[str, ...] = ("beginner", "intermediate", "expert")
VALID_STATUSES: frozenset[str] = frozenset({"good", "caution", "attention", "info"})
VALID_READINESS: frozenset[str] = frozenset({"green", "yellow", "red", "info"})
VALID_ADHERENCE: frozenset[str] = frozenset({"met", "partial", "missed", "na"})
_RESERVED_COACH_DIRS: frozenset[str] = frozenset({"checkins", "notes"})
_RESERVED_COACH_FILES: frozenset[str] = frozenset({"context.json"})

_SPORT_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,48}$")
_VERSION_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,96}$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def normalize_sport_key(sport: str) -> str:
    key = (sport or "all").strip().lower().replace(" ", "_")
    if not _SPORT_RE.match(key):
        raise ValueError(f"Invalid sport key {sport!r}: use lowercase letters, digits, '_' or '-'.")
    if key in _RESERVED_COACH_DIRS or key == "context":
        raise ValueError(f"Reserved coach key {sport!r}: cannot be used as a sport name.")
    return key


def _slug(text: str | None, fallback: str = "model") -> str:
    raw = re.sub(r"[^a-z0-9]+", "-", (text or "").strip().lower()).strip("-")
    return raw[:36] or fallback


def make_version_id(generated_at: str | None, model: str | None = None) -> str:
    """Build a sortable, filesystem-safe version id from timestamp and model name."""
    ts = re.sub(r"[^0-9]", "", (generated_at or "")[:19])
    if len(ts) >= 14:
        stamp = f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}_{ts[8:14]}"
    elif len(ts) >= 8:
        stamp = f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}_000000"
    else:
        stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    return f"{stamp}_{_slug(model, 'unknown')}"


def coach_path(sport: str, base: Path = DEFAULT_DATA_DIR, version_id: str | None = None) -> Path:
    """Return path to a coaching report (versioned subdir if ``version_id`` given, else legacy flat file)."""
    key = normalize_sport_key(sport)
    root = Path(base) / "coach"
    if version_id is not None:
        vid = version_id.strip().lower()
        if not _VERSION_RE.match(vid):
            raise ValueError(f"Invalid version_id {version_id!r}.")
        return root / key / f"{vid}.json"
    return root / f"{key}.json"


def _validate_level_block(block: Any, path: str, *, require_priorities: bool = False) -> list[str]:
    errs: list[str] = []
    if not isinstance(block, dict):
        return [f"{path} must be an object"]
    if not isinstance(block.get("headline"), str) or not block["headline"].strip():
        errs.append(f"{path}.headline must be a non-empty string")
    summary_key = "executive_summary" if require_priorities else "summary"
    if not isinstance(block.get(summary_key), str) or not block[summary_key].strip():
        errs.append(f"{path}.{summary_key} must be a non-empty string")
    if require_priorities:
        pri = block.get("top_priorities")
        if not isinstance(pri, list) or not pri or not all(isinstance(x, str) and x.strip() for x in pri):
            errs.append(f"{path}.top_priorities must be a non-empty list of strings")
    else:
        for list_key in ("findings", "recommendations"):
            vals = block.get(list_key)
            if not isinstance(vals, list) or not all(isinstance(x, str) and x.strip() for x in vals):
                errs.append(f"{path}.{list_key} must be a list of non-empty strings")
    return errs


def load_builtin_glossary() -> list[dict]:
    """Load the canonical multi-level sports-science glossary bundled with garminpy."""
    raw = resources.files("garminpy.ui").joinpath("glossary.json").read_text(encoding="utf-8")
    data = json.loads(raw)
    return data if isinstance(data, list) else []


def load_benchmarks() -> dict:
    """Load the canonical offline age-group and sportiness-tier benchmarks dataset."""
    raw = resources.files("garminpy.ui").joinpath("benchmarks.json").read_text(encoding="utf-8")
    data = json.loads(raw)
    return data if isinstance(data, dict) else {}


def _validate_glossary(glossary: Any) -> list[str]:
    errs: list[str] = []
    if not isinstance(glossary, list):
        return ["glossary must be a list of term objects"]
    for idx, entry in enumerate(glossary):
        p = f"glossary[{idx}]"
        if not isinstance(entry, dict):
            errs.append(f"{p} must be an object")
            continue
        term = entry.get("term")
        if not isinstance(term, str) or not term.strip():
            errs.append(f"{p}.term must be a non-empty string")
        for list_key in ("aliases", "case_sensitive_aliases"):
            if list_key in entry and entry[list_key] is not None:
                vals = entry[list_key]
                if not isinstance(vals, list) or not all(isinstance(x, str) and x.strip() for x in vals):
                    errs.append(f"{p}.{list_key} must be a list of non-empty strings")
        if "category" in entry and entry["category"] is not None:
            if not isinstance(entry["category"], str) or not entry["category"].strip():
                errs.append(f"{p}.category must be a non-empty string")
        has_def = any(
            isinstance(entry.get(k), str) and entry[k].strip()
            for k in ("short", "beginner", "intermediate", "expert")
        )
        if not has_def:
            errs.append(f"{p} must define at least one of 'short', 'beginner', 'intermediate', or 'expert'")
    return errs


def _validate_since_last_report(delta: Any) -> list[str]:
    errs: list[str] = []
    if not isinstance(delta, dict):
        return ["since_last_report must be an object"]
    if not isinstance(delta.get("summary"), str) or not delta["summary"].strip():
        errs.append("since_last_report.summary must be a non-empty string")
    if "previous_version_id" in delta and delta["previous_version_id"] is not None:
        if not isinstance(delta["previous_version_id"], str) or not delta["previous_version_id"].strip():
            errs.append("since_last_report.previous_version_id must be a non-empty string")
    if "priority_adherence" in delta and delta["priority_adherence"] is not None:
        pa = delta["priority_adherence"]
        if not isinstance(pa, list):
            errs.append("since_last_report.priority_adherence must be a list")
        else:
            for idx, item in enumerate(pa):
                p = f"since_last_report.priority_adherence[{idx}]"
                if not isinstance(item, dict):
                    errs.append(f"{p} must be an object")
                    continue
                if not isinstance(item.get("priority"), str) or not item["priority"].strip():
                    errs.append(f"{p}.priority must be a non-empty string")
                st = item.get("status", "na")
                if st not in VALID_ADHERENCE:
                    errs.append(f"{p}.status must be one of {sorted(VALID_ADHERENCE)}, got {st!r}")
    if "dimension_shifts" in delta and delta["dimension_shifts"] is not None:
        ds = delta["dimension_shifts"]
        if not isinstance(ds, list):
            errs.append("since_last_report.dimension_shifts must be a list")
        else:
            for idx, item in enumerate(ds):
                p = f"since_last_report.dimension_shifts[{idx}]"
                if not isinstance(item, dict):
                    errs.append(f"{p} must be an object")
                    continue
                if not isinstance(item.get("id"), str) or not item["id"].strip():
                    errs.append(f"{p}.id must be a non-empty string")
                for sk in ("from_status", "to_status"):
                    sv = item.get(sk)
                    if sv not in VALID_STATUSES:
                        errs.append(f"{p}.{sk} must be one of {sorted(VALID_STATUSES)}, got {sv!r}")
    return errs


def validate_report(report: Any) -> list[str]:
    """Validate a coaching report dict; returns a list of human-readable errors (empty = valid)."""
    if not isinstance(report, dict):
        return ["Report root must be a JSON object"]
    errs: list[str] = []

    sport = report.get("sport")
    if not isinstance(sport, str) or not sport.strip():
        errs.append("sport must be a non-empty string (e.g. 'all', 'running', 'cycling')")
    else:
        try:
            normalize_sport_key(sport)
        except ValueError as e:
            errs.append(str(e))

    ov = report.get("overview")
    if not isinstance(ov, dict):
        errs.append("overview must be an object keyed by level (beginner, intermediate, expert)")
    else:
        for lvl in LEVELS:
            if lvl not in ov:
                errs.append(f"overview missing required level {lvl!r}")
            else:
                errs.extend(_validate_level_block(ov[lvl], f"overview.{lvl}", require_priorities=True))

    dims = report.get("dimensions")
    if not isinstance(dims, list) or not dims:
        errs.append("dimensions must be a non-empty list of dimension objects")
    else:
        seen_ids: set[str] = set()
        for idx, dim in enumerate(dims):
            p = f"dimensions[{idx}]"
            if not isinstance(dim, dict):
                errs.append(f"{p} must be an object")
                continue
            did = dim.get("id")
            if not isinstance(did, str) or not did.strip():
                errs.append(f"{p}.id must be a non-empty string")
            elif did in seen_ids:
                errs.append(f"duplicate dimension id {did!r}")
            else:
                seen_ids.add(did)
            if not isinstance(dim.get("title"), str) or not dim["title"].strip():
                errs.append(f"{p}.title must be a non-empty string")
            status = dim.get("status", "info")
            if status not in VALID_STATUSES:
                errs.append(f"{p}.status must be one of {sorted(VALID_STATUSES)}, got {status!r}")
            lvls = dim.get("levels")
            if not isinstance(lvls, dict):
                errs.append(f"{p}.levels must be an object keyed by level")
            else:
                for lvl in LEVELS:
                    if lvl not in lvls:
                        errs.append(f"{p}.levels missing required level {lvl!r}")
                    else:
                        errs.extend(_validate_level_block(lvls[lvl], f"{p}.levels.{lvl}"))

    if "glossary" in report and report["glossary"] is not None:
        errs.extend(_validate_glossary(report["glossary"]))

    if "since_last_report" in report and report["since_last_report"] is not None:
        errs.extend(_validate_since_last_report(report["since_last_report"]))

    return errs


def prepare_report(
    sport: str,
    report: dict,
    *,
    model: str | None = None,
    harness: str | None = None,
) -> dict:
    """Normalize metadata fields and assign a deterministic ``version_id``."""
    key = normalize_sport_key(sport)
    normalized = dict(report)
    normalized.setdefault("schema_version", COACH_SCHEMA_VERSION)
    normalized["sport"] = key
    normalized.setdefault("sport_label", "All Sports" if key == "all" else sport_label(key))
    if model:
        normalized["model"] = model.strip()
    if harness:
        normalized["harness"] = harness.strip()
    if not normalized.get("generated_at"):
        normalized["generated_at"] = datetime.now().isoformat(timespec="seconds")
    if not normalized.get("version_id"):
        normalized["version_id"] = make_version_id(
            str(normalized["generated_at"]),
            normalized.get("model"),
        )
    normalized.setdefault(
        "disclaimer",
        "Educational sports-science coaching interpretation based on wearable data; not medical advice.",
    )
    return normalized


def save_report(
    sport: str,
    report: dict,
    base: Path = DEFAULT_DATA_DIR,
    *,
    model: str | None = None,
    harness: str | None = None,
    force: bool = False,
) -> Path:
    """Validate and atomically save a versioned coaching report to ``<base>/coach/<sport>/<version_id>.json``.

    Different generation timestamps or models are saved as separate versions without overwriting
    history. Re-saving an identical version id raises ``FileExistsError`` unless ``force`` is True.
    """
    normalized = prepare_report(sport, report, model=model, harness=harness)
    errs = validate_report(normalized)
    if errs:
        raise ValueError("Invalid coaching report:\n- " + "\n- ".join(errs))
    key = normalized["sport"]
    path = coach_path(key, base, version_id=normalized["version_id"])
    if path.exists() and not force:
        raise FileExistsError(
            f"Coaching report version '{normalized['version_id']}' for '{key}' already exists at {path}. "
            "Ask the user for confirmation before overwriting, or pass force=True / --force."
        )
    atomic_write_json(path, normalized)
    return path


def _hydrate_loaded(data: dict, key: str, fallback_vid: str) -> dict:
    out = dict(data)
    out["sport"] = key
    out.setdefault("sport_label", "All Sports" if key == "all" else sport_label(key))
    if not out.get("version_id"):
        out["version_id"] = (
            make_version_id(out.get("generated_at"), out.get("model"))
            if out.get("generated_at")
            else fallback_vid
        )
    return out


def load_all_report_versions(base: Path = DEFAULT_DATA_DIR) -> dict[str, list[dict]]:
    """Load all valid coaching report versions per sport, sorted newest-first."""
    coach_dir = Path(base) / "coach"
    if not coach_dir.is_dir():
        return {}

    by_sport: dict[str, dict[str, dict]] = {}

    def _add(path: Path, default_sport: str, *, prefer: bool) -> None:
        data = read_json(path)
        if not isinstance(data, dict) or validate_report(data):
            return
        try:
            key = normalize_sport_key(str(data.get("sport") or default_sport))
        except ValueError:
            return
        rep = _hydrate_loaded(data, key, path.stem)
        vid = str(rep["version_id"])
        bucket = by_sport.setdefault(key, {})
        if prefer or vid not in bucket:
            bucket[vid] = rep

    # Legacy flat files (<base>/coach/<sport>.json)
    for p in sorted(coach_dir.glob("*.json")):
        if p.name in _RESERVED_COACH_FILES:
            continue
        _add(p, p.stem, prefer=False)

    # Versioned directories (<base>/coach/<sport>/<version_id>.json)
    for sub in sorted(coach_dir.iterdir()):
        if not sub.is_dir() or sub.name in _RESERVED_COACH_DIRS:
            continue
        for p in sorted(sub.glob("*.json")):
            _add(p, sub.name, prefer=True)

    return {
        key: sorted(
            versions.values(),
            key=lambda r: (str(r.get("generated_at") or ""), str(r.get("version_id") or "")),
            reverse=True,
        )
        for key, versions in sorted(by_sport.items())
    }


def load_report_versions(sport: str, base: Path = DEFAULT_DATA_DIR) -> list[dict]:
    """Return all valid coaching report versions for ``sport`` (newest first)."""
    key = normalize_sport_key(sport)
    return load_all_report_versions(base).get(key, [])


def load_report(sport: str, base: Path = DEFAULT_DATA_DIR, *, version: str | None = None) -> dict | None:
    """Load the latest coaching report for ``sport`` (or a specific ``version`` id/prefix)."""
    versions = load_report_versions(sport, base)
    if not versions:
        return None
    if not version:
        return versions[0]
    q = version.strip().lower()
    exact = [r for r in versions if str(r.get("version_id", "")).lower() == q]
    if exact:
        return exact[0]
    matches = [r for r in versions if q in str(r.get("version_id", "")).lower()]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        ids = ", ".join(str(r.get("version_id")) for r in matches[:5])
        raise ValueError(f"Ambiguous version {version!r} for '{sport}'; matches: {ids}")
    return None


def load_all_reports(base: Path = DEFAULT_DATA_DIR) -> dict[str, dict]:
    """Load the latest valid coaching report per sport (backwards-compatible dict)."""
    return {key: vers[0] for key, vers in load_all_report_versions(base).items() if vers}


def list_reports(base: Path = DEFAULT_DATA_DIR, *, latest_only: bool = False) -> list[dict]:
    """Return summary metadata for stored coaching reports (all versions or latest per sport)."""
    all_vers = load_all_report_versions(base)
    rows: list[dict] = []
    for key, vers in sorted(all_vers.items()):
        subset = vers[:1] if latest_only else vers
        for idx, rep in enumerate(subset):
            rows.append({
                "sport": key,
                "sport_label": rep.get("sport_label", "All Sports" if key == "all" else sport_label(key)),
                "version_id": rep.get("version_id"),
                "is_latest": idx == 0,
                "versions_count": len(vers),
                "generated_at": rep.get("generated_at"),
                "model": rep.get("model"),
                "harness": rep.get("harness"),
                "period_from": rep.get("period_from"),
                "period_to": rep.get("period_to"),
                "dimensions": len(rep.get("dimensions") or []),
                "levels": [lvl for lvl in LEVELS if lvl in (rep.get("overview") or {})],
            })
    return rows


# ── Tier 1: Daily Check-Ins & Session Debriefs ──────────────────────────────

def _normalize_date_str(cdate: date | str | None) -> str:
    if cdate is None:
        return date.today().isoformat()
    if isinstance(cdate, datetime):
        return cdate.date().isoformat()
    if isinstance(cdate, date):
        return cdate.isoformat()
    s = str(cdate).strip()
    if not _DATE_RE.match(s):
        raise ValueError(f"Invalid date {cdate!r}: expected YYYY-MM-DD.")
    date.fromisoformat(s)  # validate real calendar date
    return s


def checkin_path(cdate: date | str, base: Path = DEFAULT_DATA_DIR) -> Path:
    """Return path to ``<base>/coach/checkins/<YYYY-MM-DD>.json``."""
    ds = _normalize_date_str(cdate)
    return Path(base) / "coach" / "checkins" / f"{ds}.json"


def validate_checkin(checkin: Any) -> list[str]:
    """Validate a Tier 1 daily check-in dict; returns human-readable errors (empty = valid)."""
    if not isinstance(checkin, dict):
        return ["Check-in root must be a JSON object"]
    errs: list[str] = []

    ds = checkin.get("date")
    if not isinstance(ds, str) or not _DATE_RE.match(ds.strip()):
        errs.append("date must be a YYYY-MM-DD string")
    else:
        try:
            date.fromisoformat(ds.strip())
        except ValueError:
            errs.append(f"date {ds!r} is not a valid calendar date")

    rd = checkin.get("readiness")
    if rd not in VALID_READINESS:
        errs.append(f"readiness must be one of {sorted(VALID_READINESS)}, got {rd!r}")

    for key in ("headline", "summary", "today_action"):
        if not isinstance(checkin.get(key), str) or not checkin[key].strip():
            errs.append(f"{key} must be a non-empty string")

    debriefs = checkin.get("session_debriefs")
    if debriefs is not None:
        if not isinstance(debriefs, list):
            errs.append("session_debriefs must be a list")
        else:
            for idx, item in enumerate(debriefs):
                p = f"session_debriefs[{idx}]"
                if not isinstance(item, dict):
                    errs.append(f"{p} must be an object")
                    continue
                if item.get("activity_id") is None or not str(item["activity_id"]).strip():
                    errs.append(f"{p}.activity_id must be a non-empty string")
                if not isinstance(item.get("summary"), str) or not item["summary"].strip():
                    errs.append(f"{p}.summary must be a non-empty string")
                verdict = item.get("verdict", "info")
                if verdict not in VALID_STATUSES:
                    errs.append(f"{p}.verdict must be one of {sorted(VALID_STATUSES)}, got {verdict!r}")

    lvls = checkin.get("levels")
    if lvls is not None:
        if not isinstance(lvls, dict):
            errs.append("levels must be an object keyed by level (beginner, intermediate, expert)")
        else:
            for lvl, block in lvls.items():
                if lvl not in LEVELS:
                    errs.append(f"levels contains unknown level {lvl!r}")
                    continue
                if not isinstance(block, dict):
                    errs.append(f"levels.{lvl} must be an object")
                    continue
                if not isinstance(block.get("summary"), str) or not block["summary"].strip():
                    errs.append(f"levels.{lvl}.summary must be a non-empty string")
                if not isinstance(block.get("today_action"), str) or not block["today_action"].strip():
                    errs.append(f"levels.{lvl}.today_action must be a non-empty string")

    return errs


def prepare_checkin(
    checkin: dict,
    *,
    cdate: date | str | None = None,
    model: str | None = None,
    harness: str | None = None,
) -> dict:
    """Normalize metadata fields for a Tier 1 daily check-in."""
    out = dict(checkin)
    out.setdefault("schema_version", CHECKIN_SCHEMA_VERSION)
    if cdate is not None:
        out["date"] = _normalize_date_str(cdate)
    elif out.get("date"):
        out["date"] = _normalize_date_str(out["date"])
    else:
        out["date"] = date.today().isoformat()
    if model:
        out["model"] = model.strip()
    if harness:
        out["harness"] = harness.strip()
    if not out.get("generated_at"):
        out["generated_at"] = datetime.now().isoformat(timespec="seconds")
    if isinstance(out.get("session_debriefs"), list):
        norm_debriefs = []
        for item in out["session_debriefs"]:
            if isinstance(item, dict):
                d = dict(item)
                if d.get("activity_id") is not None:
                    d["activity_id"] = str(d["activity_id"])
                d.setdefault("verdict", "info")
                norm_debriefs.append(d)
            else:
                norm_debriefs.append(item)
        out["session_debriefs"] = norm_debriefs
    return out


def save_checkin(
    checkin: dict,
    base: Path = DEFAULT_DATA_DIR,
    *,
    cdate: date | str | None = None,
    model: str | None = None,
    harness: str | None = None,
    force: bool = False,
) -> Path:
    """Validate and atomically save a daily check-in to ``<base>/coach/checkins/<date>.json``."""
    normalized = prepare_checkin(checkin, cdate=cdate, model=model, harness=harness)
    errs = validate_checkin(normalized)
    if errs:
        raise ValueError("Invalid daily check-in:\n- " + "\n- ".join(errs))
    path = checkin_path(normalized["date"], base)
    if path.exists() and not force:
        raise FileExistsError(
            f"Daily check-in for '{normalized['date']}' already exists at {path}. "
            "Ask the user for confirmation before overwriting, or pass force=True / --force."
        )
    atomic_write_json(path, normalized)
    return path


def load_checkins(
    base: Path = DEFAULT_DATA_DIR,
    *,
    days: int | None = None,
    today: date | None = None,
) -> list[dict]:
    """Load valid daily check-ins sorted newest-first."""
    cdir = Path(base) / "coach" / "checkins"
    if not cdir.is_dir():
        return []
    cutoff = (today or date.today()) - timedelta(days=days - 1) if days is not None else None
    out: list[dict] = []
    for p in sorted(cdir.glob("*.json"), reverse=True):
        try:
            d = date.fromisoformat(p.stem)
        except ValueError:
            continue
        if cutoff is not None and d < cutoff:
            continue
        if today is not None and d > today:
            continue
        data = read_json(p)
        if not isinstance(data, dict) or validate_checkin(data):
            continue
        out.append(data)
    out.sort(key=lambda c: (str(c.get("date") or ""), str(c.get("generated_at") or "")), reverse=True)
    return out


def load_checkin(
    cdate: date | str | None = None,
    base: Path = DEFAULT_DATA_DIR,
) -> dict | None:
    """Load a specific daily check-in (or the latest if ``cdate`` is None/'latest')."""
    if cdate is None or (isinstance(cdate, str) and cdate.strip().lower() == "latest"):
        items = load_checkins(base)
        return items[0] if items else None
    p = checkin_path(cdate, base)
    data = read_json(p)
    if not isinstance(data, dict) or validate_checkin(data):
        return None
    return data


# ── Athlete Context & Subjective Notes ──────────────────────────────────────

def context_path(base: Path = DEFAULT_DATA_DIR) -> Path:
    return Path(base) / "coach" / "context.json"


def load_context(base: Path = DEFAULT_DATA_DIR) -> dict | None:
    """Load local athlete context (goals, constraints, watchpoints), or None if absent."""
    data = read_json(context_path(base))
    return data if isinstance(data, dict) else None


def save_context(context: dict, base: Path = DEFAULT_DATA_DIR) -> Path:
    """Validate and atomically save ``<base>/coach/context.json``."""
    if not isinstance(context, dict):
        raise ValueError("Athlete context must be a JSON object.")
    out = dict(context)
    out.setdefault("schema_version", CONTEXT_SCHEMA_VERSION)
    if "preferred_level" in out and out["preferred_level"] is not None:
        if out["preferred_level"] not in LEVELS:
            raise ValueError(f"preferred_level must be one of {LEVELS}, got {out['preferred_level']!r}")
    out["updated_at"] = datetime.now().isoformat(timespec="seconds")
    p = context_path(base)
    atomic_write_json(p, out)
    return p


def note_path(cdate: date | str, base: Path = DEFAULT_DATA_DIR) -> Path:
    ds = _normalize_date_str(cdate)
    return Path(base) / "coach" / "notes" / f"{ds}.json"


def save_note(
    cdate: date | str,
    entry: dict,
    base: Path = DEFAULT_DATA_DIR,
    *,
    append: bool = True,
) -> Path:
    """Save a subjective athlete note under ``<base>/coach/notes/<YYYY-MM-DD>.json``.

    Stores a list of note entries per day (preserving multiple notes on the same date
    when ``append=True``).
    """
    if not isinstance(entry, dict):
        raise ValueError("Note entry must be a JSON object.")
    text = str(entry.get("text") or "").strip()
    if not text:
        raise ValueError("Note text must be a non-empty string.")
    ds = _normalize_date_str(cdate)
    rec: dict[str, Any] = {
        "date": ds,
        "text": text,
        "created_at": entry.get("created_at") or datetime.now().isoformat(timespec="seconds"),
    }
    for key, lo, hi in (("rpe", 1, 10), ("soreness", 1, 5), ("energy", 1, 5)):
        val = entry.get(key)
        if val is not None:
            if isinstance(val, bool) or not isinstance(val, (int, float)) or not (lo <= val <= hi):
                raise ValueError(f"{key} must be between {lo} and {hi}, got {val!r}")
            rec[key] = int(val)
    tags = entry.get("tags")
    if tags:
        rec["tags"] = [str(t).strip().lower() for t in tags if str(t).strip()]
    if entry.get("activity_id") is not None and str(entry["activity_id"]).strip():
        rec["activity_id"] = str(entry["activity_id"]).strip()

    p = note_path(ds, base)
    existing: list[dict] = []
    if append and p.exists():
        raw = read_json(p)
        if isinstance(raw, list):
            existing = [x for x in raw if isinstance(x, dict)]
        elif isinstance(raw, dict):
            existing = [raw]
    existing.append(rec)
    atomic_write_json(p, existing)
    return p


def load_notes(
    base: Path = DEFAULT_DATA_DIR,
    *,
    days: int | None = None,
    today: date | None = None,
) -> list[dict]:
    """Load subjective athlete notes sorted newest-first (flattened across dates)."""
    ndir = Path(base) / "coach" / "notes"
    if not ndir.is_dir():
        return []
    cutoff = (today or date.today()) - timedelta(days=days - 1) if days is not None else None
    out: list[dict] = []
    for p in sorted(ndir.glob("*.json"), reverse=True):
        try:
            d = date.fromisoformat(p.stem)
        except ValueError:
            continue
        if cutoff is not None and d < cutoff:
            continue
        if today is not None and d > today:
            continue
        raw = read_json(p)
        items = raw if isinstance(raw, list) else ([raw] if isinstance(raw, dict) else [])
        for item in items:
            if isinstance(item, dict) and item.get("text"):
                rec = dict(item)
                rec.setdefault("date", d.isoformat())
                out.append(rec)
    out.sort(key=lambda n: (str(n.get("date") or ""), str(n.get("created_at") or "")), reverse=True)
    return out
