"""Bayesian uncertainty and dependence in repeated success attempts."""

from __future__ import annotations

import math
from dataclasses import dataclass


def _positive_shape(value: float, name: str) -> float:
    """Validate a finite, strictly positive beta shape parameter."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be finite and positive")
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} must be finite and positive") from exc
    if not math.isfinite(result) or result <= 0:
        raise ValueError(f"{name} must be finite and positive")
    return result


def _count(value: int, name: str) -> int:
    """Validate a nonnegative integer count, excluding booleans."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a nonnegative integer")
    return value


def _probability(value: float) -> float:
    """Validate a marginal success probability."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("probability must be in [0, 1]")
    if not 0 <= value <= 1:
        raise ValueError("probability must be in [0, 1]")
    return float(value)


@dataclass(frozen=True)
class BetaBernoulliMixture:
    """Draw a propensity once, then attempt independently given that propensity.

    The unconditional outcomes are exchangeable, not independent. Updating
    the predictive probability after failures changes information about the
    latent propensity; it does not change the individual's propensity.
    """

    alpha: float
    beta: float

    def __post_init__(self) -> None:
        """Reject invalid or unrepresentable prior concentration."""
        alpha = _positive_shape(self.alpha, "alpha")
        beta = _positive_shape(self.beta, "beta")
        if not math.isfinite(alpha + beta):
            raise ValueError("prior concentration must be finite")
        object.__setattr__(self, "alpha", alpha)
        object.__setattr__(self, "beta", beta)

    @property
    def marginal_probability(self) -> float:
        """Return the common marginal success probability E[P]."""
        return self.alpha / (self.alpha + self.beta)

    @property
    def pairwise_correlation(self) -> float:
        """Return Corr(X_i, X_j) for distinct unrestricted attempts."""
        return 1 / (self.alpha + self.beta + 1)

    def posterior_after_failures(self, failures: int) -> BetaBernoulliMixture:
        """Return the posterior Beta(alpha, beta + failures)."""
        failures = _count(failures, "failures")
        return BetaBernoulliMixture(self.alpha, self.beta + failures)

    def predictive_hazard(self, failures: int) -> float:
        """Return the conditional probability of success on the next attempt."""
        failures = _count(failures, "failures")
        return self.alpha / (self.alpha + (self.beta + failures))

    def _log_failure(self, failures: int) -> float:
        """Compute the next log failure probability without rounding away survival."""
        failure_shape = self.beta + failures
        ratio = self.alpha / failure_shape
        # The odds may overflow even though their logarithm remains finite.
        if math.isinf(ratio):
            return math.log(failure_shape) - math.log(self.alpha + failure_shape)
        return -math.log1p(ratio)

    def log_survival(self, horizon: int) -> float:
        """Return log B(alpha, beta+n)/B(alpha, beta) using its finite product.

        This avoids subtracting nearly equal log-gamma values and remains
        finite even if the predictive hazard rounds to one.
        """
        horizon = _count(horizon, "horizon")
        return math.fsum(self._log_failure(k) for k in range(horizon))

    def cumulative_success(self, horizon: int) -> float:
        """Return P(T <= horizon), integrating over the latent propensity."""
        return -math.expm1(self.log_survival(horizon))

    def expected_attempts(self) -> float:
        """Return E[T] = E[1/P], infinite when alpha <= 1.

        Every proper beta prior assigns probability one to P > 0, so eventual
        success is almost sure even when this unconditional mean diverges.
        """
        if self.alpha <= 1:
            return math.inf
        return 1 + self.beta / (self.alpha - 1)


def perfectly_dependent_hazard(failures: int, probability: float) -> float:
    """Return the hazard when a single Bernoulli outcome is reused forever.

    After a failure every subsequent outcome is a failure. For probability
    one, the post-failure conditioning event is impossible; zero is used
    solely as a harmless placeholder in finite hazard paths.
    """
    failures = _count(failures, "failures")
    probability = _probability(probability)
    return probability if failures == 0 else 0.0


def perfectly_dependent_log_survival(horizon: int, probability: float) -> float:
    """Return log survival for identical outcomes across all attempts."""
    horizon = _count(horizon, "horizon")
    probability = _probability(probability)
    if horizon == 0:
        return 0.0
    return -math.inf if probability == 1 else math.log1p(-probability)
