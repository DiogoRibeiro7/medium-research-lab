"""Exact observational equivalence and intervention predictions for two models."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

Mechanism = Literal["attempt_age", "fixed_propensity"]


def _count(value: int, name: str) -> int:
    """Validate a nonnegative integer count without accepting booleans."""
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a nonnegative integer")
    return value


def _mechanism(value: Mechanism) -> Mechanism:
    """Validate the mechanism at runtime as well as through static types."""
    if value not in ("attempt_age", "fixed_propensity"):
        raise ValueError("Unknown mechanism")
    return value


@dataclass(frozen=True)
class EquivalentModels:
    """Attempt-age deterioration and Beta(1,b) fixed latent heterogeneity.

    Both first-success distributions agree exactly. Calculations use rational
    arithmetic to keep equivalence separate from numerical approximation.
    The positive integer b sets the initial probability to 1/(b+1).
    """

    b: int = 99

    def __post_init__(self) -> None:
        """Reject improper beta priors and invalid integer parameters."""
        if _count(self.b, "b") == 0:
            raise ValueError("b must be positive")

    def hazard(self, failures: int) -> Fraction:
        """Return the common next success probability after consecutive failures."""
        failures = _count(failures, "failures")
        return Fraction(1, self.b + failures + 1)

    def survival(self, horizon: int) -> Fraction:
        """Return the common probability P(T > horizon)."""
        horizon = _count(horizon, "horizon")
        return Fraction(self.b, self.b + horizon)

    def cumulative_success(self, horizon: int) -> Fraction:
        """Return the common probability P(T <= horizon)."""
        horizon = _count(horizon, "horizon")
        return Fraction(horizon, self.b + horizon)

    def first_success_mass(self, attempt: int) -> Fraction:
        """Return the common probability P(T = attempt), for attempt >= 1."""
        attempt = _count(attempt, "attempt")
        if attempt == 0:
            raise ValueError("attempt must be positive")
        return self.survival(attempt - 1) * self.hazard(attempt - 1)

    def observed_mass(
        self, observed_attempt: int, event_observed: bool, horizon: int
    ) -> Fraction:
        """Return the probability of a valid fixed-horizon survival observation.

        A success at the final attempt and censoring at that same attempt
        are different observations. For horizon zero only censoring is valid.
        """
        observed_attempt = _count(observed_attempt, "observed_attempt")
        horizon = _count(horizon, "horizon")
        if type(event_observed) is not bool:
            raise ValueError("event_observed must be boolean")
        if event_observed:
            if not 1 <= observed_attempt <= horizon:
                raise ValueError("Success must occur inside the observation horizon")
            return self.first_success_mass(observed_attempt)
        if observed_attempt != horizon:
            raise ValueError("Censoring must occur at the observation horizon")
        return self.survival(horizon)

    def intervention_success(
        self,
        failures: int,
        additional_attempts: int,
        mechanism: Mechanism,
        *,
        reset: bool,
    ) -> Fraction:
        """Return success risk in a fixed landmark risk set after assignment.

        Reset restarts attempt age in the first mechanism but leaves the
        selected individual's latent propensity unchanged in the second.
        Without reset both use the same posterior/conditional risk.
        """
        failures = _count(failures, "failures")
        additional_attempts = _count(additional_attempts, "additional_attempts")
        mechanism = _mechanism(mechanism)
        if type(reset) is not bool:
            raise ValueError("reset must be boolean")
        effective_failures = 0 if reset and mechanism == "attempt_age" else failures
        return Fraction(
            additional_attempts, self.b + effective_failures + additional_attempts
        )

    def reset_risk_difference(
        self, failures: int, additional_attempts: int, mechanism: Mechanism
    ) -> Fraction:
        """Return reset-minus-control risk in the same eligible population."""
        return self.intervention_success(
            failures, additional_attempts, mechanism, reset=True
        ) - self.intervention_success(
            failures, additional_attempts, mechanism, reset=False
        )

    def unrestricted_predictive_hazard(
        self, successes: int, failures: int, mechanism: Mechanism
    ) -> Fraction:
        """Predict the next outcome under an explicitly extended observation design.

        Attempt-age deterioration counts successes and failures alike. Under
        fixed propensity the posterior is Beta(1+successes,b+failures).
        These post-success histories are not observed in the primary experiment.
        """
        successes = _count(successes, "successes")
        failures = _count(failures, "failures")
        mechanism = _mechanism(mechanism)
        numerator = 1 if mechanism == "attempt_age" else 1 + successes
        return Fraction(numerator, self.b + successes + failures + 1)
