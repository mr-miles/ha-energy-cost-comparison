"""Tests for the pure functions in energy_cost_compare.websocket_api.

conftest.py inserts HA stubs before this module is imported, so no running
Home Assistant instance is needed.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from custom_components.energy_cost_compare.websocket_api import (
    _compute_average,
    _cost_sources_from_prefs,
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


def price_row(dt_obj: datetime, mean: float) -> dict:
    return {"start": dt_obj, "mean": mean}


# 2024-01-08 and 2024-01-15 are both Mondays (JS weekday = 1)
MON_1 = utc(2024, 1, 8)
MON_2 = utc(2024, 1, 15)
STAT  = "sensor.cost"
ENERGY = "sensor.energy"
PRICE  = "sensor.rate"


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


# ── _cost_sources_from_prefs ───────────────────────────────────────────────────

def test_sources_stat_mode():
    prefs = {
        "energy_sources": [
            {
                "type": "grid",
                "flow_from": [
                    {"stat_cost": "sensor.cost_a", "stat_energy_from": None, "number_energy_price": None, "entity_energy_price": None},
                    {"stat_cost": None,             "stat_energy_from": None, "number_energy_price": None, "entity_energy_price": None},
                ],
            },
            {
                "type": "solar",   # non-grid must be skipped
                "flow_from": [{"stat_cost": "sensor.solar", "stat_energy_from": None, "number_energy_price": None, "entity_energy_price": None}],
            },
        ]
    }
    sources = _cost_sources_from_prefs(prefs)
    assert sources == [{"mode": "stat", "stat_id": "sensor.cost_a"}]


def test_sources_fixed_price_mode():
    prefs = {
        "energy_sources": [{
            "type": "grid",
            "flow_from": [{"stat_cost": None, "stat_energy_from": ENERGY, "number_energy_price": 0.28, "entity_energy_price": None}],
        }]
    }
    sources = _cost_sources_from_prefs(prefs)
    assert sources == [{"mode": "fixed", "energy_id": ENERGY, "price": 0.28}]


def test_sources_dynamic_price_mode():
    prefs = {
        "energy_sources": [{
            "type": "grid",
            "flow_from": [{"stat_cost": None, "stat_energy_from": ENERGY, "number_energy_price": None, "entity_energy_price": PRICE}],
        }]
    }
    sources = _cost_sources_from_prefs(prefs)
    assert sources == [{"mode": "dynamic", "energy_id": ENERGY, "price_id": PRICE}]


def test_sources_none_input():
    assert _cost_sources_from_prefs(None) == []


def test_sources_empty():
    assert _cost_sources_from_prefs({"energy_sources": []}) == []


def test_sources_from_dataclass_style_prefs():
    """Some HA versions expose prefs as dataclasses rather than dicts."""
    class Flow:
        stat_cost           = "sensor.cost_b"
        stat_energy_from    = None
        number_energy_price = None
        entity_energy_price = None

    class Source:
        type      = "grid"
        flow_from = [Flow()]

    class Prefs:
        energy_sources = [Source()]

    sources = _cost_sources_from_prefs(Prefs())
    assert sources == [{"mode": "stat", "stat_id": "sensor.cost_b"}]


# ── _compute_average ───────────────────────────────────────────────────────────
# Helper: wrap a raw_cost dict into the new calling convention for stat-mode tests.

def avg(raw_cost, sources_or_ids, js_weekday):
    """Convenience wrapper — accepts either a list of source dicts or stat ID strings."""
    if sources_or_ids and isinstance(sources_or_ids[0], str):
        sources = [{"mode": "stat", "stat_id": sid} for sid in sources_or_ids]
    else:
        sources = sources_or_ids
    return _compute_average(raw_cost, {}, {}, sources, js_weekday)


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
    assert avg(_two_monday_raw(), [STAT], js_weekday=1)["day_count"] == 2


def test_average_cumulative_values():
    result = avg(_two_monday_raw(), [STAT], js_weekday=1)["avg"]
    assert result[0]  == pytest.approx(1.0)
    assert result[1]  == pytest.approx(3.0)
    assert result[2]  == pytest.approx(3.0)   # no further cost; curve stays flat
    assert result[23] == pytest.approx(3.0)


def test_average_wrong_weekday_returns_empty():
    result = avg(_two_monday_raw(), [STAT], js_weekday=2)
    assert result["day_count"] == 0
    assert result["avg"] == []


def test_average_std_dev_is_zero_for_identical_days():
    result = avg(_two_monday_raw(), [STAT], js_weekday=1)
    assert all(v == pytest.approx(0.0) for v in result["std_dev"])


def test_average_std_dev_for_differing_days():
    raw = {STAT: [row(MON_1.replace(hour=0), change=0.0), row(MON_2.replace(hour=0), change=2.0)]}
    assert avg(raw, [STAT], js_weekday=1)["std_dev"][0] == pytest.approx(1.0)


def test_average_empty_raw():
    assert avg({}, [STAT], js_weekday=1) == {"avg": [], "std_dev": [], "day_count": 0}


def test_average_sums_multiple_stat_ids():
    raw = {
        "sensor.cost_a": [row(MON_1.replace(hour=0), change=1.0)],
        "sensor.cost_b": [row(MON_1.replace(hour=0), change=2.0)],
    }
    assert avg(raw, ["sensor.cost_a", "sensor.cost_b"], js_weekday=1)["avg"][0] == pytest.approx(3.0)


def test_average_fallback_to_sum_delta():
    raw = {STAT: [row(MON_1.replace(hour=0), sum_val=1.0), row(MON_1.replace(hour=1), sum_val=3.0)]}
    result = avg(raw, [STAT], js_weekday=1)
    assert result["avg"][0]  == pytest.approx(0.0)
    assert result["avg"][1]  == pytest.approx(2.0)
    assert result["avg"][23] == pytest.approx(2.0)


# ── fixed-price mode ──────────────────────────────────────────────────────────

def test_average_fixed_price():
    """cost = energy_kWh × fixed rate"""
    raw_energy = {ENERGY: [row(MON_1.replace(hour=0), change=2.0)]}   # 2 kWh
    sources    = [{"mode": "fixed", "energy_id": ENERGY, "price": 0.30}]
    result     = _compute_average({}, raw_energy, {}, sources, js_weekday=1)
    assert result["avg"][0] == pytest.approx(0.60)   # 2 kWh × £0.30


# ── dynamic-price mode ────────────────────────────────────────────────────────

def test_average_dynamic_price():
    """cost = energy_kWh × mean rate per period"""
    raw_energy = {ENERGY: [row(MON_1.replace(hour=0), change=4.0)]}   # 4 kWh
    raw_price  = {PRICE:  [price_row(MON_1.replace(hour=0), mean=0.25)]}
    sources    = [{"mode": "dynamic", "energy_id": ENERGY, "price_id": PRICE}]
    result     = _compute_average({}, raw_energy, raw_price, sources, js_weekday=1)
    assert result["avg"][0] == pytest.approx(1.0)    # 4 kWh × £0.25


def test_average_dynamic_price_missing_rate_gives_zero():
    """Hours with no rate data should contribute £0."""
    raw_energy = {ENERGY: [row(MON_1.replace(hour=0), change=4.0)]}
    sources    = [{"mode": "dynamic", "energy_id": ENERGY, "price_id": PRICE}]
    result     = _compute_average({}, raw_energy, {}, sources, js_weekday=1)
    assert result["avg"][0] == pytest.approx(0.0)
