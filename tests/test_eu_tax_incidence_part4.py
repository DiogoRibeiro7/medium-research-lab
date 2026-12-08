"""Offline tests for the Part 4 soft-drink tax analysis of the eu-tax-incidence study."""

import importlib.util
import math
import sys
from pathlib import Path
from random import Random
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
PART = ROOT / "studies" / "economics" / "eu-tax-incidence" / "parts" / "soft-drink-taxes"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("soft_drink_taxes", PART / "analysis.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


analysis = _load()
MONTHS = [f"{y}-{m:02d}" for y in range(2015, 2023) for m in range(1, 13)]
CONFIG: dict[str, Any] = {
    "outcome_class": "CP0122",
    "pre_period": ["2018-01", "2020-12"],
    "post_period": ["2021-01", "2021-12"],
    "second_half": ["2021-07", "2021-12"],
    "donor_screen": 0.0025,
    "minimum_donors": 5,
    "food_classes": ["CP0111", "CP0112"],
}


def _panel(
    pass_through: float, *, shock_size: float = 0.1, seed: int = 3, taxed_donor: bool = False
) -> tuple[dict[tuple[str, str], list[float | None]], dict[tuple[str, str], list[float | None]]]:
    """Log prices and tax shocks: country A taxes CP0122 in January 2021."""
    rng = Random(seed)
    event = MONTHS.index("2021-01")
    price: dict[tuple[str, str], list[float | None]] = {}
    shock: dict[tuple[str, str], list[float | None]] = {}
    geos = ["A"] + [f"D{j}" for j in range(9)]
    trend = [0.002 * t + 0.01 * math.sin(t / 7.0) for t in range(len(MONTHS))]
    for k, geo in enumerate(geos):
        loading = 0.7 + 0.06 * k
        season = 0.01 * (k % 3)
        for cls in ("CP0122", "CP0111", "CP0112"):
            values: list[float | None] = []
            shocks: list[float | None] = []
            for t in range(len(MONTHS)):
                x = 4.6 + loading * trend[t] + season * math.cos(2 * math.pi * t / 12)
                x += rng.gauss(0, 0.0005)
                s = 0.0
                if geo == "A" and cls == "CP0122" and t >= event:
                    x += pass_through * shock_size
                if geo == "A" and cls == "CP0122" and t == event:
                    s = shock_size
                if taxed_donor and geo == "D0" and cls == "CP0122" and t == event:
                    s = 0.05
                values.append(x)
                shocks.append(s)
            price[(geo, cls)] = values
            shock[(geo, cls)] = shocks
    return price, shock


def _outcome(price: dict[tuple[str, str], list[float | None]]) -> dict[Any, Any]:
    pre = list(range(MONTHS.index("2018-01"), MONTHS.index("2020-12") + 1))
    return {key: analysis.seasonal_outcome(series, MONTHS, pre) for key, series in price.items()}


@pytest.mark.parametrize("truth", [1.0, 0.6, 0.0])
def test_recovers_pass_through(truth: float) -> None:
    price, shock = _panel(truth)
    case = {"geo": "A", "label": "A", "instrument": "fee"}
    record = analysis.run_case(case, price, _outcome(price), shock, MONTHS, CONFIG, {"A"})
    assert record["status"] == "estimated"
    assert record["benchmark"] == pytest.approx(0.1)
    assert record["theta"] == pytest.approx(truth, abs=0.05)
    assert record["sdid_theta"] == pytest.approx(truth, abs=0.05)
    assert record["within_country"]["theta"] == pytest.approx(truth, abs=0.05)
    assert len(record["path"]) == 48


def test_donor_screen_excludes_taxed_units() -> None:
    price, shock = _panel(1.0, taxed_donor=True)
    case = {"geo": "A", "label": "A", "instrument": "fee"}
    record = analysis.run_case(case, price, _outcome(price), shock, MONTHS, CONFIG, {"A"})
    assert record["excluded"]["D0"] == "tax shock in window"
    assert "D0" not in record["donors"]


def test_too_few_donors() -> None:
    price, shock = _panel(1.0)
    case = {"geo": "A", "label": "A", "instrument": "fee"}
    config = CONFIG | {"minimum_donors": 20}
    record = analysis.run_case(case, price, _outcome(price), shock, MONTHS, config, {"A"})
    assert record["status"] == "too few donors"


def test_seasonal_outcome_removes_calendar_means() -> None:
    months = ["2020-01", "2020-02", "2021-01", "2021-02", "2022-01"]
    logs: list[float | None] = [1.0, 2.0, 3.0, 4.0, 5.0]
    result = analysis.seasonal_outcome(logs, months, [0, 1, 2, 3])
    assert result == [-1.0, -1.0, 1.0, 1.0, 3.0]
    with pytest.raises(ValueError):
        analysis.seasonal_outcome([None, 1.0], ["2020-01", "2021-01"], [0, 1])


def test_cumulative_shock() -> None:
    assert analysis.cumulative_shock([0.0, 0.1, None, 0.02], [1, 2, 3]) == pytest.approx(
        [0.1, 0.1, 0.12]
    )


def test_eu_panel_groups_events() -> None:
    price, shock = _panel(1.0)
    for cls in ("CP0111", "CP0112"):
        shock[("A", cls)][MONTHS.index("2021-01")] = 0.02
    shared = analysis.part2()
    config = {
        "outcome_class": "CP0122",
        "panel": {
            "threshold": 0.01,
            "other": 0.0025,
            "window": 12,
            "pre": 6,
            "post": 12,
            "minimum_controls": 5,
            "specific_max_other_classes": 2,
            "bootstrap_replications": 9,
            "bootstrap_interval": [0.05, 0.95],
        },
    }
    panel = analysis.eu_panel(shared, price, shock, MONTHS, config, 1)
    (event,) = panel["events"]
    assert event["geo"] == "A"
    assert event["other_classes_shocked"] == 2
    assert event["group"] == "general"
    assert event["rho12"] == pytest.approx(1.0, abs=0.15)
