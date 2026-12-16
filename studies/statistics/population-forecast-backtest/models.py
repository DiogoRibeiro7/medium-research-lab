"""Forecasting models on the log of a population, and the distributions they need.

A model sees the populations at equal steps up to the origin and returns, for each number of steps
ahead, a point forecast of the log change and the scale of its Student t predictive distribution.
Standard library only.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True, slots=True)
class Forecast:
    """Log change since the origin: centre, scale and degrees of freedom."""

    centre: float
    scale: float
    df: int

    def interval(self, level: float) -> tuple[float, float]:
        """Central interval at the given level."""
        half = self.scale * student_t_quantile(0.5 + level / 2, self.df)
        return self.centre - half, self.centre + half


def log_growth(populations: Sequence[float]) -> list[float]:
    """Log change between consecutive observations."""
    if len(populations) < 4 or min(populations) <= 0:
        raise ValueError("Need at least four positive populations")
    return [math.log(b / a) for a, b in itertools.pairwise(populations)]


def mean(values: Sequence[float]) -> float:
    """Arithmetic mean."""
    return math.fsum(values) / len(values)


def no_change(growth: Sequence[float], steps: int) -> Forecast:
    """The last value forever; shocks around zero."""
    variance = mean([g * g for g in growth])
    return Forecast(0.0, math.sqrt(variance * steps), len(growth))


def brownian(growth: Sequence[float], steps: int) -> Forecast:
    """Geometric Brownian motion: constant drift, independent shocks, drift estimated."""
    n = len(growth)
    drift = mean(growth)
    variance = math.fsum((g - drift) ** 2 for g in growth) / (n - 1)
    return Forecast(drift * steps, math.sqrt(variance * (steps + steps**2 / n)), n - 1)


def last_growth(growth: Sequence[float], steps: int) -> Forecast:
    """The last growth rate forever: a random walk in growth."""
    changes = [b - a for a, b in itertools.pairwise(growth)]
    variance = mean([c * c for c in changes])
    factor = steps * (steps + 1) * (2 * steps + 1) / 6
    return Forecast(growth[-1] * steps, math.sqrt(variance * factor), len(changes))


def damped_growth(growth: Sequence[float], steps: int, phi: float) -> Forecast:
    """The last growth rate shrinking by a factor phi at each step."""
    if not 0 < phi < 1:
        raise ValueError("phi must be between 0 and 1")
    centre = growth[-1] * math.fsum(phi**j for j in range(1, steps + 1))
    innovations = [b - phi * a for a, b in itertools.pairwise(growth)]
    variance = mean([e * e for e in innovations])
    factor = math.fsum(((1 - phi**j) / (1 - phi)) ** 2 for j in range(1, steps + 1))
    return Forecast(centre, math.sqrt(variance * factor), len(innovations))


def pooled_phi(growth_by_country: Mapping[str, Sequence[float]]) -> float:
    """Least squares of growth on its previous value, no intercept, all countries together."""
    pairs = [(a, b) for growth in growth_by_country.values() for a, b in itertools.pairwise(growth)]
    return math.fsum(a * b for a, b in pairs) / math.fsum(a * a for a, _ in pairs)


# ------------------------------------------------------------ Student t


def _beta_fraction(a: float, b: float, x: float) -> float:
    """Continued fraction of the incomplete beta function (Lentz)."""
    tiny = 1e-300
    c, d = 1.0, 1 - (a + b) * x / (a + 1)
    d = 1 / (d if abs(d) > tiny else tiny)
    result = d
    for m in range(1, 400):
        for numerator in (
            m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)),
            -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1)),
        ):
            d = 1 + numerator * d
            d = 1 / (d if abs(d) > tiny else tiny)
            c = 1 + numerator / c
            c = c if abs(c) > tiny else tiny
            result *= d * c
        if abs(d * c - 1) < 1e-14:
            break
    return result


def incomplete_beta(a: float, b: float, x: float) -> float:
    """Regularised incomplete beta function."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    log_front = (
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    )
    if x < (a + 1) / (a + b + 2):
        return math.exp(log_front) * _beta_fraction(a, b, x) / a
    return 1 - math.exp(log_front) * _beta_fraction(b, a, 1 - x) / b


def student_t_cdf(value: float, df: int) -> float:
    """Distribution function of Student's t."""
    tail = incomplete_beta(df / 2, 0.5, df / (df + value * value)) / 2
    return 1 - tail if value > 0 else tail


@lru_cache(maxsize=4096)
def student_t_quantile(probability: float, df: int) -> float:
    """Quantile by bisection, exact to about 1e-10."""
    if not 0 < probability < 1 or df < 1:
        raise ValueError("Invalid probability or degrees of freedom")
    low, high = -1e4, 1e4
    for _ in range(200):
        middle = (low + high) / 2
        if student_t_cdf(middle, df) < probability:
            low = middle
        else:
            high = middle
        if high - low < 1e-11:
            break
    return (low + high) / 2
