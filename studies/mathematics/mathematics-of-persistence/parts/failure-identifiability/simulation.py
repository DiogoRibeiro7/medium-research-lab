"""Synthetic observational equivalence, landmark trials and unrestricted histories."""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from random import Random
from statistics import NormalDist

from models import EquivalentModels, Mechanism

MECHANISMS: tuple[Mechanism, ...] = ("attempt_age", "fixed_propensity")


def _integer(value: int, name: str, lower: int, upper: int) -> None:
    """Reject invalid or excessive experiment sizes, including booleans."""
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError(f"{name} must be an integer in [{lower}, {upper}]")


def _grid(values: tuple[int, ...], name: str, maximum: int) -> None:
    """Require a nonempty, ordered grid of distinct positive integers."""
    if not isinstance(values, tuple) or not values:
        raise ValueError(f"{name} must be a nonempty tuple")
    for value in values:
        _integer(value, name, 1, maximum)
    if values != tuple(sorted(set(values))):
        raise ValueError(f"{name} must be strictly increasing")


@dataclass(frozen=True)
class Config:
    """Prespecified, bounded synthetic design; all attempt counts are dimensionless."""

    b: int
    trajectories: int
    horizons: tuple[int, ...]
    landmarks: tuple[int, ...]
    followups: tuple[int, ...]
    primary_landmark: int
    primary_followup: int
    history_attempts: int
    power_sizes: tuple[int, ...]
    power_replications: int
    confidence: float

    def __post_init__(self) -> None:
        """Validate all inputs before running any experiment."""
        _integer(self.b, "b", 1, 1000)
        _integer(self.trajectories, "trajectories", 100, 100_000)
        _grid(self.horizons, "horizons", 500)
        _grid(self.landmarks, "landmarks", 200)
        _grid(self.followups, "followups", 200)
        _integer(self.primary_landmark, "primary_landmark", 1, 200)
        _integer(self.primary_followup, "primary_followup", 1, 200)
        if self.primary_landmark not in self.landmarks:
            raise ValueError("primary landmark must be in landmarks")
        if self.primary_followup not in self.followups:
            raise ValueError("primary followup must be in followups")
        _integer(self.history_attempts, "history_attempts", 1, 100)
        _grid(self.power_sizes, "power_sizes", 1000)
        _integer(self.power_replications, "power_replications", 10, 5000)
        if type(self.confidence) not in (int, float) or not 0.8 <= self.confidence <= 0.999:
            raise ValueError("confidence must be in [0.8, 0.999]")
        if self.power_replications * sum(self.power_sizes) > 5_000_000:
            raise ValueError("Power experiment exceeds the bounded simulation budget")
        effort = self.trajectories * (
            self.horizons[-1]
            + sum(n + self.followups[-1] for n in self.landmarks)
            + self.history_attempts
        )
        if effort > 250_000_000:
            raise ValueError("Trajectory experiment exceeds the bounded simulation budget")


def load_config(path: Path) -> Config:
    """Load the exact experiment configuration schema."""
    raw: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or set(raw) != {field.name for field in fields(Config)}:
        raise ValueError("Invalid experiment configuration keys")
    for key in ("horizons", "landmarks", "followups", "power_sizes"):
        if not isinstance(raw[key], list):
            raise ValueError(f"{key} must be an array")
    return Config(
        b=raw["b"],
        trajectories=raw["trajectories"],
        horizons=tuple(raw["horizons"]),
        landmarks=tuple(raw["landmarks"]),
        followups=tuple(raw["followups"]),
        primary_landmark=raw["primary_landmark"],
        primary_followup=raw["primary_followup"],
        history_attempts=raw["history_attempts"],
        power_sizes=tuple(raw["power_sizes"]),
        power_replications=raw["power_replications"],
        confidence=raw["confidence"],
    )


@dataclass(frozen=True)
class Risk:
    """Binomial endpoint summary with a pointwise Wilson interval."""

    total: int
    successes: int
    censored: int
    estimate: float
    standard_error: float
    lower: float
    upper: float


