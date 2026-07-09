"""WebSocket API for Energy Cost Compare.

Registers the command:
    energy_cost_compare/weekday_average

The client sends only `weeks` (and optionally `weekday`). The server reads
cost statistic IDs directly from the energy manager, queries the recorder
database, groups hourly rows by matching weekday, and returns a per-hour
cumulative average and std-dev — 48 numbers instead of ~840 raw rows.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.components.energy import async_get_manager
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util


def async_setup(hass: HomeAssistant) -> None:
    """Register WebSocket commands."""
    websocket_api.async_register_command(hass, ws_weekday_average)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "energy_cost_compare/weekday_average",
        vol.Optional("weeks", default=5): vol.All(int, vol.Range(min=1, max=12)),
        # weekday: JS convention 0=Sun…6=Sat. Omit to use today's weekday.
        vol.Optional("weekday"): vol.All(int, vol.Range(min=0, max=6)),
    }
)
@websocket_api.async_response
async def ws_weekday_average(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return server-computed weekday average cumulative cost.

    Response shape:
        {
          "avg":       [float, ...],   # 24 values — mean cumulative cost by hour
          "std_dev":   [float, ...],   # 24 values — std dev across historical days
          "day_count": int,            # number of matching weekday days found
        }
    """
    weeks: int = msg["weeks"]

    # Resolve weekday: use the client's value if given, otherwise today server-side.
    now = dt_util.now()
    today_midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)

    if "weekday" in msg:
        js_weekday: int = msg["weekday"]
    else:
        # dt_util.now() returns a local datetime; .weekday() is 0=Mon…6=Sun (Python).
        # Convert to JS convention (0=Sun) so _compute_average stays consistent.
        py_wd = today_midnight.weekday()   # 0=Mon … 6=Sun
        js_weekday = (py_wd + 1) % 7      # 0=Sun … 6=Sat

    # ── Read cost stat IDs from the energy manager ─────────────────────────
    # This is the same data source the browser was querying via energy/get_prefs.
    try:
        manager = await async_get_manager(hass)
    except Exception as exc:  # noqa: BLE001
        connection.send_error(msg["id"], websocket_api.ERR_UNKNOWN_ERROR, str(exc))
        return

    statistic_ids = _cost_stat_ids_from_prefs(manager.data)

    if not statistic_ids:
        connection.send_result(msg["id"], {"avg": [], "std_dev": [], "day_count": 0})
        return

    # ── Query the recorder ─────────────────────────────────────────────────
    hist_start = today_midnight - timedelta(weeks=weeks)

    try:
        recorder = get_instance(hass)
        raw: dict[str, list[dict]] = await recorder.async_add_executor_job(
            statistics_during_period,
            hass,
            hist_start,
            today_midnight,   # exclusive of today
            set(statistic_ids),
            "hour",
            None,             # units — None keeps the native unit
            {"change", "sum"},
        )
    except Exception as exc:  # noqa: BLE001
        connection.send_error(msg["id"], websocket_api.ERR_UNKNOWN_ERROR, str(exc))
        return

    result = _compute_average(raw, statistic_ids, js_weekday)
    connection.send_result(msg["id"], result)


def _cost_stat_ids_from_prefs(prefs: Any) -> list[str]:
    """Extract cost statistic IDs from energy manager preferences.

    Works whether prefs is a TypedDict (dict subclass) or a dataclass,
    since both are present across different HA versions.
    """
    if prefs is None:
        return []

    def _get(obj: Any, key: str, default: Any = None) -> Any:
        try:
            return obj[key]
        except (TypeError, KeyError):
            return getattr(obj, key, default)

    ids: list[str] = []
    for source in _get(prefs, "energy_sources", []):
        if _get(source, "type") != "grid":
            continue
        for flow in _get(source, "flow_from", []):
            stat_cost = _get(flow, "stat_cost")
            if stat_cost:
                ids.append(stat_cost)
    return ids


# ---------------------------------------------------------------------------
# Pure computation — no HA I/O, easy to unit-test
# ---------------------------------------------------------------------------

def _compute_average(
    raw: dict[str, list[dict]],
    statistic_ids: list[str],
    js_weekday: int,
) -> dict[str, Any]:
    """Group hourly rows by matching weekday, compute cumulative avg + std dev.

    js_weekday follows JS Date.getDay() convention (0 = Sunday).
    Python datetime.weekday() is 0 = Monday, so we convert.
    """
    # JS → Python weekday: JS 0(Sun)→Py 6, JS 1(Mon)→Py 0, …
    py_weekday = (js_weekday - 1) % 7

    # Aggregate all stat IDs into combined hourly cost keyed by local datetime.
    # We process each stat ID's rows in chronological order so that sum-deltas
    # (fallback when "change" is absent) are always consecutive.
    combined: dict[datetime, float] = {}

    for stat_id in statistic_ids:
        rows = sorted(raw.get(stat_id, []), key=lambda r: _row_start_ts(r))
        prev_sum: float | None = None

        for row in rows:
            local_dt = _row_local_dt(row)
            cost = _row_cost(row, prev_sum)
            prev_sum = row.get("sum", prev_sum)
            combined[local_dt] = combined.get(local_dt, 0.0) + cost

    # Group by date, keep only rows whose weekday matches
    by_date: dict[str, list[float]] = {}
    for local_dt, cost in combined.items():
        if local_dt.weekday() != py_weekday:
            continue
        key = local_dt.strftime("%Y-%m-%d")
        hour = local_dt.hour
        if key not in by_date:
            by_date[key] = [0.0] * 24
        by_date[key][hour] += cost

    if not by_date:
        return {"avg": [], "std_dev": [], "day_count": 0}

    # Build per-day cumulative curves
    per_day_cum: list[list[float]] = []
    for hourly in by_date.values():
        cum: list[float] = []
        total = 0.0
        for h in range(24):
            total += hourly[h]
            cum.append(round(total, 5))
        per_day_cum.append(cum)

    n = len(per_day_cum)
    avg: list[float] = []
    std_dev: list[float] = []

    for h in range(24):
        vals = [d[h] for d in per_day_cum]
        mean = sum(vals) / n
        variance = sum((v - mean) ** 2 for v in vals) / n
        avg.append(round(mean, 4))
        std_dev.append(round(variance ** 0.5, 4))

    return {"avg": avg, "std_dev": std_dev, "day_count": n}


# ---------------------------------------------------------------------------
# Row helpers — insulate against HA recorder API version differences
# ---------------------------------------------------------------------------

def _row_start_ts(row: dict) -> float:
    """Return a sortable float timestamp from a statistics row."""
    start = row.get("start")
    if isinstance(start, datetime):
        return start.timestamp()
    return float(start or 0)


def _row_local_dt(row: dict) -> datetime:
    """Convert the row's start to a timezone-aware local datetime."""
    start = row.get("start")
    if isinstance(start, datetime):
        # Already a datetime; ensure it's timezone-aware
        if start.tzinfo is None:
            start = start.replace(tzinfo=dt_util.UTC)
        return dt_util.as_local(start)
    # Numeric timestamp (seconds)
    return dt_util.utc_from_timestamp(float(start)).astimezone(dt_util.DEFAULT_TIME_ZONE)


def _row_cost(row: dict, prev_sum: float | None) -> float:
    """Extract the cost for this row. Prefers 'change'; falls back to sum delta."""
    change = row.get("change")
    if change is not None:
        return max(0.0, float(change))
    s = row.get("sum")
    if s is not None and prev_sum is not None:
        return max(0.0, float(s) - float(prev_sum))
    return 0.0
