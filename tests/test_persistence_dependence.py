"""Check Bayesian mixture identities and dependence counterexamples."""

import math
import runpy
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

STUDY = (
    Path(__file__).resolve().parents[1]
    / "studies/mathematics/mathematics-of-persistence"
)


@pytest.fixture(scope="module")
def models() -> dict[str, Any]:
    """Load both study-local modules for independent cross-checks."""
    return runpy.run_path(str(STUDY / "hazards.py")) | runpy.run_path(
        str(STUDY / "dependence.py")
    )


def test_beta_ratio_and_posterior(models: dict[str, Any]) -> None:
    """Compare predictive hazards and the beta ratio with exact rational arithmetic."""
    mixture = models["BetaBernoulliMixture"](2, 198)
    assert mixture.marginal_probability == pytest.approx(0.01)
    assert mixture.pairwise_correlation == pytest.approx(1 / 201)
    survival = Fraction(1)
    for n in range(101):
        assert mixture.log_survival(n) == pytest.approx(math.log(float(survival)))
        assert mixture.cumulative_success(n) == pytest.approx(float(1 - survival))
        expected_hazard = Fraction(2, 200 + n)
        posterior = mixture.posterior_after_failures(n)
        assert posterior.alpha == 2
        assert posterior.beta == 198 + n
        assert posterior.marginal_probability == pytest.approx(float(expected_hazard))
        assert mixture.predictive_hazard(n) == pytest.approx(float(expected_hazard))
        survival *= Fraction(198 + n, 200 + n)


def test_equal_mean_heterogeneity(models: dict[str, Any]) -> None:
    """Isolate concentration while keeping each attempt's marginal mean fixed."""
    beta = models["BetaBernoulliMixture"]
    mixtures = [beta(0.1, 9.9), beta(1, 99), beta(10, 990)]
    for mixture in mixtures:
        assert mixture.marginal_probability == pytest.approx(0.01)
        assert mixture.cumulative_success(1) == pytest.approx(0.01)
        hazards = [mixture.predictive_hazard(k) for k in range(500)]
        assert all(left > right for left, right in pairwise(hazards))
        distribution = models["FirstSuccessDistribution"](hazards)
        for n in (10, 100, 500):
            assert mixture.log_survival(n) == pytest.approx(distribution.log_survival[n])
    for n in (2, 10, 100, 500):
        probabilities = [mixture.cumulative_success(n) for mixture in mixtures]
        independent = -math.expm1(n * math.log1p(-0.01))
        assert 0.01 < probabilities[0] < probabilities[1] < probabilities[2] < independent


def test_eventual_success_and_infinite_mean(models: dict[str, Any]) -> None:
    """Check the closed form for alpha=1 and the unrestricted mean criterion."""
    beta = models["BetaBernoulliMixture"]
    boundary = beta(1, 99)
    for n in (0, 1, 100, 10_000):
        assert boundary.cumulative_success(n) == pytest.approx(n / (99 + n))
    assert math.isinf(boundary.expected_attempts())
    assert math.isinf(beta(0.1, 9.9).expected_attempts())
    finite = beta(2, 198)
    assert finite.expected_attempts() == pytest.approx(199)
    restricted = models["FirstSuccessDistribution"](
        finite.predictive_hazard(k) for k in range(1000)
    ).restricted_mean_attempts()
    # With alpha=2, S(n)=beta*(beta+1)/((beta+n)*(beta+n+1)).
    # The finite survival sum telescopes.
    assert restricted == pytest.approx(199 * 1000 / (198 + 1000))
    assert restricted < finite.expected_attempts()


def test_perfect_dependence(models: dict[str, Any]) -> None:
    """Give an exact counterexample with unchanged marginals and no independent retries."""
    hazard = models["perfectly_dependent_hazard"]
    log_survival = models["perfectly_dependent_log_survival"]
    for p in (0.0, 0.01, 1.0):
        distribution = models["FirstSuccessDistribution"](hazard(k, p) for k in range(100))
        assert distribution.cumulative_success[-1] == pytest.approx(p)
        assert distribution.log_survival[-1] == log_survival(100, p)
        assert log_survival(0, p) == 0
    assert -math.expm1(log_survival(100, 0.01)) == pytest.approx(0.01)


def test_numerical_stability(models: dict[str, Any]) -> None:
    """Preserve tiny success probabilities and finite log survival near certainty."""
    beta = models["BetaBernoulliMixture"]
    tiny = beta(1e-20, 1)
    assert tiny.cumulative_success(1) == pytest.approx(1e-20, rel=1e-12, abs=0)
    extreme = beta(1e300, 1e-300)
    assert extreme.predictive_hazard(0) == 1.0
    assert math.isfinite(extreme.log_survival(1))
    assert extreme.log_survival(1) == pytest.approx(-600 * math.log(10))


@pytest.mark.parametrize("value", [0, -1, math.inf, math.nan, True, "1"])
def test_invalid_shapes(models: dict[str, Any], value: object) -> None:
    """Reject improper beta priors in either shape parameter."""
    beta = models["BetaBernoulliMixture"]
    with pytest.raises(ValueError):
        beta(value, 1)
    with pytest.raises(ValueError):
        beta(1, value)


def test_invalid_concentration(models: dict[str, Any]) -> None:
    """Reject a concentration outside the representable floating-point range."""
    with pytest.raises(ValueError):
        models["BetaBernoulliMixture"](1e308, 1e308)


@pytest.mark.parametrize("value", [-1, True, 1.5, "1"])
def test_invalid_counts(models: dict[str, Any], value: object) -> None:
    """Reject invalid attempt counts across the mixture and dependent models."""
    mixture = models["BetaBernoulliMixture"](1, 99)
    for method in (
        mixture.posterior_after_failures,
        mixture.predictive_hazard,
        mixture.log_survival,
        mixture.cumulative_success,
    ):
        with pytest.raises(ValueError):
            method(value)
    for name in ("perfectly_dependent_hazard", "perfectly_dependent_log_survival"):
        with pytest.raises(ValueError):
            models[name](value, 0.01)


@pytest.mark.parametrize("value", [-0.01, 1.01, math.inf, math.nan, True, "0.01"])
def test_invalid_marginals(models: dict[str, Any], value: object) -> None:
    """Validate probabilities even at an empty horizon or after a failure."""
    with pytest.raises(ValueError):
        models["perfectly_dependent_log_survival"](0, value)
    with pytest.raises(ValueError):
        models["perfectly_dependent_hazard"](1, value)