def binomial_risk(successes: int, total: int, confidence: float) -> Risk:
    """Estimate a probability, preserving nonzero interval width at boundaries."""
    if type(total) is not int or type(successes) is not int or not 0 <= successes <= total:
        raise ValueError("Invalid binomial counts")
    if total < 1 or not 0 < confidence < 1:
        raise ValueError("Invalid total or confidence")
    z = NormalDist().inv_cdf((1 + confidence) / 2)
    p = successes / total
    se = math.sqrt(p * (1 - p) / total)
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    margin = z * math.sqrt(se * se + z * z / (4 * total**2)) / denominator
    return Risk(
        total, successes, total - successes, p, se,
        0.0 if successes == 0 else max(0.0, center - margin),
        1.0 if successes == total else min(1.0, center + margin),
    )


def age_hazards(b: int, age: int, horizon: int) -> tuple[float, ...]:
    """Return deterministic attempt-age probabilities from the current age."""
    return tuple(1 / (b + age + k) for k in range(1, horizon + 1))


def draw_age(hazards: Sequence[float], rng: Random) -> int:
    """Simulate independent Bernoulli attempts; zero denotes right-censoring."""
    uniform = rng.random
    for attempt, hazard in enumerate(hazards, start=1):
        if uniform() < hazard:
            return attempt
    return 0


def draw_geometric(propensity: float, horizon: int, rng: Random) -> int:
    """Draw first success conditional on one fixed propensity using inversion."""
    if propensity <= 0:
        return 0
    if propensity >= 1:
        return 1
    log_tail = math.log1p(-rng.random())
    log_failure = math.log1p(-propensity)
    if log_tail <= horizon * log_failure:
        return 0
    return min(horizon, 1 + int(log_tail / log_failure))


def _event_count(counts: Sequence[int], horizon: int) -> int:
    """Count first successes through a horizon, excluding the censoring bucket."""
    return sum(counts[1:horizon + 1])


@dataclass(frozen=True)
class Observation:
    """A first-success comparison with the common exact observational law."""

    mechanism: Mechanism
    horizon: int
    enrolled: int
    successes: int
    censored: int
    theoretical_success: float
    simulated_success: float
    monte_carlo_se: float
    lower: float
    upper: float


def observations(config: Config, seed: int) -> list[Observation]:
    """Generate independent observational cohorts with distinct mechanisms."""
    model = EquivalentModels(config.b)
    horizon = config.horizons[-1]
    hazards = age_hazards(config.b, 0, horizon)
    rows: list[Observation] = []
    for mechanism in MECHANISMS:
        rng = Random(f"{seed}:observation:{mechanism}")
        counts = [0] * (horizon + 1)
        for _ in range(config.trajectories):
            if mechanism == "attempt_age":
                outcome = draw_age(hazards, rng)
            else:
                propensity = rng.betavariate(1, config.b)
                outcome = draw_geometric(propensity, horizon, rng)
            counts[outcome] += 1
        for n in config.horizons:
            risk = binomial_risk(_event_count(counts, n), config.trajectories, config.confidence)
            rows.append(Observation(
                mechanism, n, risk.total, risk.successes, risk.censored,
                float(model.cumulative_success(n)), risk.estimate, risk.standard_error,
                risk.lower, risk.upper,
            ))
    return rows


@dataclass(frozen=True)
class Intervention:
    """Randomized landmark trial endpoint and conditional risk-difference estimand."""

    mechanism: Mechanism
    landmark: int
    followup: int
    enrolled: int
    pre_landmark_successes: int
    eligible: int
    control_n: int
    reset_n: int
    control_successes: int
    reset_successes: int
    control_censored: int
    reset_censored: int
    theoretical_eligibility: float
    theoretical_control: float
    theoretical_reset: float
    theoretical_difference: float
    simulated_control: float
    simulated_reset: float
    simulated_difference: float
    difference_se: float
    difference_lower: float
    difference_upper: float


