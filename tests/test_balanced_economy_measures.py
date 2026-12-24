"""Test the accounting of the balanced-economy measures with synthetic rows, never provider data."""

import runpy
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest

STUDY = (
    Path(__file__).resolve().parents[1]
    / "studies/economics/balanced-economy-portugal/parts/production-income-consumption/analysis.py"
)


def module() -> dict[str, Any]:
    return runpy.run_path(str(STUDY))


def synthetic_tables(year: str = "2025") -> dict[str, list[dict[str, Any]]]:
    """Two countries and an aggregate whose answers can be computed by hand."""
    gdp = [
        {"unit": "CP_MEUR", "na_item": "B1GQ", "geo": "PT", "time": year, "value": 200.0},
        {"unit": "CP_MEUR", "na_item": "P41", "geo": "PT", "time": year, "value": 150.0},
        {"unit": "CP_MEUR", "na_item": "B1GQ", "geo": "EU27_2020", "time": year, "value": 1000.0},
        {"unit": "CP_MEUR", "na_item": "P41", "geo": "EU27_2020", "time": year, "value": 600.0},
        {"unit": "CLV10_MEUR", "na_item": "B1GQ", "geo": "PT", "time": year, "value": 9.0},
    ]
    population = [
        {"unit": "THS_PER", "na_item": "POP_NC", "geo": "PT", "time": year, "value": 10.0},
        {"unit": "THS_PER", "na_item": "POP_NC", "geo": "EU27_2020", "time": year, "value": 40.0},
    ]
    ppp = [
        {"indic_ppp": "PPP_EU27_2020", "ppp_cat18": "GDP", "geo": "PT", "time": year, "value": 0.8},
        {
            "indic_ppp": "PPP_EU27_2020",
            "ppp_cat18": "A01",
            "geo": "PT",
            "time": year,
            "value": 0.75,
        },
    ]
    sectors = [
        {
            "unit": "CP_MEUR",
            "direct": "RECV",
            "na_item": "D4",
            "sector": "S1",
            "geo": "PT",
            "time": year,
            "value": 30.0,
        },
        {
            "unit": "CP_MEUR",
            "direct": "PAID",
            "na_item": "D4",
            "sector": "S1",
            "geo": "PT",
            "time": year,
            "value": 38.0,
        },
        {
            "unit": "CP_MEUR",
            "direct": "RECV",
            "na_item": "B5G",
            "sector": "S1",
            "geo": "PT",
            "time": year,
            "value": 197.0,
        },
        {
            "unit": "CP_MEUR",
            "direct": "PAID",
            "na_item": "B5G",
            "sector": "S1",
            "geo": "PT",
            "time": year,
            "value": 197.0,
        },
    ]
    silc = [
        {
            "age": "TOTAL",
            "sex": "T",
            "statinfo": "MED_EI",
            "unit": "PPS",
            "geo": "PT",
            "time": year,
            "value": 15000.0,
        },
        {
            "age": "Y_LT18",
            "sex": "T",
            "statinfo": "MED_EI",
            "unit": "PPS",
            "geo": "PT",
            "time": year,
            "value": 1.0,
        },
    ]
    return {"gdp": gdp, "population": population, "ppp": ppp, "sectors": sectors, "silc": silc}


def test_index_per_head_in_pps() -> None:
    """GDP per head of 20 000 euro at a parity of 0.8 is 25 000 PPS against 25 000 in the EU."""
    m = module()
    data = m["load_data"](synthetic_tables())
    per_head = cast(Callable[..., float], m["per_head_index"])
    assert per_head(data, "PT", "EU27_2020", 2025, "B1GQ", "GDP") == pytest.approx(100.0)
    # Consumption: 15 000 euro / 0.75 = 20 000 PPS against 15 000 in the EU.
    assert per_head(data, "PT", "EU27_2020", 2025, "P41", "A01") == pytest.approx(400.0 / 3.0)


def test_revised_population_scales_every_measure_per_head() -> None:
    """A population 25 per cent larger divides the index by 1.25, the aggregates held fixed."""
    m = module()
    data = m["load_data"](synthetic_tables())
    per_head = cast(Callable[..., float], m["per_head_index"])
    official = per_head(data, "PT", "EU27_2020", 2025, "B1GQ", "GDP")
    revised = per_head(data, "PT", "EU27_2020", 2025, "B1GQ", "GDP", 12500.0)
    assert revised == pytest.approx(official / 1.25)


def test_units_and_categories_are_selected() -> None:
    """Chain-linked volumes and other age groups never enter the selected panels."""
    m = module()
    data = m["load_data"](synthetic_tables())
    assert ("B1GQ", "PT", "2025") in data.gdp and data.gdp[("B1GQ", "PT", "2025")] == 200.0
    assert data.population[("PT", "2025")] == 10000.0
    assert data.silc == {("MED_EI", "PPS", "PT", "2025"): 15000.0}


def test_net_flows_and_balancing_items() -> None:
    """Net property income is received minus paid; a balancing item must agree on both sides."""
    m = module()
    tables = synthetic_tables()
    data = m["load_data"](tables)
    assert m["net"](data, "D4", "PT", 2025) == pytest.approx(-8.0)
    assert m["balance"](data, "B5G", "PT", 2025) == pytest.approx(197.0)
    tables["sectors"][3]["value"] = 196.0
    with pytest.raises(ValueError, match="differ"):
        m["balance"](m["load_data"](tables), "B5G", "PT", 2025)


def test_duplicate_observations_are_refused() -> None:
    m = module()
    tables = synthetic_tables()
    tables["population"].append(dict(tables["population"][0]))
    with pytest.raises(ValueError, match="duplicate"):
        m["load_data"](tables)


def test_missing_values_are_skipped_not_imputed() -> None:
    m = module()
    tables = synthetic_tables()
    tables["ppp"][1]["value"] = None
    data = m["load_data"](tables)
    assert ("PPP_EU27_2020", "A01", "PT", "2025") not in data.ppp
