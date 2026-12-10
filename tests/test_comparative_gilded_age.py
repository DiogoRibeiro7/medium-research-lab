"""Synthetic tests of the common-window analysis; no provider data or credentials."""

from __future__ import annotations

import csv
import json
import runpy
from pathlib import Path

import pytest

PART = (
    Path(__file__).resolve().parents[1]
    / "studies/economics/comparative-gilded-age/parts/growth-and-wealth"
)
ANALYSIS = runpy.run_path(str(PART / "analysis.py"))
CONFIG = json.loads((PART / "config.json").read_text(encoding="utf-8"))


def fixture() -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Three complete primary countries, with intentionally incomplete Sweden."""
    gdp: list[dict[str, object]] = []
    wealth: list[dict[str, object]] = []
    for country in CONFIG["countries"]:
        for year, value, share in ((1870, 1000, 50), (1910, 2000, 55), (1913, 2100, 56)):
            gdp.append(
                {
                    "countrycode": country["code"],
                    "country": country["name"],
                    "year": year,
                    "gdppc": value,
                }
            )
            if country["primary"] or year == 1870:
                wealth.append(
                    {
                        "ccode": country["wealth_code"],
                        "country_name": country["name"],
                        "year": year,
                        "wealth_top10_percent": share,
                        "source_row": 10,
                    }
                )
    return gdp, wealth


def test_common_interval_and_percentage_units() -> None:
    design = ANALYSIS["Design"].from_config(CONFIG)
    gdp, wealth = fixture()
    panel = ANALYSIS["build_panel"](design, gdp, wealth)
    windows = ANALYSIS["common_windows"](design, panel)
    assert windows == [(1870, 1910)]  # 1913 is context only, even when both inputs exist.
    rows = ANALYSIS["compare"](design, panel, windows)
    assert len(rows) == 4
    for row in rows[:3]:
        assert row["gdp_growth_percent"] == pytest.approx(100.0)
        assert row["gdp_annualised_percent"] == pytest.approx(100 * (2 ** (1 / 40) - 1))
        assert row["wealth_change_pp"] == pytest.approx(5.0)
    assert rows[-1]["status"] == "insufficient_coverage"
    assert rows[-1]["wealth_change_pp"] is None


def test_no_common_interval_does_not_drop_primary_country(tmp_path: Path) -> None:
    design = ANALYSIS["Design"].from_config(CONFIG)
    gdp, wealth = fixture()
    gdp = [
        {**row, "gdppc": None}
        if row["countrycode"] == "USA" and row["year"] == 1910
        else row
        for row in gdp
    ]
    panel = ANALYSIS["build_panel"](design, gdp, wealth)
    assert ANALYSIS["common_windows"](design, panel) == []
    ANALYSIS["write_results"](design, panel, tmp_path)
    result = json.loads((tmp_path / "results/summary.json").read_text(encoding="utf-8"))
    assert result["status"] == "insufficient_common_coverage"
    assert result["primary_window"] is None
    with (tmp_path / "results/coverage.csv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    missing = next(r for r in rows if r["countrycode"] == "USA" and r["year"] == "1910")
    assert missing["gdppc"] == ""
    assert missing["gdp_present"] == "False"
    assert missing["wealth_present"] == "True"
    with (tmp_path / "results/comparisons.csv").open(encoding="utf-8") as stream:
        assert list(csv.DictReader(stream)) == []


def test_rank_common_alternatives_and_ties() -> None:
    design = ANALYSIS["Design"].from_config(CONFIG)
    gdp, wealth = fixture()
    gdp.extend({**r, "year": 1869} for r in gdp[:] if r["year"] == 1870)
    gdp.extend({**r, "year": 1871} for r in gdp[:] if r["year"] == 1870)
    wealth.extend({**r, "year": 1869} for r in wealth[:] if r["year"] == 1870)
    wealth.extend({**r, "year": 1871} for r in wealth[:] if r["year"] == 1870)
    panel = ANALYSIS["build_panel"](design, gdp, wealth)
    assert ANALYSIS["common_windows"](design, panel) == [
        (1870, 1910),
        (1869, 1910),
        (1871, 1910),
    ]


def test_reject_duplicate_and_inconsistent_source_mapping() -> None:
    design = ANALYSIS["Design"].from_config(CONFIG)
    gdp, wealth = fixture()
    with pytest.raises(ValueError, match="Duplicate GDP"):
        ANALYSIS["build_panel"](design, gdp + gdp[:1], wealth)
    with pytest.raises(ValueError, match="Duplicate wealth"):
        ANALYSIS["build_panel"](design, gdp, wealth + wealth[:1])
    wrong = [{**wealth[0], "country_name": "Wrong country"}, *wealth[1:]]
    with pytest.raises(ValueError, match="mapping mismatch"):
        ANALYSIS["build_panel"](design, gdp, wrong)


@pytest.mark.parametrize("value", [-1.0, 101.0, float("nan"), True, "50", None])
def test_invalid_wealth_estimate_is_not_silently_removed(value: object) -> None:
    design = ANALYSIS["Design"].from_config(CONFIG)
    gdp, wealth = fixture()
    wrong = [{**wealth[0], "wealth_top10_percent": value}, *wealth[1:]]
    with pytest.raises(ValueError):
        ANALYSIS["build_panel"](design, gdp, wrong)


def test_missing_and_zero_are_distinct() -> None:
    design = ANALYSIS["Design"].from_config(CONFIG)
    gdp, wealth = fixture()
    zero = [{**wealth[0], "wealth_top10_percent": 0.0}, *wealth[1:]]
    panel = ANALYSIS["build_panel"](design, gdp, zero)
    assert panel.complete("GBR", 1870)
    assert panel.wealth["GBR", 1870] == 0.0