def interventions(config: Config, seed: int) -> list[Intervention]:
    """Enroll separate cohorts, condition on failure and randomize eligible people.

    In the latent model the original propensity is retained through follow-up.
    Selection on baseline failure induces the Beta(1,b+n) posterior without
    redrawing from the unselected population or giving treatment a new P.
    """
    model = EquivalentModels(config.b)
    horizon = config.followups[-1]
    reset_hazards = age_hazards(config.b, 0, horizon)
    rows: list[Intervention] = []
    for mechanism in MECHANISMS:
        for n in config.landmarks:
            rng = Random(f"{seed}:landmark:{mechanism}:{n}")
            baseline = age_hazards(config.b, 0, n)
            control_hazards = age_hazards(config.b, n, horizon)
            counts = [[0] * (horizon + 1) for _ in range(2)]
            for _ in range(config.trajectories):
                propensity = None
                if mechanism == "attempt_age":
                    before = draw_age(baseline, rng)
                else:
                    propensity = rng.betavariate(1, config.b)
                    before = draw_geometric(propensity, n, rng)
                if before != 0:
                    continue
                # Assignment occurs only after eligibility is observed.
                arm = rng.randrange(2)
                if propensity is None:
                    after = draw_age(reset_hazards if arm else control_hazards, rng)
                else:
                    after = draw_geometric(propensity, horizon, rng)
                counts[arm][after] += 1
            control_n, reset_n = (sum(group) for group in counts)
            eligible = control_n + reset_n
            if min(control_n, reset_n) == 0:
                raise ValueError("Empty randomized arm; increase enrollment")
            for m in config.followups:
                control = binomial_risk(_event_count(counts[0], m), control_n, config.confidence)
                reset = binomial_risk(_event_count(counts[1], m), reset_n, config.confidence)
                difference = reset.estimate - control.estimate
                # Newcombe's Wilson-score combination for independent arm proportions.
                lower = difference - math.hypot(
                    reset.estimate - reset.lower, control.upper - control.estimate
                )
                upper = difference + math.hypot(
                    reset.upper - reset.estimate, control.estimate - control.lower
                )
                rows.append(Intervention(
                    mechanism, n, m, config.trajectories, config.trajectories - eligible,
                    eligible, control_n, reset_n, control.successes, reset.successes,
                    control.censored, reset.censored, float(model.survival(n)),
                    float(model.intervention_success(n, m, mechanism, reset=False)),
                    float(model.intervention_success(n, m, mechanism, reset=True)),
                    float(model.reset_risk_difference(n, m, mechanism)),
                    control.estimate, reset.estimate, difference,
                    math.hypot(control.standard_error, reset.standard_error),
                    max(-1.0, lower), min(1.0, upper),
                ))
    return rows


@dataclass(frozen=True)
class History:
    """Next-outcome prediction conditional on an unrestricted outcome history."""

    mechanism: Mechanism
    past_successes: int
    past_failures: int
    group_n: int
    next_successes: int
    theoretical_next_success: float
    simulated_next_success: float | None
    lower: float | None
    upper: float | None


def histories(config: Config, seed: int) -> list[History]:
    """Extend A past success explicitly and retain every outcome in both models."""
    model = EquivalentModels(config.b)
    n = config.history_attempts
    hazards = age_hazards(config.b, 0, n + 1)
    rows: list[History] = []
    for mechanism in MECHANISMS:
        rng = Random(f"{seed}:unrestricted:{mechanism}")
        totals = [0] * (n + 1)
        events = [0] * (n + 1)
        for _ in range(config.trajectories):
            probabilities = hazards
            if mechanism == "fixed_propensity":
                propensity = rng.betavariate(1, config.b)
                probabilities = (propensity,) * (n + 1)
            successes = sum(rng.random() < p for p in probabilities[:-1])
            totals[successes] += 1
            events[successes] += int(rng.random() < probabilities[-1])
        for s in range(n + 1):
            risk = binomial_risk(events[s], totals[s], config.confidence) if totals[s] else None
            rows.append(History(
                mechanism, s, n - s, totals[s], events[s],
                float(model.unrestricted_predictive_hazard(s, n - s, mechanism)),
                risk.estimate if risk else None,
                risk.lower if risk else None, risk.upper if risk else None,
            ))
    return rows
