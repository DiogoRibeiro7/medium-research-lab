"""Survival Part 11 (hazard ratios and causal effects) on synthetic cells."""

import importlib.util
import math
import sys
from pathlib import Path
from typing import Any

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("scipy.sparse")

PART = (
    Path(__file__).resolve().parents[1]
    / "studies/statistics/survival-analysis-for-data-scientists/parts"
    / "hazard-ratio-causal-nhanes"
)
_spec = importlib.util.spec_from_file_location("survival_part11", PART / "analysis.py")
assert _spec is not None and _spec.loader is not None
M: Any = importlib.util.module_from_spec(_spec)
sys.modules["survival_part11"] = M
_spec.loader.exec_module(M)

LOG_HR = {"never": 0.0, "former": math.log(1.3), "current": math.log(2.2)}
SHARES = {"never": 5.0, "former": 3.0, "current": 2.0}


def synthetic(seed: int = 3, combos: int = 300) -> Any:
    """Cells whose deaths equal their expected number under a known proportional hazards model."""
    rng = np.random.default_rng(seed)
    effects = {
        name: {
            level: (0.0 if i == 0 else float(rng.normal(0, 0.4))) for i, level in enumerate(levels)
        }
        for name, levels in M.LEVELS.items()
    }
    effects["age_band"] = {band: 0.09 * (M.AGE_MIDPOINTS[band] - 42) for band in M.AGE_BANDS}
    effects["prior_disease"] = {level: 0.0 for level in M.LEVELS["prior_disease"]}
    baseline = 0.004 * np.exp(0.03 * np.arange(M.YEARS))
    keys = []
    for i in range(combos):
        combo = {
            name: levels[i % len(levels)] if i < 20 else levels[int(rng.integers(len(levels)))]
            for name, levels in M.LEVELS.items()
        }
        for status in M.SMOKING:
            keys.append({"smoking": status, **combo})
    n = len(keys)
    person_years = np.zeros((n, M.YEARS))
    deaths = np.zeros((n, M.YEARS))
    for c, key in enumerate(keys):
        lp = LOG_HR[key["smoking"]] + sum(effects[name][key[name]] for name in M.LEVELS)
        person_years[c] = 100.0 * SHARES[key["smoking"]]
        deaths[c] = baseline * math.exp(lp) * person_years[c]
    persons = person_years.copy()
    zero = np.zeros((n, M.YEARS))
    return M.Cells(
        keys=keys,
        persons=persons,
        deaths=deaths,
        deaths_heart=zero,
        deaths_cancer=zero,
        deaths_respiratory=zero,
        person_years=person_years,
        w_persons=2 * persons,
        w_deaths=2 * deaths,
        w_person_years=2 * person_years,
    )


def test_grouped_fit_recovers_the_hazard_ratios() -> None:
    cells = synthetic()
    for name in ("adjusted", "adjusted_with_prior_disease"):
        hr = M.hazard_ratios(M.fit_model(cells, name))
        assert hr["smoking=current"]["hazard_ratio"] == pytest.approx(2.2, rel=1e-8)
        assert hr["smoking=former"]["hazard_ratio"] == pytest.approx(1.3, rel=1e-8)
    by_period = M.hazard_ratios(M.fit_model(cells, "adjusted_by_period"))
    for label in M.PERIOD_LABELS:
        assert by_period[f"smoking=current:years {label}"]["hazard_ratio"] == pytest.approx(
            2.2, rel=1e-8
        )


def test_grouped_fit_matches_poisson_with_year_intercepts() -> None:
    rng = np.random.default_rng(5)
    cells, years = 40, 4
    x = rng.normal(size=(cells, 2))
    person_years = rng.uniform(5, 50, size=(cells, years))
    deaths = rng.poisson(person_years * 0.05 * np.exp(x @ np.array([0.4, -0.7]))[:, None]).astype(
        float
    )
    fit = M.fit_grouped(np.broadcast_to(x, (years, cells, 2)).copy(), deaths, person_years)
    # The score of the full Poisson likelihood is zero at the profiled solution.
    mu = person_years * fit.baseline[None, :] * np.exp(x @ fit.coefficients)[:, None]
    assert np.allclose((deaths - mu).sum(axis=0), 0, atol=1e-8)
    assert np.allclose(x.T @ (deaths - mu).sum(axis=1), 0, atol=1e-8)


def test_life_table_constant_hazard() -> None:
    h = 0.05
    deaths = np.full((1, M.YEARS), h * 10.0)
    person_years = np.full((1, M.YEARS), 10.0)
    survival, rmst = M.life_table(deaths, person_years)
    assert survival[M.HORIZON] == pytest.approx(math.exp(-h * M.HORIZON))
    assert rmst == pytest.approx((1 - math.exp(-h * M.HORIZON)) / h)


def consistent_cells() -> Any:
    """Small cells whose persons, deaths and person-years follow real persons."""
    keys = [
        {"smoking": "never", **{name: levels[0] for name, levels in M.LEVELS.items()}},
        {"smoking": "current", **{name: levels[-1] for name, levels in M.LEVELS.items()}},
    ]
    exits = [  # (year of leaving, died, months in the last year) for each person
        [(0, 1, 3), (2, 0, 12), (2, 1, 7), (5, 0, 4)],
        [(1, 1, 1), (1, 0, 11), (3, 1, 6)],
    ]
    weights = [3.0, 1.5]
    shape = (2, M.YEARS)
    arrays = {name: np.zeros(shape) for name in M.Cells.__dataclass_fields__ if name != "keys"}
    for c, people in enumerate(exits):
        for last, died, months in people:
            for k in range(last + 1):
                py = 1.0 if k < last else months / 12
                arrays["persons"][c, k] += 1
                arrays["person_years"][c, k] += py
                arrays["w_persons"][c, k] += weights[c]
                arrays["w_person_years"][c, k] += weights[c] * py
            arrays["deaths"][c, last] += died
            arrays["w_deaths"][c, last] += weights[c] * died
    return M.Cells(keys=keys, **arrays)


def test_person_types_reproduce_the_cells() -> None:
    cells = consistent_cells()
    types = M.person_types(cells)
    assert types.counts.sum() == 7
    again = M.resampled(cells, types, types.counts)
    for name in ("persons", "deaths", "person_years", "w_persons", "w_deaths", "w_person_years"):
        assert np.allclose(getattr(again, name), getattr(cells, name)), name


def test_ipw_without_confounding_has_unit_weights() -> None:
    cells = synthetic()
    weighting = M.inverse_probability(cells)
    assert np.allclose(weighting.stabilised, 1.0, atol=1e-8)
    assert weighting.diagnostics["mean_weight"]["current"] == pytest.approx(1.0)


def test_standardised_curves_and_non_collapsibility() -> None:
    cells = synthetic()
    fit = M.fit_model(cells, "adjusted_by_period")
    curves = M.standardised(cells, fit)
    # with a common hazard ratio, the conditional curves are powers of each other
    ratio = np.log(curves.by_cell["current"][:, 1:]) / np.log(curves.by_cell["never"][:, 1:])
    assert np.allclose(ratio, 2.2, rtol=1e-8)
    marginal = M.marginal_hazard_ratios(curves.survival)["current"]["by_year"]
    # heterogeneous risks: the marginal hazard ratio starts below 2.2 and falls as the frail die
    assert marginal[0] < 2.2
    assert marginal[-1] < marginal[0]
    summary = M.contrasts(curves.survival, curves.rmst)
    assert summary[f"rmst_difference_{M.HORIZON}_current"] < 0
    assert summary["risk_ratio_10_current"] < 2.2
