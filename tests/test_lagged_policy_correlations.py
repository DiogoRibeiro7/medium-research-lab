"""Offline tests for the matrix audit of the lagged-policy-correlations study."""

import importlib.util
import math
import sys
from pathlib import Path
from random import Random
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
PART = ROOT / "studies" / "statistics" / "lagged-policy-correlations" / "parts" / "matrix-audit"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("lagged_matrix_audit", PART / "analysis.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


analysis = _load()


def _ar1(phi: float, n: int, rng: Random) -> list[float | None]:
    x = 0.0
    out: list[float | None] = []
    for _ in range(n + 50):
        x = phi * x + rng.gauss(0.0, 1.0)
        out.append(x)
    return out[50:]


def test_lag_convention_puts_the_column_earlier() -> None:
    a: list[float | None] = [float(t * t % 7) for t in range(20)]
    b: list[float | None] = [None, *a[:-1]]  # b[t] = a[t - 1]
    r, n = analysis.corr_lag(b, a, 1)  # row b at t, column a at t - 1, which is b at t
    assert r == pytest.approx(1.0) and n == 19
    r_same, _ = analysis.corr_lag(a, b, -1)  # row a at t, column b at t + 1 = a at t
    assert r_same == pytest.approx(1.0)


def test_reversed_cell_has_opposite_lag() -> None:
    rng = Random(1)
    x = _ar1(0.5, 40, rng)
    y = _ar1(0.5, 40, rng)
    assert analysis.corr_lag(x, y, 2)[0] == pytest.approx(analysis.corr_lag(y, x, -2)[0])


def test_ar_filter_whitens_a_known_ar1() -> None:
    rng = Random(7)
    x = _ar1(0.8, 400, rng)
    fit = analysis.fit_ar(x, 3)
    assert fit is not None and fit.order >= 1
    white = analysis.ar_filter(x, fit.coefs)
    assert abs(analysis.lag1(white) or 0.0) < 0.1


def test_surrogate_keeps_missing_pattern_and_persistence() -> None:
    rng = Random(3)
    x = _ar1(0.9, 200, rng)
    x[10] = None
    fit = analysis.fit_ar(x, 3)
    assert fit is not None
    fake = analysis.surrogate(x, fit, Random(4))
    assert fake[10] is None
    assert all((a is None) == (b is None) for a, b in zip(x, fake, strict=True))
    assert (analysis.lag1(fake) or 0.0) > 0.6


def test_over_differencing_creates_minus_half_c() -> None:
    rng = Random(11)
    n, c = 20000, 0.6
    x: list[float | None] = []
    y: list[float | None] = []
    for _ in range(n):
        z = rng.gauss(0, 1)
        x.append(z)
        y.append(c * z + math.sqrt(1 - c * c) * rng.gauss(0, 1))
    dx, dy = analysis.difference(x), analysis.difference(y)
    assert analysis.corr_lag(dx, dy, 1)[0] == pytest.approx(-c / 2, abs=0.03)
    assert analysis.corr_lag(dx, dy, -1)[0] == pytest.approx(-c / 2, abs=0.03)


def test_benjamini_hochberg_step_up() -> None:
    assert analysis.bh([0.001, 0.02, 0.03, 0.5], 0.05) == [True, True, True, False]
    assert analysis.bh([0.2, 0.3], 0.05) == [False, False]


def test_distribution_tails() -> None:
    assert analysis.chi2_sf(3.841458820694124, 1) == pytest.approx(0.05, abs=1e-6)
    assert analysis.chi2_sf(14.067140449340169, 7) == pytest.approx(0.05, abs=1e-6)
    assert analysis.f_sf(3.0, 2, 20) == pytest.approx(0.0725, abs=1e-3)
    assert analysis.t_quantile(0.975, 26) == pytest.approx(2.0555, abs=1e-3)


def test_dumitrescu_hurlin_is_centred_under_independence() -> None:
    rng = Random(5)
    countries = [f"C{i}" for i in range(60)]
    xs = {c: _ar1(0.3, 30, rng) for c in countries}
    ys = {c: _ar1(0.3, 30, rng) for c in countries}
    result = analysis.dumitrescu_hurlin(xs, ys, countries, 2)
    assert abs(result["z_tilde"]) < 3.0
    zs = {c: _ar1(0.3, 30, rng) for c in countries}
    conditional = analysis.dumitrescu_hurlin(xs, ys, countries, 2, zs)
    assert abs(conditional["z_tilde"]) < 3.0


def test_two_way_demean_removes_both_effects() -> None:
    units = ["a", "a", "b", "b", "c", "c"]
    periods = [1, 2, 1, 2, 1, 2]
    values = [10.0 + p for p in periods]
    values = [v + {"a": 0.0, "b": 5.0, "c": -3.0}[u] for v, u in zip(values, units, strict=True)]
    (out,) = analysis.two_way_demean([values], units, periods, True)
    assert max(abs(v) for v in out) < 1e-9


def test_reading_of_cell_directions() -> None:
    variables = {"p": {"side": "policy"}, "o": {"side": "outcome"}, "q": {"side": "policy"}}
    assert analysis.reading("p", "o", 0, variables) == "same year"
    assert analysis.reading("p", "o", 1, variables) == "outcome leads policy"
    assert analysis.reading("p", "o", -1, variables) == "policy leads outcome"
    assert analysis.reading("p", "q", 2, variables) == "within policy block"


def test_curated_rows_build_the_panel_with_filters_gaps_and_breaks() -> None:
    config = {
        "first_year": 2000,
        "last_year": 2002,
        "countries": ["PT", "ES"],
        "order": ["exp", "gdp", "une", "rexp"],
        "variables": {
            "exp": {"input": "government", "filters": {"na_item": "TE", "unit": "PC_GDP"}},
            "gdp": {"input": "growth", "filters": {"na_item": "B1GQ"}},
            "une": {"input": "unemployment", "filters": {"sex": "T"}},
            "rexp": {"derived": "real_expenditure_growth"},
        },
    }
    government = [
        {"na_item": "TE", "unit": "PC_GDP", "geo": "PT", "time": 2000, "value": 40.0},
        {"na_item": "TE", "unit": "PC_GDP", "geo": "PT", "time": 2001, "value": 44.0},
        {"na_item": "TR", "unit": "PC_GDP", "geo": "PT", "time": 2001, "value": 99.0},
        {"na_item": "TE", "unit": "MIO_EUR", "geo": "PT", "time": 2002, "value": 99.0},
        {"na_item": "TE", "unit": "PC_GDP", "geo": "ES", "time": 2001, "value": None},
        {"na_item": "TE", "unit": "PC_GDP", "geo": "FR", "time": 2001, "value": 50.0},
        {"na_item": "TE", "unit": "PC_GDP", "geo": "PT", "time": 1999, "value": 30.0},
    ]
    growth = [{"na_item": "B1GQ", "geo": "PT", "time": 2001, "value": 2.0}]
    unemployment = [
        {"sex": "T", "geo": "PT", "time": 2001, "value": 5.0, "status": "b"},
        {"sex": "T", "geo": "PT", "time": 2002, "value": 6.0, "status": None},
        {"sex": "T", "geo": "ES", "time": 2002, "value": None, "status": "bu"},
    ]
    data = analysis.load_data(
        config, {"government": government, "growth": growth, "unemployment": unemployment}
    )
    assert data.levels["exp"] == {"PT": [40.0, 44.0, None], "ES": [None, None, None]}
    assert data.levels["une"]["PT"] == [None, 5.0, 6.0]
    # A flag on a cell without a value is not a usable break in an observed series.
    assert data.breaks == {"PT": {2001}, "ES": set()}
    expected = 100.0 * (math.log(44.0) - math.log(40.0) + math.log1p(0.02))
    assert data.levels["rexp"]["PT"][1] == pytest.approx(expected)
    assert data.levels["rexp"]["PT"][2] is None
