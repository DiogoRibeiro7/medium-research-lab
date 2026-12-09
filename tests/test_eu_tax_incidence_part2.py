"""Offline tests for the Part 2 VAT pass-through analysis of the eu-tax-incidence study."""

import importlib.util
import json
import math
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
PART = ROOT / "studies" / "economics" / "eu-tax-incidence" / "parts" / "vat-pass-through"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("vat_pass_through", PART / "analysis.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


analysis = _load()
MONTHS = 60
EVENT = 30


def _panel(
    pass_through: float, shock: float, countries: int = 8, seasonal: float = 0.0
) -> tuple[dict[tuple[str, str], list[float | None]], dict[tuple[str, str], list[float | None]]]:
    """Synthetic log prices and constant-tax log prices for one class in several countries.

    Every country has the same trend and its own seasonal amplitude; country A has a tax
    change of `shock` at month EVENT, of which `pass_through` reaches its price.
    """
    price: dict[tuple[str, str], list[float | None]] = {}
    constant: dict[tuple[str, str], list[float | None]] = {}
    for index in range(countries):
        geo = chr(ord("A") + index)
        amplitude = seasonal * (index + 1)
        series = [
            0.002 * t + amplitude * math.sin(2 * math.pi * (t % 12) / 12) for t in range(MONTHS)
        ]
        if geo == "A":
            series = [
                v + (pass_through * shock if t >= EVENT else 0.0) for t, v in enumerate(series)
            ]
            tax = [shock if t >= EVENT else 0.0 for t in range(MONTHS)]
        else:
            tax = [0.0] * MONTHS
        price[(geo, "CP0111")] = list(series)
        constant[(geo, "CP0111")] = [v - x for v, x in zip(series, tax, strict=True)]
    return price, constant


Panel = dict[tuple[str, str], list[float | None]]


def _events(price: Panel, constant: Panel, **kwargs: Any) -> tuple[list[Any], Panel]:
    shock = analysis.shocks(price, constant)
    settings: dict[str, Any] = {
        "threshold": 0.01,
        "other": 0.0025,
        "window": 12,
        "pre": 6,
        "post": 12,
        "minimum_controls": 5,
    } | kwargs
    events = analysis.find_events(price, shock, {"CP0111"}, **settings)
    return events, shock


def test_month_range() -> None:
    assert analysis.month_range("2020-11", "2021-02") == [
        "2020-11",
        "2020-12",
        "2021-01",
        "2021-02",
    ]


def test_shock_is_the_mechanical_tax_change() -> None:
    price, constant = _panel(pass_through=0.4, shock=0.03)
    shock = analysis.shocks(price, constant)
    assert shock[("A", "CP0111")][EVENT] == pytest.approx(0.03)
    assert shock[("B", "CP0111")][EVENT] == pytest.approx(0.0)


@pytest.mark.parametrize("share", [1.0, 0.5, 0.0])
def test_recovers_known_pass_through(share: float) -> None:
    price, constant = _panel(pass_through=share, shock=0.03)
    events, _ = _events(price, constant)
    assert len(events) == 1
    rho = analysis.pass_through(events, 19)
    assert rho[6 + 6] == pytest.approx(share, abs=1e-9)
    assert rho[0] == pytest.approx(0.0, abs=1e-9)


def test_seasonal_difference_removes_country_specific_seasonality() -> None:
    price, constant = _panel(pass_through=0.7, shock=0.03, seasonal=0.01)
    plain, _ = _events(price, constant)
    seasonal, _ = _events(price, constant, seasonal=True, post=11)
    assert abs(analysis.pass_through(plain, 19)[6 + 6] - 0.7) > 0.05
    assert analysis.pass_through(seasonal, 18)[6 + 6] == pytest.approx(0.7, abs=1e-9)


def test_clean_window_rejects_nearby_tax_changes() -> None:
    price, constant = _panel(pass_through=1.0, shock=0.03)
    value = constant[("A", "CP0111")][EVENT + 5]
    assert value is not None
    constant[("A", "CP0111")][EVENT + 5] = value - 0.01
    events, _ = _events(price, constant)
    assert events == []


def test_bootstrap_is_deterministic_for_a_seed() -> None:
    price, constant = _panel(pass_through=0.6, shock=0.03)
    events, _ = _events(price, constant)
    first = analysis.bootstrap(events, 19, 50, 7, [0.05, 0.95])
    second = analysis.bootstrap(events, 19, 50, 7, [0.05, 0.95])
    assert first == second


def test_reads_curated_rows_like_jsonstat(tmp_path: Path) -> None:
    arrow = pytest.importorskip("pyarrow")
    parquet = pytest.importorskip("pyarrow.parquet")
    table = arrow.table(
        {
            "coicop": ["CP0111", "CP0111", "CP0112"],
            "geo": ["DE", "DE", "PL"],
            "time": ["2020-06", "2020-07", "2020-07"],
            "value": [101.5, None, 98.0],
            "status": [None, "c", "p"],
        }
    )
    path = tmp_path / "fixture.parquet"
    parquet.write_table(table, path)
    rows = analysis.read_parquet_rows(path, ["coicop", "geo", "time", "value", "status"])
    assert rows == [
        {"coicop": "CP0111", "geo": "DE", "time": "2020-06", "value": 101.5},
        {"coicop": "CP0112", "geo": "PL", "time": "2020-07", "value": 98.0},
    ]
    logs = analysis.logs_from_rows([rows], ["2020-06", "2020-07"])
    assert logs[("DE", "CP0111")][0] == pytest.approx(math.log(101.5))
    assert logs[("DE", "CP0111")][1] is None


def test_input_source_must_be_unique(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="exactly one"):
        analysis.input_rows({}, tmp_path, tmp_path / "inputs.json")
    report = tmp_path / "inputs.json"
    report.write_text(json.dumps({"datasets": {"prices": {}}}), encoding="utf-8")
    with pytest.raises(ValueError, match="Expected platform inputs"):
        analysis.input_rows({}, None, report)
