"""Verify the sequential decision model against exact finite-horizon enumeration."""

import math
import runpy
from fractions import Fraction
from itertools import product
from pathlib import Path
from typing import Any

import pytest

STUDY = (
    Path(__file__).resolve().parents[1]
    / "studies/mathematics/mathematics-of-persistence"
)


@pytest.fixture(scope="module")
def models() -> dict[str, Any]:
    """Load study-local code using the established test convention."""
    return runpy.run_path(str(STUDY / "stopping.py"))


def _exact_values(
    hazards: tuple[float, ...], reward: int, cost: int
) -> tuple[Fraction, ...]:
    """Independently enumerate each cutoff using exact first-success masses."""
    results = [Fraction(0)]
    for limit in range(1, len(hazards) + 1):
        survival = Fraction(1)
        value = Fraction(0)
        for index, hazard in enumerate(hazards[:limit], start=1):
            mass = survival * Fraction(hazard)
            value += mass * (reward - cost * index)
            survival -= mass
        # A completely unsuccessful path pays for all permitted attempts.
        value -= survival * cost * limit
        results.append(value)
    return tuple(results)


def test_backward_induction_against_enumeration(models: dict[str, Any]) -> None:
    """Exhaust small dyadic hazard paths, checking all states and exact ties."""
    solve = models["optimal_stopping"]
    fixed = models["fixed_horizon_values"]
    for hazards in product((0.0, 0.25, 0.5, 1.0), repeat=4):
        for reward, cost in ((8, 0), (8, 2), (4, 3), (0, 0)):
            result = solve(hazards, reward, cost)
            oracle = _exact_values(hazards, reward, cost)
            assert fixed(hazards, reward, cost) == tuple(map(float, oracle))
            assert result.initial_value == float(max(oracle))
            assert result.attempt_limit == oracle.index(max(oracle))
            for index in range(len(hazards)):
                suffix = _exact_values(hazards[index:], reward, cost)
                assert result.values[index] == float(max(suffix))
                assert result.continuation_values[index] == float(max(suffix[1:]))
                assert result.continue_policy[index] == (max(suffix[1:]) > 0)
            assert result.values[-1] == 0


def test_learning_can_justify_immediate_loss(models: dict[str, Any]) -> None:
    """A valuable future opportunity can justify an unfavorable first attempt."""
    solve = models["optimal_stopping"]
    result = solve([0.01, 0.04], 100, 2)
    assert 0.01 * 100 - 2 < 0
    assert result.continue_policy == (True, True)
    assert result.initial_value == pytest.approx(0.98)
    assert models["fixed_horizon_values"]([0.01, 0.04], 100, 2) == pytest.approx(
        (0, -1, 0.98)
    )


def test_diminishing_returns_and_sunk_costs(models: dict[str, Any]) -> None:
    """Stop when future opportunities cannot justify an additional cost."""
    result = models["optimal_stopping"]([0.5, 0.25, 0.125], 8, 2)
    assert result.continue_policy == (True, False, False)
    assert result.initial_value == 2
    assert result.attempt_limit == 1
    assert result.continuation_values == (2, 0, -1)
    assert result.values == (2, 0, 0, 0)


def test_constant_hazard(models: dict[str, Any]) -> None:
    """Compare the fixed and optimal policies with the geometric closed form."""
    solve = models["optimal_stopping"]
    p, reward, cost, horizon = 0.01, 100, 0.5, 100
    result = solve([p] * horizon, reward, cost)
    expected = (reward - cost / p) * (-math.expm1(horizon * math.log1p(-p)))
    assert result.initial_value == pytest.approx(expected)
    assert result.attempt_limit == horizon
    assert models["fixed_horizon_values"]([p] * horizon, reward, cost)[-1] == (
        pytest.approx(expected)
    )
    assert solve([p] * horizon, reward, 2).attempt_limit == 0
    assert solve([p] * horizon, reward, 1).attempt_limit == 0


def test_edge_cases(models: dict[str, Any]) -> None:
    """Check empty horizons, certainty, zero rewards and cost-free waiting."""
    solve = models["optimal_stopping"]
    fixed = models["fixed_horizon_values"]
    empty = solve([], 10, 1)
    assert empty.values == (0,)
    assert empty.continue_policy == ()
    assert empty.attempt_limit == 0
    assert fixed([], 10, 1) == (0,)
    assert solve([1, 0.5], 10, 1).initial_value == 9
    assert fixed([1, 0.5], 10, 1) == (0, 9, 9)
    assert solve([0, 0], 10, 1).attempt_limit == 0
    assert solve([0, 1], 10, 0).continue_policy == (True, True)
    assert solve([1, 1], 0, 0).attempt_limit == 0


@pytest.mark.parametrize("value", [-1, math.inf, math.nan, True, "1"])
def test_invalid_rewards_and_costs(models: dict[str, Any], value: object) -> None:
    """Reject invalid monetary inputs even for an empty horizon."""
    for name in ("optimal_stopping", "fixed_horizon_values"):
        with pytest.raises(ValueError):
            models[name]([], value, 1)
        with pytest.raises(ValueError):
            models[name]([], 1, value)


@pytest.mark.parametrize("value", [-0.1, 1.01, math.inf, math.nan, True, "0.5"])
def test_invalid_hazards(models: dict[str, Any], value: object) -> None:
    """Reject invalid hazards, including ones after a certain success."""
    for name in ("optimal_stopping", "fixed_horizon_values"):
        with pytest.raises(ValueError):
            models[name]([1, value], 1, 1)


def test_unrepresentable_fixed_horizon_value(models: dict[str, Any]) -> None:
    """Reject floating-point overflow instead of silently reporting infinity."""
    with pytest.raises(OverflowError):
        models["fixed_horizon_values"]([0, 0], 0, 1e308)
