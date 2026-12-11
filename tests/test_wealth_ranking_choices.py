"""Wealth ranking multiverse on synthetic inputs only, never the published tables."""

import csv
import json
import math
import runpy
from pathlib import Path
from typing import Any

import pytest

STUDY = Path(__file__).resolve().parents[1] / "studies/economics/wealth-ranking-choices"
M: dict[str, Any] = runpy.run_path(str(STUDY / "analysis.py"))

COUNTRIES = ["BEL", "CHE", "DEU", "ITA", "LUX", "PRT", "USA"]


def synthetic_ubs() -> dict[str, Any]:
    mean = {"CHE": 900, "USA": 700, "LUX": 650, "BEL": 400, "ITA": 280, "PRT": 200, "DEU": 190}
    median = {"LUX": 390, "BEL": 270, "CHE": 140, "ITA": 130, "PRT": 77, "USA": 69, "DEU": 53}

    def table(values: dict[str, int]) -> dict[str, Any]:
        order = sorted(values, key=lambda c: -values[c])
        return {"rows": [{"rank": i + 1, "iso3": c, "usd": values[c]} for i, c in enumerate(order)]}

    debt = {c: 10.0 + i for i, c in enumerate(COUNTRIES)}
    return {
        "average_per_adult_usd": table(mean),
        "median_per_adult_usd": table(median),
        "debt_share_of_gross_wealth": {
            "rows": [{"iso3": c, "percent": v} for c, v in debt.items()]
        },
    }


def synthetic_oecd() -> dict[str, dict[str, float]]:
    base = {"BEL": 500, "DEU": 300, "ITA": 250, "LUX": 900, "PRT": 200, "USA": 1100}
    return {
        c: {"year": 2021.0, "mean_household": v, "median_household": v / 3, "mean_person": v / 2.2}
        for c, v in base.items()
    }


def synthetic_conversions() -> Any:
    years = (2021, 2025)
    ppp = {
        (c, y): (1.0 if c == "USA" else 0.7 + 0.01 * i)
        for i, c in enumerate(COUNTRIES)
        for y in years
    }
    fx = {(c, y): (1.0 if c == "USA" else 0.85) for c in COUNTRIES for y in years}
    share = {(c, y): 0.75 + 0.01 * i for i, c in enumerate(COUNTRIES) for y in years}
    rates = {"USD": 1.175, "CHF": 0.9314, "GBP": 0.8726}
    return M["Conversions"](ppp, {k: v * 1.05 for k, v in ppp.items()}, fx, share, rates)


def test_ranks_and_ties() -> None:
    assert M["ranks"]({"A": 3.0, "B": 5.0, "C": 1.0}) == {"B": 1, "A": 2, "C": 3}
    with pytest.raises(ValueError, match="Tied"):
        M["ranks"]({"A": 1.0, "B": 1.0})


def test_kendall_tau_b() -> None:
    tau = M["kendall_tau_b"]
    assert tau([1, 2, 3, 4], [1, 2, 3, 4]) == 1.0
    assert tau([1, 2, 3, 4], [4, 3, 2, 1]) == -1.0
    assert math.isclose(tau([1, 2, 3], [1, 3, 2]), 1 / 3)


def test_year_end_cross_rates() -> None:
    rates = {"USD": 1.175, "CHF": 0.9314, "GBP": 0.8726}
    assert M["per_usd_year_end"]("USA", rates) == 1.0
    assert math.isclose(M["per_usd_year_end"]("PRT", rates), 1 / 1.175)
    assert math.isclose(M["per_usd_year_end"]("CHE", rates), 0.9314 / 1.175)


def test_adult_share_formula() -> None:
    key = ("PRT", 2025)
    wdi = {
        "SP.POP.TOTL": {key: 1000.0},
        "SP.POP.0014.TO": {key: 130.0},
        "SP.POP.1519.FE.5Y": {key: 5.0},
        "SP.POP.1519.MA.5Y": {key: 6.0},
        "SP.POP.TOTL.FE.IN": {key: 520.0},
        "SP.POP.TOTL.MA.IN": {key: 480.0},
    }
    teens = 0.05 * 520 + 0.06 * 480
    assert math.isclose(M["adult_shares"](wdi)[key], (1000 - 130 - teens) / 1000)


