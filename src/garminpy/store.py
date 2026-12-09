"""Local JSON data store organized by metric and date."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

DEFAULT_DATA_DIR = Path.home() / ".local/share/garminpy"

# Names of daily-metric directories (kept in sync with metrics.DAILY_METRICS,
# duplicated here so the store has no dependency on the Garmin client).
_NON_METRIC_DIRS = {"activities", "coach"}


def data_dir(base: Path = DEFAULT_DATA_DIR) -> Path:
    """Return the store root. Pure: never creates directories."""
    return Path(base)


def atomic_write_text(path: Path, text: str) -> None:
    """Write text to path atomically (tmp file in the same dir + rename)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def atomic_write_json(path: Path, payload) -> None:
    atomic_write_text(path, json.dumps(payload, indent=2, default=str))


# Sentinel for distinguishing missing/corrupt files from valid JSON `null`.
MISSING = object()


def metric_path(metric: str, cdate: date, base: Path = DEFAULT_DATA_DIR) -> Path:
    """Return the path for <base>/<metric>/<YYYY-MM-DD>.json. Pure: never creates directories."""
    return Path(base) / metric / f"{cdate.isoformat()}.json"


def read_json(path: Path, default=None, *, warn: bool = True):
    """Read a JSON file; return ``default`` (with a stderr warning) if empty/corrupt/unreadable."""
    path = Path(path)
    try:
        text = path.read_text()
    except FileNotFoundError:
        return default
    except OSError as e:
        if warn:
            print(f"warning: cannot read {path}: {e}", file=sys.stderr)
        return default
    if not text.strip():
        if warn:
            print(f"warning: empty JSON file {path}", file=sys.stderr)
        return default
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        if warn:
            print(f"warning: corrupt JSON in {path}: {e}", file=sys.stderr)
        return default


def save(metric: str, cdate: date, payload: dict | list, base: Path = DEFAULT_DATA_DIR) -> Path:
    """Save a JSON payload as <base>/<metric>/<YYYY-MM-DD>.json (atomic)."""
    path = metric_path(metric, cdate, base)
    atomic_write_json(path, payload)
    return path


def load(metric: str, cdate: date, base: Path = DEFAULT_DATA_DIR) -> dict | list | None:
    """Load a previously saved payload, or None if missing/unreadable."""
    return read_json(metric_path(metric, cdate, base))


def list_dates(metric: str, base: Path = DEFAULT_DATA_DIR) -> list[date]:
    """Return sorted list of dates stored for a given metric."""
    metric_dir = Path(base) / metric
    if not metric_dir.is_dir():
        return []
    dates = []
    for f in metric_dir.glob("*.json"):
        try:
            dates.append(date.fromisoformat(f.stem))
        except ValueError:
            continue
    return sorted(dates)


def list_metrics(base: Path = DEFAULT_DATA_DIR) -> list[str]:
    """Return metric names (known daily metrics only) that have stored data."""
    from garminpy.metrics import DAILY_METRICS

    root = Path(base)
    if not root.is_dir():
        return []
    return sorted(
        d.name for d in root.iterdir()
        if d.is_dir() and d.name not in _NON_METRIC_DIRS and d.name in DAILY_METRICS
    )
