"""Test the price, volume and unit-value accounting of the productivity part with synthetic rows."""

import math
import runpy
from pathlib import Path
from typing import Any

import pytest

STUDY = (
    Path(__file__).resolve().parents[1]
    / "studies/economics/balanced-economy-portugal/parts/productivity-prices/analysis.py"
)


def module() -> dict[str, Any]:
    return runpy.run_path(str(STUDY))


def va(unit: str, nace: str, geo: str, year: int, value: float | None) -> dict[str, Any]:
    return {
        "unit": unit,
        "nace_r2": nace,
        "na_item": "B1G",
        "geo": geo,
        "time": year,
        "value": value,
    }


def hours(nace: str, geo: str, year: int, value: float) -> dict[str, Any]:
    return {
        "unit": "THS_HW",
        "nace_r2": nace,
        "na_item": "EMP_DC",
        "geo": geo,
        "time": year,
        "value": value,
    }


def trade(reporter: str, indicator: str, year: int, value: float) -> dict[str, Any]:
    return {
        "reporter": reporter,
        "partner": "WORLD",
        "product": "220421",
        "flow": "2",
        "indicators": indicator,
        "time": year,
        "value": value,
    }


def tables() -> dict[str, list[dict[str, Any]]]:
    """Value added doubles in euro while volume rises by 25 per cent and hours stay fixed."""
    value_added = [
        va("CP_MEUR", "TOTAL", "PT", 2000, 100.0),
        va("CP_MEUR", "TOTAL", "PT", 2024, 200.0),
        va("CLV20_MEUR", "TOTAL", "PT", 2000, 160.0),
        va("CLV20_MEUR", "TOTAL", "PT", 2024, 200.0),
        va("CP_MEUR", "A", "PT", 2024, 20.0),
        va("CP_MEUR", "C", "PT", 2024, 180.0),
        va("CP_MEUR", "TOTAL", "EU", 2024, 4000.0),
        va("CP_MEUR", "A", "EU", 2024, 400.0),
        va("CP_MEUR", "C", "EU", 2024, 3600.0),
    ]
    hour_rows = [
        hours("TOTAL", "PT", 2000, 10.0),
        hours("TOTAL", "PT", 2024, 10.0),
        hours("A", "PT", 2024, 5.0),
        hours("C", "PT", 2024, 5.0),
        hours("TOTAL", "EU", 2024, 100.0),
        hours("A", "EU", 2024, 20.0),
        hours("C", "EU", 2024, 80.0),
    ]
    ppp = [
        {"indic_ppp": "PPP_EU27_2020", "ppp_cat18": "GDP", "geo": "PT", "time": 2024, "value": 0.8},
        {"indic_ppp": "PPP_EU27_2020", "ppp_cat18": "GDP", "geo": "EU", "time": 2024, "value": 1.0},
    ]
    exports = [
        trade("PT", "VALUE_IN_EUROS", 2024, 300.0),
        trade("PT", "QUANTITY_IN_100KG", 2024, 1.0),
    ]
    return {"value_added": value_added, "hours": hour_rows, "ppp": ppp, "exports": exports}


def test_price_and_volume_multiply_to_nominal_growth() -> None:
    m = module()
    result = m["split"](m["load_data"](tables()), "TOTAL", "PT", 2000, 2024)
    assert result["nominal_growth_pct"] == pytest.approx(100.0)
    assert result["volume_growth_pct"] == pytest.approx(25.0)
    assert result["price_growth_pct"] == pytest.approx(60.0)
    assert result["price_share_of_log_growth"] == pytest.approx(math.log(1.6) / math.log(2.0))


def test_missing_input_gives_no_split() -> None:
    m = module()
    data = m["load_data"](tables())
    assert m["split"](data, "J", "PT", 2000, 2024) is None


def test_gap_at_the_aggregate_mix_and_in_pps() -> None:
    """PT: 4 euro/h in A and 36 in C, 20 overall. EU: 20 in A, 45 in C, 40 overall."""
    m = module()
    out = m["gap"](m["load_data"](tables()), "PT", "EU", 2024, ["A", "C"])
    assert out["ratio_pct"] == pytest.approx(50.0)
    # At the EU mix (20 % A, 80 % C): 0.2 * 4 + 0.8 * 36 = 29.6 euro per hour.
    assert out["ratio_at_eu_industry_mix_pct"] == pytest.approx(74.0)
    assert out["ratio_in_pps_pct"] == pytest.approx(62.5)


def test_gap_refuses_incomplete_industry_coverage() -> None:
    m = module()
    with pytest.raises(ValueError, match="cover"):
        m["gap"](m["load_data"](tables()), "PT", "EU", 2024, ["A"])


def test_unit_value_is_euro_per_kg_and_skips_zero_mass() -> None:
    m = module()
    rows = tables()
    data = m["load_data"](rows)
    assert m["unit_value"](data, "PT", "WORLD", "220421", 2024) == pytest.approx(3.0)
    rows["exports"][1]["value"] = 0.0
    assert m["unit_value"](m["load_data"](rows), "PT", "WORLD", "220421", 2024) is None
