"""Offline checks for the European Paradox comparative panel and accounting."""

import importlib.util
import json
import math
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
PART = ROOT / "studies/economics/european-paradox/parts/comparative-performance"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("european_paradox", PART / "analysis.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


analysis = _load()


def test_fixed_membership_and_population_weights() -> None:
    cell = analysis.Cell
    series = {("A", 2000): cell(10.0), ("B", 2000): cell(30.0)}
    weights = {("A", 2000): cell(3.0), ("B", 2000): cell(1.0)}
    assert len(analysis.EU) == 27 and len(set(analysis.EU)) == 27
    assert len(analysis.EU_SENSITIVITY) == 25
    assert analysis.weighted_mean(series, weights, ("A", "B"), 2000).value == 15
    assert analysis.sum_complete(series, ("A", "B"), 2000).value == 40
    assert analysis.sum_complete(series, ("A", "B", "C"), 2000).value is None
    assert analysis.weighted_mean(series, weights, ("A", "B", "C"), 2000).value is None


def test_eurostat_codes_are_not_positionally_misaligned() -> None:
    assert analysis.EUROSTAT_CODES["EL"] == "GRC"
    assert analysis.EUROSTAT_CODES["PT"] == "PRT"
    assert analysis.EUROSTAT_CODES["EU27_2020"] == "EU27"
    assert analysis.EUROSTAT_CODES["DE"] == "DEU"
    assert analysis.EUROSTAT_CODES["HR"] == "HRV"


def test_invalid_and_missing_observations() -> None:
    assert analysis.number(None) is None
    assert analysis.number(0) == 0
    for invalid in (True, "4", math.inf, math.nan, -1):
        with pytest.raises(ValueError):
            analysis.number(invalid)
    with pytest.raises(ValueError):
        analysis.number(101, upper=100)
    assert analysis.ratio(analysis.Cell(1.0), analysis.Cell(0.0)).value is None


def test_duplicate_is_refused() -> None:
    series = {("USA", 2000): analysis.Cell(1.0)}
    with pytest.raises(ValueError, match="Duplicate"):
        analysis.put(series, ("USA", 2000), analysis.Cell(1.0))


def test_accounting_reconciles_independent_productivity() -> None:
    cell = analysis.Cell
    panel: dict[str, dict[tuple[str, int], object]] = {
        metric: {} for metric in analysis.UNITS
    }
    for period, gdp, workers in ((2000, 100.0, 20.0), (2019, 200.0, 25.0)):
        key = ("PRT", period)
        panel["population"][key] = cell(50.0)
        panel["real_gdp_ppp"][key] = cell(gdp)
        panel["employment_15plus_pct"][key] = cell(workers / 40.0 * 100)
        panel["under15_pct"][key] = cell(20.0)
        # The independent productivity measure deliberately differs from the implied one.
        panel["reported_productivity"][key] = cell(5.0 if period == 2000 else 7.0)
    analysis.derive(panel, (2000, 2019))
    assert analysis.value(panel, "employment_share", "PRT", 2019) == pytest.approx(0.5)
    assert analysis.value(panel, "implied_productivity", "PRT", 2019) == pytest.approx(8.0)
    result = analysis.accounting(panel, "PRT", 2000, 2019)
    assert result["output_log_change"] == pytest.approx(math.log(2))
    assert result["residual_log_change"] == pytest.approx(math.log(8 / 7))
    assert result["level_residual_end"] - result["level_residual_start"] == pytest.approx(
        result["residual_log_change"]
    )
    assert analysis.value(panel, "real_gdp_pc", "EU27", 2019) is None


def test_common_year_and_growth_do_not_mix_endpoints() -> None:
    cell = analysis.Cell
    panel = {"real_gdp_pc": {
        ("USA", 2000): cell(20.0), ("USA", 2024): cell(40.0), ("USA", 2025): cell(41.0),
        ("PRT", 2000): cell(10.0), ("PRT", 2024): cell(18.0), ("PRT", 2025): cell(None),
    }}
    assert analysis.common_year(panel, ("real_gdp_pc",), ("USA", "PRT"), (2024, 2025)) == 2024
    result = analysis.growth_record(panel, "real_gdp_pc", "PRT", 2000, 2024)
    assert result["change_pct"] == pytest.approx(80)
    assert result["relative_to_us_end"] == pytest.approx(0.45)
    assert result["relative_change_log_points"] < 0


def test_wdi_units_and_eurostat_dimension_selection() -> None:
    tables: dict[str, list[dict[str, object]]] = {alias: [] for alias in analysis.ALIASES}
    tables["comparative_wdi"] = [{
        "indicator_id": "NY.GDP.MKTP.PP.KD", "countryiso3code": "PRT",
        "date": 2024, "value": 500.0, "unit": "", "obs_status": "e",
    }]
    tables["ppp"] = [
        {"freq": "A", "geo": "PT", "time": 2024, "na_item": "VI_PPS_EU27_2020_HAB",
         "ppp_cat": "A01", "value": 91.0, "status": "p"},
        {"freq": "A", "geo": "PT", "time": 2024, "na_item": "PLI_EU27_2020",
         "ppp_cat": "A01", "value": 75.0, "status": ""},
    ]
    panel = analysis.load_panel(tables, 1995, 2025)
    assert panel["eurostat_aic_volume"][("PRT", 2024)] == analysis.Cell(91.0, "p")
    assert panel["real_gdp_ppp"][("PRT", 2024)] == analysis.Cell(500.0, "e")
    tables["comparative_wdi"][0]["unit"] = "current USD"
    with pytest.raises(ValueError, match="Unexpected WDI unit"):
        analysis.load_panel(tables, 1995, 2025)


def test_declared_outputs_match_figure_names() -> None:
    spec = json.loads((PART / "run.json").read_text())
    assert spec["data_mode"] == "platform"
    assert set(spec["outputs"]) == {
        "results/panel.csv", "results/coverage.csv", "results/summary.json",
        *(f"figures/{figure}/{asset}" for figure in analysis.FIGURES
          for asset in ("figure.json", "medium.png", "print.pdf")),
    }


def test_figures_and_tables_are_deterministic(tmp_path: Path) -> None:
    pytest.importorskip("matplotlib")
    cell = analysis.Cell
    panel: dict[str, dict[tuple[str, int], object]] = {
        metric: {} for metric in analysis.UNITS
    }
    years = (2000, 2019)
    for period in years:
        for geo in analysis.COUNTRIES:
            for metric, v in (("population", 100.0), ("real_gdp_ppp", 1000.0),
                              ("real_consumption_ppp", 600.0), ("employment_15plus_pct", 60.0),
                              ("under15_pct", 20.0), ("reported_productivity", 20.0),
                              ("maddison_population", 100.0), ("maddison_gdp_pc", 11.0)):
                panel[metric][(geo, period)] = cell(v)
    for metric in analysis.EUROSTAT_METRICS:
        panel[metric][("EU27", 2019)] = cell(8.0)
        panel[metric][("PRT", 2019)] = cell(7.0)
    analysis.derive(panel, years)
    left, right = tmp_path / "left", tmp_path / "right"
    for directory in (left, right):
        directory.mkdir()
        analysis.write_tables(panel, years, directory)
        analysis.render(panel, years, (2000,), directory)
    files = sorted(p.relative_to(left) for p in left.rglob("*") if p.is_file())
    assert len(files) == 20
    assert all((left / path).read_bytes() == (right / path).read_bytes() for path in files)
