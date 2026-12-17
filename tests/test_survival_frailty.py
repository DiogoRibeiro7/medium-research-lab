"""Survival Part 8 (frailty, business demography) on synthetic inputs only."""

import json
import math
import runpy
from pathlib import Path
from typing import Any

import pytest

PART = (
    Path(__file__).resolve().parents[1]
    / "studies/statistics/survival-analysis-for-data-scientists/parts"
    / "frailty-business-demography"
)
M: dict[str, Any] = runpy.run_path(str(PART / "analysis.py"))


def jsonstat(values: dict[tuple[str, str, str, int], float], path: Path) -> None:
    geos = sorted({k[0] for k in values})
    sections = sorted({k[1] for k in values})
    indicators = ["V11920", "V11941", "V11942", "V11943", "V11944", "V11945"]
    years = list(range(2004, 2021))
    dims = {
        "indic_sb": indicators,
        "nace_r2": sections,
        "geo": geos,
        "time": [str(y) for y in years],
    }
    out = {}
    for (g, s, i, y), v in values.items():
        if y not in years:
            continue
        position = (
            (indicators.index(i) * len(sections) + sections.index(s)) * len(geos) + geos.index(g)
        ) * len(years) + years.index(y)
        out[str(position)] = v
    document = {
        "id": list(dims),
        "size": [len(v) for v in dims.values()],
        "dimension": {
            k: {"category": {"index": {c: n for n, c in enumerate(v)}}} for k, v in dims.items()
        },
        "value": out,
    }
    path.write_text(json.dumps(document), encoding="utf-8")


def test_read_eurostat_keeps_complete_monotone_country_cohorts(tmp_path: Path) -> None:
    values: dict[tuple[str, str, str, int], float] = {}

    def cohort(geo: str, section: str, year: int, series: list[float]) -> None:
        values[(geo, section, "V11920", year)] = series[0]
        for k, s in enumerate(series[1:], start=1):
            values[(geo, section, f"V1194{k}", year + k)] = s

    cohort("PT", "C", 2010, [100, 80, 60, 50, 45, 40])
    cohort("PT", "F", 2010, [100, 80, 85, 50, 45, 40])  # not monotone
    cohort("EU27_2020", "C", 2010, [1000, 800, 600, 500, 450, 400])  # aggregate
    cohort("ES", "C", 2016, [100, 80, 60, 50, 45, 40])  # would need 2021
    path = tmp_path / "bd.json"
    jsonstat(values, path)
    cohorts, counts = M["read_eurostat"](path)
    assert [(c.geo, c.section, c.year) for c in cohorts] == [("PT", "C", 2010)]
    assert counts["not_monotone"] == 1
    hazards = M["eu_hazards"](cohorts)
    assert hazards["hazard"] == pytest.approx([0.2, 0.25, 1 / 6, 0.1, 1 / 9])
    assert hazards["survival"][-1] == pytest.approx(0.4)
    assert hazards["annual_rate"][0] == pytest.approx(-math.log(0.8) / 0.5)


def test_implied_rates_recover_a_constant_hazard_under_gamma_frailty() -> None:
    rate, variance = 0.3, 1.5
    ends = [0.5, 1.5, 2.5, 3.5, 4.5]
    survival = [(1 + variance * rate * t) ** (-1 / variance) for t in ends]
    recovered = M["implied_individual_rates"](survival, variance)
    assert recovered == pytest.approx([rate] * 5)
    plain = M["implied_individual_rates"](survival, 0.0)
    assert plain[0] > plain[-1]


def test_class_hazard_of_an_exponential_is_constant() -> None:
    survival = lambda t: math.exp(-0.1 * t)  # noqa: E731
    assert M["class_hazard"](survival, 6, 10) == pytest.approx(1 - math.exp(-0.1))
    rows = [{"year": 2004, "at_risk": 10}, {"year": 2023, "at_risk": 30}]
    assert M["open_class_hazard"](survival, rows) == pytest.approx(1 - math.exp(-0.1))


def test_nelder_mead_minimises_a_quadratic() -> None:
    best = M["nelder_mead"](lambda p: (p[0] - 1) ** 2 + 3 * (p[1] + 2) ** 2, [0.0, 0.0])
    assert best == pytest.approx([1.0, -2.0], abs=1e-5)


def test_shared_frailty_recovers_variance_and_age_effects() -> None:
    cell = M["Cell"]
    ages = [0.4, 0.2, 0.1]
    years = [1.0, 1.5]
    multipliers = [0.6, 0.8, 0.9, 1.0, 1.1, 1.2, 1.4] * 20
    mean = sum(multipliers) / len(multipliers)
    multipliers = [m / mean for m in multipliers]
    target = sum((m - 1) ** 2 for m in multipliers) / len(multipliers)
    cells = []
    for k, u in enumerate(multipliers):
        for a, lam in enumerate(ages):
            for y, gam in enumerate(years):
                exposure = 1e6
                cells.append(cell(f"c{k}", (a, y), u * lam * gam * exposure, exposure))
    fit = M["fit_shared_frailty"](cells, [3, 2])
    assert fit["theta"] == pytest.approx(target, rel=0.1)
    ratio = [e / fit["effects"][0][0] for e in fit["effects"][0]]
    assert ratio == pytest.approx([1.0, 0.5, 0.25], rel=1e-4)
    assert fit["effects"][1][1] == pytest.approx(1.5, rel=1e-4)
    plain = M["fit_shared_frailty"](cells, [3, 2], theta_fixed=0.0)
    assert plain["theta"] == 0.0
    assert plain["loglik"] < fit["loglik"]
    proportional = M["proportionality"](cells, fit, {0}, {2})
    assert proportional["slope_late_on_early"] == pytest.approx(1.0, abs=1e-3)
    assert proportional["correlation"] == pytest.approx(1.0, abs=1e-6)


def test_read_bds_skips_suppressed_cells(tmp_path: Path) -> None:
    path = tmp_path / "bds.csv"
    path.write_text(
        "year,sector,fage,firms,firmdeath_firms\n"
        "2010,23,a) 0,100,X\n"
        "2010,23,b) 1,80,20\n"
        "2010,23,k) 26+,50,D\n"
        "2003,23,b) 1,70,10\n",
        encoding="utf-8",
    )
    rows = M["read_bds"](path, "sector")
    assert rows == [{"cluster": "23", "year": 2010, "age": 0, "deaths": 20, "at_risk": 100}]