def test_digest_is_checked(tmp_path: Path) -> None:
    path = tmp_path / "x.csv"
    path.write_text("a\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Digest"):
        M["verified"](tmp_path, {"path": "x.csv", "sha256": "0" * 64})


def test_oecd_latest_complete_year(tmp_path: Path) -> None:
    fields = [
        "MEASURE",
        "UNIT_MEASURE",
        "STATISTICAL_OPERATION",
        "PRICE_BASE",
        "REF_AREA",
        "TIME_PERIOD",
        "OBS_VALUE",
        "CURRENCY",
    ]
    rows = [
        ["NW", "XDC_HH", "MEAN", "V", "PRT", "2017", "10", "EUR"],
        ["NW", "XDC_HH", "MEDIAN", "V", "PRT", "2017", "5", "EUR"],
        ["NW", "XDC_PS", "MEAN", "V", "PRT", "2017", "4", "EUR"],
        ["NW", "XDC_HH", "MEAN", "V", "PRT", "2020", "12", "EUR"],
    ]
    path = tmp_path / "w.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(fields)
        writer.writerows(rows)
    out = M["oecd_latest"](path)
    assert out["PRT"]["year"] == 2017.0
    assert out["PRT"]["median_household"] == 5.0


def test_multiverse_end_to_end(tmp_path: Path) -> None:
    ubs_path = tmp_path / "ubs.json"
    ubs_path.write_text(json.dumps(synthetic_ubs()), encoding="utf-8")
    ubs = M["load_ubs"](ubs_path)
    result = M["analyse"](ubs, synthetic_oecd(), synthetic_conversions())
    assert result["comparison_set_s"]["countries"] == COUNTRIES
    assert result["ubs_on_s"]["countries"] == COUNTRIES
    assert "CHE" not in result["all_on_s_star"]["countries"]
    assert len(result["ubs_on_s"]["specifications"]) == 12
    assert len(result["all_on_s_star"]["specifications"]) == 21
    assert result["comparison_set_s"]["mean_rank_in_s"]["USA"] == 2
    assert result["comparison_set_s"]["median_rank_in_s"]["USA"] == 6
    factors = result["all_on_s_star"]["one_factor"]
    assert set(factors) == {"source", "statistic", "unit", "currency", "wealth"}
    for block in ("ubs_on_s", "all_on_s_star"):
        for row in result[block]["by_country"].values():
            assert 1 <= row["best"] <= row["worst"]


def test_rejects_inconsistent_ubs_table(tmp_path: Path) -> None:
    bad = synthetic_ubs()
    bad["median_per_adult_usd"]["rows"][0]["usd"] = 1
    path = tmp_path / "ubs.json"
    path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="decrease"):
        M["load_ubs"](path)


def test_figures_render_from_results(tmp_path: Path) -> None:
    """Every publication figure renders from an analysis result, never from raw inputs."""
    pytest.importorskip("matplotlib")
    ubs_path = tmp_path / "ubs.json"
    ubs_path.write_text(json.dumps(synthetic_ubs()), encoding="utf-8")
    result = M["analyse"](M["load_ubs"](ubs_path), synthetic_oecd(), synthetic_conversions())
    results_path = tmp_path / "results.json"
    results_path.write_text(json.dumps(result), encoding="utf-8")
    figures = runpy.run_path(str(STUDY / "figures.py"))
    output = tmp_path / "figures"
    assert figures["main"](["--results", str(results_path), "--output", str(output)]) == 0
    expected = {"mean-median-slope", "rank-ranges", "choice-sensitivity", "us-ranks"}
    assert {p.name for p in output.iterdir()} == expected
    for name in expected:
        assert (output / name / "medium.png").stat().st_size > 0
