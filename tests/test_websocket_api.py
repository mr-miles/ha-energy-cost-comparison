"""Tests for the pure functions in energy_cost_compare.websocket_api.

conftest.py inserts HA stubs before this module is imported, so no running
Home Assistant instance is needed.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from custom_components.energy_cost_compare.websocket_api import (
    _compute_average,
    _cost_stat_ids_from_prefs,
    _row_cost,
)


# ── helpers ────────────────────────────────────────────────────────────────────

def utc(year: int, month: int, day: int, hour: int = 0) -> datetime:
    return datetime(year, month, day, hour, tzinfo=timezone.utc)


def row(dt_obj: datetime, *, change: float | None = None, sum_val: float | None = None) -> dict:
    r: dict = {"start": dt_obj}
    if change is not None:
        r["change"] = change
    if sum_val is not None:
        r["sum"] = sum_val
    return r


# 2024-01-08 and 2024-01-15 are both Mondays (JS weekday = 1)
MON_1 = utc(2024, 1, 8)
MON_2 = utc(2024, 1, 15)
STAT  = "sensor.cost"


# ── _row_cost ──────────────────────────────────────────────────────────────────

def test_row_cost_prefers_change_over_sum_delta():
    assert _row_cost({"change": 1.5, "sum": 99.0}, prev_sum=0.0) == 1.5


def test_row_cost_falls_back_to_sum_delta():
    assert _row_cost({"sum": 5.0}, prev_sum=3.0) == pytest.approx(2.0)


def test_row_cost_clamps_negative_change():
    assert _row_cost({"change": -0.5}, prev_sum=None) == 0.0


def test_row_cost_clamps_negative_delta():
    assert _row_cost({"sum": 2.0}, prev_sum=3.0) == 0.0


def test_row_cost_no_data_returns_zero():
    assert _row_cost({}, prev_sum=None) == 0.0


# ── _cost_stat_ids_from_prefs ──────────────────────────────────────────────────

def test_stat_ids_from_dict_prefs():
    prefs = {
        "energy_sources": [
            {
                "type": "grid",
                "flow_from": [
                    {"stat_cost": "sensor.cost_a"},
                    {"stat_cost": None},       # None entries must be skipped
                ],
            },
            {
                "type": "solar",               # non-grid must be skipped
                "flow_from": [{"stat_cost": "sensor.solar"}],
            },
        ]
    }
    assert _cost_stat_ids_from_prefs(prefs) == ["sensor.cost_a"]


def test_stat_ids_none_input():
    assert _cost_stat_ids_from_prefs(None) == []


def test_stat_ids_empty_sources():
    assert _cost_stat_ids_from_prefs({"energy_sources": []}) == []


def test_stat_ids_from_dataclass_style_prefs():
    """Some HA versions expose prefs as dataclasses rather than dicts."""
    class Flow:
        def __init__(self, stat_cost):
            self.stat_cost = stat_cost

    class Source:
        type = "grid"
        flow_from = [Flow("sensor.cost_b"), Flow(None)]

    class Prefs:
        energy_sources = [Source()]

    assert _cost_stat_ids_from_prefs(Prefs()) == ["sensor.cost_b"]


# ── _compute_average ───────────────────────────────────────────────────────────

def _two_monday_raw() -> dict:
    """Two Mondays, each with £1 cost at hour 0 and £2 at hour 1."""
    return {
        STAT: [
            row(MON_1.replace(hour=0), change=1.0),
            row(MON_1.replace(hour=1), change=2.0),
            row(MON_2.replace(hour=0), change=1.0),
            row(MON_2.replace(hour=1), change=2.0),
        ]
    }


def test_average_day_count():
    result = _compute_average(_two_monday_raw(), [STAT], js_weekday=1)
    assert result["day_count"] == 2


def test_average_cumulative_values():
    avg = _compute_average(_two_monday_raw(), [STAT], js_weekday=1)["avg"]
    # hour 0: cumulative = £1; hour 1: cumulative = £3; flat thereafter
    assert avg[0]  == pytest.approx(1.0)
    assert avg[1]  == pytest.approx(3.0)
    assert avg[2]  == pytest.approx(3.0)   # no further cost; curve stays flat
    assert avg[23] == pytest.approx(3.0)


def test_average_wrong_weekday_returns_empty():
    result = _compute_average(_two_monday_raw(), [STAT], js_weekday=2)  # Tuesday
    assert result["day_count"] == 0
    assert result["avg"] == []
    assert result["std_dev"] == []


def test_average_std_dev_is_zero_for_identical_days():
    result = _compute_average(_two_monday_raw(), [STAT], js_weekday=1)
    assert all(v == pytest.approx(0.0) for v in result["std_dev"])


def test_average_std_dev_for_differing_days():
    raw = {
        STAT: [
            row(MON_1.replace(hour=0), change=0.0),
            row(MON_2.replace(hour=0), change=2.0),
        ]
    }
    result = _compute_average(raw, [STAT], js_weekday=1)
    # population std dev of [0, 2] = 1.0
    assert result["std_dev"][0] == pytest.approx(1.0)


def test_average_empty_raw():
    result = _compute_average({}, [STAT], js_weekday=1)
    assert result == {"avg": [], "std_dev": [], "day_count": 0}


def test_average_sums_multiple_stat_ids():
    """Two tariffs in the same hour should be summed before averaging."""
    raw = {
        "sensor.cost_a": [row(MON_1.replace(hour=0), change=1.0)],
        "sensor.cost_b": [row(MON_1.replace(hour=0), change=2.0)],
    }
    result = _compute_average(raw, ["sensor.cost_a", "sensor.cost_b"], js_weekday=1)
    assert result["avg"][0] == pytest.approx(3.0)


def test_average_fallback_to_sum_delta():
    """Rows without 'change' should use sum-delta as the cost."""
    raw = {
        STAT: [
            row(MON_1.replace(hour=0), sum_val=1.0),
            row(MON_1.replace(hour=1), sum_val=3.0),   # delta = 2.0
        ]
    }
    result = _compute_average(raw, [STAT], js_weekday=1)
    # The first row has no prev_sum, so its cost is unknowable (0).
    # Only the second row produces a delta: 3.0 - 1.0 = 2.0.
    assert result["avg"][0]  == pytest.approx(0.0)
    assert result["avg"][1]  == pytest.approx(2.0)   # cumulative 0 + 2
    assert result["avg"][23] == pytest.approx(2.0)
