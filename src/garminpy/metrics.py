"""Registry of fetchable metrics and their Garmin API methods."""

from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from garminconnect import Garmin


# Each metric maps to a Garmin API method taking a single date string (except
# body_battery which accepts a start/end date range).
DAILY_METRICS: dict[str, str] = {
    "stats": "get_stats",
    "heart_rate": "get_heart_rates",
    "steps": "get_steps_data",
    "floors": "get_floors",
    "sleep": "get_sleep_data",
    "stress": "get_all_day_stress",
    "body_battery": "get_body_battery",
    "respiration": "get_respiration_data",
    "spo2": "get_spo2_data",
    "hrv": "get_hrv_data",
    "training_readiness": "get_training_readiness",
    "training_status": "get_training_status",
    "hydration": "get_hydration_data",
    "rhr": "get_rhr_day",
}

# Metrics actively consumed by health, recovery, load analytics, and the dashboard.
CORE_METRICS: tuple[str, ...] = (
    "hrv",
    "sleep",
    "stats",
    "rhr",
    "body_battery",
    "respiration",
    "training_readiness",
    "training_status",
)

# Metrics whose Garmin Connect endpoint supports fetching a multi-day range in one call.
RANGE_METRICS: frozenset[str] = frozenset({"body_battery"})

DEFAULT_RANGE_CHUNK_DAYS = 30


def fetch_metric(client: Garmin, metric: str, cdate: date) -> Any:
    """Fetch a single daily metric for a given date."""
    if metric not in DAILY_METRICS:
        raise ValueError(
            f"Unknown metric '{metric}'. Available: {', '.join(sorted(DAILY_METRICS))}"
        )
    method_name = DAILY_METRICS[metric]
    method = getattr(client, method_name)

    if metric == "body_battery":
        return method(cdate.isoformat(), cdate.isoformat())
    return method(cdate.isoformat())


def fetch_metric_range(
    client: Garmin,
    metric: str,
    start_date: date,
    end_date: date,
    *,
    chunk_days: int = DEFAULT_RANGE_CHUNK_DAYS,
) -> dict[date, Any] | None:
    """Fetch a range-capable metric across ``[start_date, end_date]`` in chunks.

    Returns a mapping ``{day: per_day_payload}`` preserving the exact on-disk
    format of ``fetch_metric`` (e.g. ``[item]`` for ``body_battery``), or ``None``
    if the metric does not support range batching or the response cannot be
    keyed by calendar date (caller should fall back to per-day fetching).
    """
    if metric not in RANGE_METRICS or start_date > end_date:
        return None
    if metric != "body_battery":
        return None

    by_day: dict[date, Any] = {}
    cur = start_date
    step = max(1, int(chunk_days))
    while cur <= end_date:
        chunk_end = min(end_date, cur + timedelta(days=step - 1))
        raw = client.get_body_battery(cur.isoformat(), chunk_end.isoformat())
        if not isinstance(raw, list):
            return None
        if raw:
            matched_any = False
            for item in raw:
                if not isinstance(item, dict):
                    continue
                ds = item.get("date")
                if not isinstance(ds, str):
                    continue
                try:
                    d = date.fromisoformat(ds[:10])
                except ValueError:
                    continue
                if cur <= d <= chunk_end:
                    by_day[d] = [item]
                    matched_any = True
            if not matched_any:
                return None
        cur = chunk_end + timedelta(days=1)
    return by_day


def resolve_metrics(spec: str, *, stored: list[str] | None = None) -> list[str]:
    """Resolve a metric selector ('core', 'all', 'stored', or comma-separated names).

    Preserves order and deduplicates. Raises ``ValueError`` on unknown names.
    """
    avail = list_available()
    avail_set = set(avail)
    tokens = [t.strip().lower() for t in (spec or "").split(",") if t.strip()]
    if not tokens:
        raise ValueError(f"Empty metric specification. Valid: core, stored, all, or {', '.join(avail)}")

    resolved: list[str] = []
    seen: set[str] = set()
    unknown: list[str] = []

    def _add(m: str) -> None:
        if m not in seen:
            seen.add(m)
            resolved.append(m)

    for tok in tokens:
        if tok == "all":
            for m in avail:
                _add(m)
        elif tok == "core":
            for m in CORE_METRICS:
                _add(m)
        elif tok == "stored":
            src = [m for m in (stored or []) if m in avail_set]
            for m in (src if src else CORE_METRICS):
                _add(m)
        elif tok in avail_set:
            _add(tok)
        else:
            unknown.append(tok)

    if unknown:
        raise ValueError(
            f"Unknown metric(s): {', '.join(unknown)}. Valid: core, stored, all, or {', '.join(avail)}"
        )
    return resolved


def list_available() -> list[str]:
    """Return sorted list of available metric names."""
    return sorted(DAILY_METRICS)
