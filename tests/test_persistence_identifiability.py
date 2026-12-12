"""Check equivalent observational laws and distinguishable interventions."""

import math
import runpy
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

MODULE = (
    Path(__file__).resolve().parents[1]
    / "studies/mathematics/mathematics-of-persistence/parts/failure-identifiability/models.py"
)


@pytest.fixture(scope="module")
def models() -> dict[str, Any]:
    """Load the study-local analytical implementation."""
    return runpy.run_path(str(MODULE))


def _beta(a: int, b: int) -> Fraction:
    """Evaluate the beta integral independently for positive integer shapes."""
    return Fraction(math.factorial(a - 1) * math.factorial(b - 1), math.factorial(a + b - 1))


@pytest.mark.parametrize("b", [1, 9, 99, 999])
def test_exact_observational_equivalence(models: dict[str, Any], b: int) -> None:
    """Compare the two independent mathematical derivations at every horizon."""
    model = models["EquivalentModels"](b)
    survival = Fraction(1)
    masses: list[Fraction] = []
    for n in range(101):
        integrated = _beta(1, b + n) / _beta(1, b)
        assert survival == integrated == model.survival(n)
        assert model.cumulative_success(n) == 1 - integrated
        assert model.hazard(n) == _beta(2, b + n) / _beta(1, b + n)
        if n:
            assert sum(masses) == 1 - survival
        mass = survival * Fraction(1, b + n + 1)
        assert mass == _beta(2, b + n) / _beta(1, b)
        assert model.first_success_mass(n + 1) == mass
        masses.append(mass)
        survival *= Fraction(b + n, b + n + 1)


def test_censored_observation_likelihood(models: dict[str, Any]) -> None:
    """Verify support and probabilities including success exactly at the horizon."""
    model = models["EquivalentModels"]()
    for horizon in (0, 1, 10, 100):
        masses = [model.observed_mass(k, True, horizon) for k in range(1, horizon + 1)]
        censored = model.observed_mass(horizon, False, horizon)
        assert censored == model.survival(horizon)
        assert sum(masses) + censored == 1
        if horizon:
            assert masses[-1] == model.first_success_mass(horizon)
    with pytest.raises(ValueError):
        model.observed_mass(0, True, 100)
    with pytest.raises(ValueError):
        model.observed_mass(101, True, 100)
    with pytest.raises(ValueError):
        model.observed_mass(99, False, 100)


def test_landmark_intervention(models: dict[str, Any]) -> None:
    """Compare exact conditional risk with two independent derivations."""
    model = models["EquivalentModels"]()
    for n in (0, 10, 50, 100, 200):
        for m in (0, 10, 50, 100, 200):
            # Attempt-age control risk is the telescoping conditional survival.
            control = 1 - model.survival(n + m) / model.survival(n)
            # Fixed-propensity controls are selected by their previous failures.
            posterior = 1 - _beta(1, 99 + n + m) / _beta(1, 99 + n)
            assert control == posterior
            for mechanism in ("attempt_age", "fixed_propensity"):
                assert model.intervention_success(n, m, mechanism, reset=False) == control
            assert model.intervention_success(n, m, "attempt_age", reset=True) == (
                model.cumulative_success(m)
            )
            assert model.intervention_success(n, m, "fixed_propensity", reset=True) == posterior
            assert model.reset_risk_difference(n, m, "fixed_propensity") == 0
            difference = model.reset_risk_difference(n, m, "attempt_age")
            assert difference == Fraction(n * m, (99 + m) * (99 + n + m))
            assert (difference > 0) == (n > 0 and m > 0)
    assert model.reset_risk_difference(100, 100, "attempt_age") == Fraction(10000, 59501)


def test_unrestricted_histories(models: dict[str, Any]) -> None:
    """Verify that post-success information separates the extended mechanisms."""
    model = models["EquivalentModels"]()
    for s in (0, 1, 5):
        for f in (0, 10, 99):
            age = model.unrestricted_predictive_hazard(s, f, "attempt_age")
            latent = model.unrestricted_predictive_hazard(s, f, "fixed_propensity")
            assert age == model.hazard(s + f)
            assert latent == _beta(2 + s, 99 + f) / _beta(1 + s, 99 + f)
            assert (latent > age) == (s > 0)


@pytest.mark.parametrize("value", [-1, True, 1.5, "1"])
def test_invalid_counts(models: dict[str, Any], value: object) -> None:
    """Reject invalid attempt counts, including those on unused branches."""
    model = models["EquivalentModels"]()
    for method in (model.hazard, model.survival, model.cumulative_success):
        with pytest.raises(ValueError):
            method(value)
    with pytest.raises(ValueError):
        model.intervention_success(value, 0, "attempt_age", reset=True)
    with pytest.raises(ValueError):
        model.intervention_success(0, value, "fixed_propensity", reset=False)


def test_invalid_design(models: dict[str, Any]) -> None:
    """Reject invalid beta parameters, observation flags and mechanism labels."""
    for b in (0, -1, True, 1.5, "99"):
        with pytest.raises(ValueError):
            models["EquivalentModels"](b)
    model = models["EquivalentModels"]()
    with pytest.raises(ValueError):
        model.first_success_mass(0)
    with pytest.raises(ValueError):
        model.observed_mass(1, 1, 1)
    with pytest.raises(ValueError):
        model.intervention_success(0, 0, "unknown", reset=False)
    with pytest.raises(ValueError):
        model.intervention_success(0, 0, "attempt_age", reset=1)
    with pytest.raises(ValueError):
        model.unrestricted_predictive_hazard(-1, 0, "fixed_propensity")
