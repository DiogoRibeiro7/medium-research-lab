"""Finite-horizon first-success distributions and illustrative hazard models."""

from __future__ import annotations

import math
from collections.abc import Iterable


def _probability(value: float, name: str) -> float:
    """Require a finite real probability, excluding booleans."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a probability")
    if not 0 <= value <= 1:
        raise ValueError(f"{name} must be in [0, 1]")
    return float(value)


def _nonnegative(value: float, name: str) -> float:
    """Require a finite nonnegative model parameter."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be finite and nonnegative")
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} must be finite and nonnegative") from exc
    if not math.isfinite(result) or result < 0:
        raise ValueError(f"{name} must be finite and nonnegative")
    return result


def _attempt_index(attempt: int) -> int:
    """Return a validated one-based attempt index."""
    if isinstance(attempt, bool) or not isinstance(attempt, int) or attempt < 1:
        raise ValueError("attempt must be a positive integer")
    return attempt


def constant_hazard(attempt: int, probability: float) -> float:
    """Return the same conditional success probability at every attempt."""
    _attempt_index(attempt)
    return _probability(probability, "probability")


def additive_hazard(attempt: int, initial: float, increment: float) -> float:
    """Increase the hazard by an absolute increment, capped at one."""
    offset = _attempt_index(attempt) - 1
    initial = _probability(initial, "initial")
    increment = _nonnegative(increment, "increment")
    if increment == 0 or offset == 0:
        return initial
    # Compare before multiplying to avoid overflow for saturated hazards.
    if offset >= (1 - initial) / increment:
        return 1.0
    return min(1.0, initial + offset * increment)


def relative_hazard(attempt: int, initial: float, growth: float) -> float:
    """Increase the hazard multiplicatively, capped at one."""
    offset = _attempt_index(attempt) - 1
    initial = _probability(initial, "initial")
    growth = _nonnegative(growth, "growth")
    if initial in (0, 1) or growth == 0 or offset == 0:
        return initial
    log_initial = math.log(initial)
    log_growth = math.log1p(growth)
    if offset >= -log_initial / log_growth:
        return 1.0
    return min(1.0, math.exp(log_initial + offset * log_growth))


def power_hazard(attempt: int, scale: float, exponent: float) -> float:
    """Return scale / attempt**exponent without overflowing a positive power."""
    attempt = _attempt_index(attempt)
    scale = _probability(scale, "scale")
    exponent = _nonnegative(exponent, "exponent")
    return scale * math.exp(-exponent * math.log(attempt))


def power_eventual_success_is_certain(scale: float, exponent: float) -> bool:
    """Classify almost-sure eventual success for the power hazard family.

    With no unit hazard, the survival product vanishes exactly when the
    hazard sum diverges. A positive scale and exponent <= 1 meet that
    criterion. A unit first hazard guarantees success immediately.
    """
    scale = _probability(scale, "scale")
    exponent = _nonnegative(exponent, "exponent")
    return scale == 1 or (scale > 0 and exponent <= 1)


def inverse_square_eventual_success(scale: float) -> float:
    """Return 1 - sin(pi*sqrt(scale))/(pi*sqrt(scale)) via Euler's product."""
    scale = _probability(scale, "scale")
    if scale in (0, 1):
        return scale
    argument = math.pi * math.sqrt(scale)
    # The series avoids cancellation for very small scale values.
    if argument < 0.01:
        square = argument * argument
        return square * (1 / 6 - square / 120 + square**2 / 5040)
    return 1 - math.sin(argument) / argument


class FirstSuccessDistribution:
    """Represent time to first success using finite conditional hazards.

    Index zero represents the initial state before any attempt. The remaining
    probability after the supplied horizon is right-censored, not necessarily
    permanent failure. Independence is unnecessary because the hazards are
    conditional on surviving all previous attempts.
    """

    def __init__(self, hazards: Iterable[float]) -> None:
        """Validate hazards and accumulate log survival, including index zero."""
        self._hazards = tuple(_probability(value, "hazard") for value in hazards)
        logs = [0.0]
        for hazard in self._hazards:
            previous = logs[-1]
            logs.append(-math.inf if hazard == 1 else previous + math.log1p(-hazard))
        self._log_survival = tuple(logs)

    @property
    def horizon(self) -> int:
        """Return the number of specified attempts."""
        return len(self._hazards)

    @property
    def log_survival(self) -> tuple[float, ...]:
        """Return log P(T > n), preserving extremely small failure probabilities."""
        return self._log_survival

    @property
    def survival(self) -> tuple[float, ...]:
        """Return P(T > n) for n from zero through the horizon."""
        return tuple(math.exp(value) for value in self._log_survival)

    @property
    def cumulative_success(self) -> tuple[float, ...]:
        """Return P(T <= n) using expm1 to avoid cancellation near zero."""
        return tuple(-math.expm1(value) for value in self._log_survival)

    @property
    def first_success_mass(self) -> tuple[float, ...]:
        """Return P(T = k) for k from one through the horizon."""
        return tuple(
            math.exp(log_survival) * hazard
            for log_survival, hazard in zip(
                self._log_survival[:-1], self._hazards, strict=True
            )
        )

    def quantile(self, target: float) -> int | None:
        """Return the first crossing of target, or None within this horizon.

        A target of zero is reached before attempting anything. A target of
        one requires a unit hazard; a rounded cumulative probability of one
        does not count as certainty.
        """
        target = _probability(target, "target")
        threshold = -math.inf if target == 1 else math.log1p(-target)
        return next(
            (index for index, value in enumerate(self._log_survival) if value <= threshold),
            None,
        )

    def restricted_mean_attempts(self) -> float:
        """Return E[min(T, horizon)] using the discrete survival-sum identity."""
        return math.fsum(math.exp(value) for value in self._log_survival[:-1])
