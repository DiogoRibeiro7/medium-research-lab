"""Deterministic tests of the first-success probability models."""

import math
import runpy
from pathlib import Path
from typing import Any

import pytest

MODULE = (
    Path(__file__).resolve().parents[1]
    / "studies/mathematics/mathematics-of-persistence/hazards.py"
)


@pytest.fixture(scope="module")
def model() -> dict[str, Any]:
    """Load the study-local implementation without modifying the import path."""
    return runpy.run_path(str(MODULE))


def test_geometric_distribution(model: dict[str, Any]) -> None:
    """Compare all finite-horizon estimands against the geometric formulas."""
    probability = 0.01
    horizon = 700
    distribution = model["FirstSuccessDistribution"](
        model["constant_hazard"](k, probability) for k in range(1, horizon + 1)
    )
    assert distribution.horizon == horizon
    for n in (0, 1, 10, 100, horizon):
        expected = (1 - probability) ** n
        assert distribution.survival[n] == pytest.approx(expected)
        assert distribution.cumulative_success[n] == pytest.approx(1 - expected)
    for target in (0.5, 0.9, 0.95, 0.99, 0.999):
        expected_quantile = math.ceil(math.log1p(-target) / math.log1p(-probability))
        assert distribution.quantile(target) == expected_quantile
    assert distribution.restricted_mean_attempts() == pytest.approx(
        (1 - (1 - probability) ** horizon) / probability
    )
    assert math.fsum(distribution.first_success_mass) + distribution.survival[-1] == (
        pytest.approx(1)
    )


@pytest.mark.parametrize(
    ("name", "expected_quantiles", "saturation"),
    [
        ("additive_hazard", (12, 21, 23, 29, 35), 100),
        ("relative_hazard", (53, 120, 139, 172, 206), 464),
    ],
)
def test_learning_paths(
    model: dict[str, Any], name: str, expected_quantiles: tuple[int, ...], saturation: int
) -> None:
    """Check threshold minimality, monotonicity and probability saturation."""
    hazard = model[name]
    probabilities = [hazard(k, 0.01, 0.01) for k in range(1, 701)]
    distribution = model["FirstSuccessDistribution"](probabilities)
    assert probabilities[0] == 0.01
    assert probabilities == sorted(probabilities)
    assert probabilities[saturation - 2] < 1
    assert probabilities[saturation - 1] == 1
    assert distribution.quantile(1) == saturation
    targets = (0.5, 0.9, 0.95, 0.99, 0.999)
    for target, expected in zip(targets, expected_quantiles, strict=True):
        assert distribution.quantile(target) == expected
        assert distribution.cumulative_success[expected - 1] < target
        assert distribution.cumulative_success[expected] >= target
    assert distribution.cumulative_success == tuple(sorted(distribution.cumulative_success))


def test_power_hazards(model: dict[str, Any]) -> None:
    """Verify the p-series criterion and the Euler product with a tail bound."""
    certain = model["power_eventual_success_is_certain"]
    assert certain(0.01, 0.5)
    assert certain(0.01, 1)
    assert not certain(0.01, 2)
    assert not certain(0, 0)
    assert certain(1, 100)
    scale, horizon = 0.01, 10_000
    distribution = model["FirstSuccessDistribution"](
        model["power_hazard"](k, scale, 2) for k in range(1, horizon + 1)
    )
    limit = model["inverse_square_eventual_success"](scale)
    finite = distribution.cumulative_success[-1]
    # The omitted success probability is bounded by the remaining hazard sum.
    assert 0 < limit - finite <= scale / horizon
    assert model["inverse_square_eventual_success"](0) == 0
    assert model["inverse_square_eventual_success"](1) == 1
    assert model["inverse_square_eventual_success"](1e-20) == pytest.approx(
        math.pi**2 * 1e-20 / 6, rel=1e-12, abs=0
    )


def test_probability_edge_cases(model: dict[str, Any]) -> None:
    """Treat empty horizons, certainty, tiny hazards and censoring explicitly."""
    distribution = model["FirstSuccessDistribution"]
    empty = distribution([])
    assert empty.quantile(0) == 0
    assert empty.quantile(0.01) is None
    assert empty.restricted_mean_attempts() == 0
    never = distribution([0.0] * 5)
    assert never.quantile(1) is None
    assert never.restricted_mean_attempts() == 5
    certain = distribution([0.0, 1.0, 0.5])
    assert certain.first_success_mass == (0.0, 1.0, 0.0)
    assert certain.log_survival[-1] == -math.inf
    assert certain.quantile(1) == 2
    assert certain.restricted_mean_attempts() == 2
    tiny = distribution([1e-20])
    assert tiny.cumulative_success[1] == pytest.approx(1e-20, rel=1e-12, abs=0)
    rounded = distribution([0.5] * 100)
    assert rounded.cumulative_success[-1] == 1
    assert math.isfinite(rounded.log_survival[-1])
    assert rounded.quantile(1) is None
    assert model["relative_hazard"](100, 0, 0.01) == 0


@pytest.mark.parametrize("value", [-0.01, 1.01, math.nan, math.inf, True, "0.5"])
def test_invalid_probabilities(model: dict[str, Any], value: object) -> None:
    """Reject invalid inputs even if previous attempts already imply certainty."""
    with pytest.raises(ValueError):
        model["FirstSuccessDistribution"]([1, value])
    with pytest.raises(ValueError):
        model["FirstSuccessDistribution"]([0.5]).quantile(value)


@pytest.mark.parametrize("attempt", [0, -1, True, 1.5])
def test_invalid_attempts(model: dict[str, Any], attempt: object) -> None:
    """Reject nonpositive and noninteger attempt indices."""
    with pytest.raises(ValueError):
        model["constant_hazard"](attempt, 0.01)


@pytest.mark.parametrize("parameter", [-1, math.nan, math.inf, True])
def test_invalid_parameters(model: dict[str, Any], parameter: object) -> None:
    """Reject invalid growth and power parameters consistently."""
    for name in ("additive_hazard", "relative_hazard", "power_hazard"):
        with pytest.raises(ValueError):
            model[name](2, 0.01, parameter)
