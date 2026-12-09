"""Finite-horizon optimal stopping for conditional first-success probabilities."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass


def _nonnegative(value: float, name: str) -> float:
    """Require a finite, nonnegative real input, excluding booleans."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be finite and nonnegative")
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} must be finite and nonnegative") from exc
    if not math.isfinite(result) or result < 0:
        raise ValueError(f"{name} must be finite and nonnegative")
    return result


def _inputs(
    hazards: Iterable[float], reward: float, cost: float
) -> tuple[tuple[float, ...], float, float]:
    """Validate all inputs, including hazards at unreachable future states."""
    probabilities = tuple(_nonnegative(hazard, "hazard") for hazard in hazards)
    if any(hazard > 1 for hazard in probabilities):
        raise ValueError("hazards must be in [0, 1]")
    return probabilities, _nonnegative(reward, "reward"), _nonnegative(cost, "cost")


@dataclass(frozen=True)
class StoppingPolicy:
    """Optimal values and actions conditional on reaching each attempt.

    Index zero denotes the first attempt, not the state after it.
    Values include the terminal zero at index N; continuation values and
    actions have length N. A true action means pay the cost and attempt.
    The attempt limit is the shortest optimal planned cutoff, accounting for
    certain success and ties. It is not the expected attempt count.
    States after certain success may be unreachable. They still have
    well-defined hypothetical values given the specified hazard sequence.
    """

    values: tuple[float, ...]
    continuation_values: tuple[float, ...]
    continue_policy: tuple[bool, ...]
    attempt_limit: int

    @property
    def initial_value(self) -> float:
        """Return the optimal expected incremental utility before any attempt."""
        return self.values[0]



def optimal_stopping(
    hazards: Iterable[float], reward: float, cost: float
) -> StoppingPolicy:
    """Solve the risk-neutral finite-horizon first-success decision problem.

    Each attempt costs c regardless of outcome, the first success earns R,
    and stopping earns zero incremental utility. Failure alone leads to the
    next specified conditional hazard. There is no discounting, borrowing
    constraint, alternative action or additional observation state.

    V(k) = max(0, h(k)*R - c + (1-h(k))*V(k+1)), with V(N+1) = 0.
    Exact floating-point ties choose stopping. Sunk costs are excluded.
    """
    probabilities, reward, cost = _inputs(hazards, reward, cost)
    horizon = len(probabilities)
    values = [0.0] * (horizon + 1)
    continuation = [0.0] * horizon
    policy = [False] * horizon

    # Work backwards from the last available attempt.
    for index in range(horizon - 1, -1, -1):
        hazard = probabilities[index]
        value = hazard * reward - cost + (1 - hazard) * values[index + 1]
        if not math.isfinite(value):
            raise OverflowError("continuation value is not representable")
        continuation[index] = value
        policy[index] = value > 0
        values[index] = max(0.0, value)

    # A certain success makes later states unreachable. Choose the shortest
    # optimal fixed cutoff, with ties resolved in favor of stopping.
    limit = 0
    for hazard, action in zip(probabilities, policy, strict=True):
        if not action:
            break
        limit += 1
        if hazard == 1:
            break

    return StoppingPolicy(tuple(values), tuple(continuation), tuple(policy), limit)


def fixed_horizon_values(
    hazards: Iterable[float], reward: float, cost: float
) -> tuple[float, ...]:
    """Return expected net utility of committing to each attempt limit 0..N.

    The policy always stops at first success or the selected limit,
    whichever occurs first. The contribution at attempt k is
    P(T >= k) * (h(k)*R - c), accounting for both reward and paid costs.
    """
    probabilities, reward, cost = _inputs(hazards, reward, cost)
    values = [0.0]
    survival = 1.0
    for hazard in probabilities:
        # Use the probability of reaching this attempt, not surviving it.
        value = values[-1] + survival * (hazard * reward - cost)
        if not math.isfinite(value):
            raise OverflowError("fixed-horizon value is not representable")
        values.append(value)
        survival *= 1 - hazard
    return tuple(values)
