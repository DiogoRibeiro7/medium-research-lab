"""Power analysis for randomized landmark trials under the two mechanisms."""

from __future__ import annotations

import math
from dataclasses import dataclass
from random import Random
from statistics import NormalDist

from models import EquivalentModels, Mechanism
from simulation import MECHANISMS, Config, binomial_risk

NORMAL = NormalDist()
MAX_PER_ARM = 1_000_000


def approximate_power(p_control: float, p_reset: float, per_arm: int, alpha: float) -> float:
    """Approximate power of a two-sided pooled two-proportion score test.

    The rejection threshold uses the pooled probability under the alternative;
    the sampling variance uses the separate arm probabilities. This is a
    normal approximation for planning, not the exact finite-sample power.
    """
    if not 0 < p_control < 1 or not 0 < p_reset < 1:
        raise ValueError("Both probabilities must be strictly between zero and one")
    if type(per_arm) is not int or per_arm < 1 or not 0 < alpha < 1:
        raise ValueError("Invalid sample size or significance level")
    if p_control == p_reset:
        return alpha
    mean = (p_control + p_reset) / 2
    critical = NORMAL.inv_cdf(1 - alpha / 2) * math.sqrt(2 * mean * (1 - mean) / per_arm)
    sd = math.sqrt(
        (p_control * (1 - p_control) + p_reset * (1 - p_reset)) / per_arm
    )
    difference = abs(p_reset - p_control)
    return NORMAL.cdf((-critical - difference) / sd) + NORMAL.cdf(
        (difference - critical) / sd
    )


def required_per_arm(
    p_control: float, p_reset: float, alpha: float, target: float
) -> int | None:
    """Find the smallest size meeting the approximate power target within the cap.

    A true null cannot be detected with power exceeding alpha; return None
    rather than an artificial sample size. The cap bounds numerical search.
    """
    if not 0 < alpha < target < 1:
        raise ValueError("Target power must exceed alpha and be below one")
    if approximate_power(p_control, p_reset, MAX_PER_ARM, alpha) < target:
        return None
    low, high = 1, MAX_PER_ARM
    while low < high:
        middle = (low + high) // 2
        if approximate_power(p_control, p_reset, middle, alpha) >= target:
            high = middle
        else:
            low = middle + 1
    return low


def pooled_reject(control: int, reset: int, per_arm: int, alpha: float) -> bool:
    """Apply the two-sided pooled score test to two equal-size binomial arms."""
    if type(per_arm) is not int or per_arm < 1 or not 0 < alpha < 1:
        raise ValueError("Invalid sample size or significance level")
    for value in (control, reset):
        if type(value) is not int or not 0 <= value <= per_arm:
            raise ValueError("Invalid success count")
    pooled = (control + reset) / (2 * per_arm)
    if pooled in (0.0, 1.0):
        # Both arms have identical degenerate outcomes.
        return False
    se = math.sqrt(2 * pooled * (1 - pooled) / per_arm)
    z = abs(reset - control) / (per_arm * se)
    return z > NORMAL.inv_cdf(1 - alpha / 2)


@dataclass(frozen=True)
class Requirement:
    """Approximate eligible sample size and corresponding expected enrollment."""

    mechanism: Mechanism
    landmark: int
    followup: int
    alpha: float
    target_power: float
    control_risk: float
    reset_risk: float
    risk_difference: float
    eligibility: float
    per_arm: int | None
    total_eligible: int | None
    expected_enrollment: int | None
    status: str


def sample_requirements(config: Config) -> list[Requirement]:
    """Evaluate every landmark/follow-up cell at 80% and 90% target power."""
    model = EquivalentModels(config.b)
    alpha = 1 - config.confidence
    rows: list[Requirement] = []
    for mechanism in MECHANISMS:
        for n in config.landmarks:
            eligibility = float(model.survival(n))
            for m in config.followups:
                p0 = float(model.intervention_success(n, m, mechanism, reset=False))
                p1 = float(model.intervention_success(n, m, mechanism, reset=True))
                for target in (0.8, 0.9):
                    size = required_per_arm(p0, p1, alpha, target)
                    total = 2 * size if size is not None else None
                    enrollment = math.ceil(total / eligibility) if total is not None else None
                    status = (
                        "null_effect" if p0 == p1
                        else "beyond_search_cap" if size is None
                        else "approximate"
                    )
                    rows.append(Requirement(
                        mechanism, n, m, alpha, target, p0, p1, p1 - p0,
                        eligibility, size, total, enrollment, status,
                    ))
    return rows


@dataclass(frozen=True)
class PowerPoint:
    """Monte Carlo rejection frequency compared with approximate trial power."""

    mechanism: Mechanism
    landmark: int
    followup: int
    per_arm: int
    alpha: float
    control_risk: float
    reset_risk: float
    replications: int
    rejections: int
    approximate_rejection_probability: float
    simulated_rejection_probability: float
    monte_carlo_se: float
    lower: float
    upper: float


def power_curve(config: Config, seed: int) -> list[PowerPoint]:
    """Simulate equal-size randomized trials at the primary landmark.

    Each eligible individual's marginal endpoint is Bernoulli with its arm's
    integrated conditional risk. Independent binomial arm counts are therefore
    sufficient for the power simulation; no individual propensity is redrawn
    between attempts. For the zero-effect model this estimates type-I error.
    """
    model = EquivalentModels(config.b)
    n, m = config.primary_landmark, config.primary_followup
    alpha = 1 - config.confidence
    rows: list[PowerPoint] = []
    for mechanism in MECHANISMS:
        p0 = float(model.intervention_success(n, m, mechanism, reset=False))
        p1 = float(model.intervention_success(n, m, mechanism, reset=True))
        for size in config.power_sizes:
            rng = Random(f"{seed}:power:{mechanism}:{size}")
            rejections = 0
            for _ in range(config.power_replications):
                control = sum(rng.random() < p0 for _ in range(size))
                reset = sum(rng.random() < p1 for _ in range(size))
                rejections += int(pooled_reject(control, reset, size, alpha))
            result = binomial_risk(rejections, config.power_replications, config.confidence)
            rows.append(PowerPoint(
                mechanism, n, m, size, alpha, p0, p1, result.total, result.successes,
                approximate_power(p0, p1, size, alpha), result.estimate,
                result.standard_error, result.lower, result.upper,
            ))
    return rows
