"""Summarise estimator performance over independent Monte Carlo replications."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import fmean, stdev


@dataclass(frozen=True, slots=True)
class MonteCarloSummary:
    """Estimator performance; coverage and its MCSE are proportions."""

    replications: int
    bias: float
    empirical_sd: float
    rmse: float
    mcse_bias: float
    coverage: float | None
    mcse_coverage: float | None


def _finite(value: float, name: str) -> float:
    """Refuse non-numeric, Boolean, missing and non-finite observations."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"{name} must be a finite number")
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must be a finite number")
    return result


def summarize_estimates(
    estimates: Sequence[float],
    truth: float,
    *,
    intervals: Sequence[tuple[float, float]] | None = None,
) -> MonteCarloSummary:
    """Evaluate estimates against a known scalar target.

    At least two independent replications are required. Empirical SD uses
    the sample denominator n-1; RMSE uses n. If supplied, intervals must
    be paired with estimates in the same order, with inclusive endpoints.
    MCSEs quantify simulation error, not the uncertainty of a single estimate.
    Missing or failed replications must be handled explicitly by the caller.
    """
    n = len(estimates)
    if n < 2:
        raise ValueError("At least two replications are required")
    target = _finite(truth, "truth")
    values = [_finite(value, "estimate") for value in estimates]
    errors = [_finite(value - target, "error") for value in values]

    # Scale before squaring to avoid avoidable overflow or underflow in RMSE.
    scale = max(abs(error) for error in errors)
    bias = 0.0 if scale == 0 else scale * fmean(error / scale for error in errors)
    rmse = 0.0 if scale == 0 else scale * math.sqrt(fmean((error / scale) ** 2 for error in errors))
    try:
        empirical_sd = _finite(stdev(values), "empirical SD")
    except OverflowError as exc:
        raise ValueError("Empirical SD exceeds the float range") from exc

    coverage = None
    mcse_coverage = None
    if intervals is not None:
        if len(intervals) != n:
            raise ValueError("One interval is required per replication")
        covered = 0
        for interval in intervals:
            if len(interval) != 2:
                raise ValueError("An interval must have two endpoints")
            lower = _finite(interval[0], "lower endpoint")
            upper = _finite(interval[1], "upper endpoint")
            if lower > upper:
                raise ValueError("Interval endpoints are reversed")
            covered += int(lower <= target <= upper)
        coverage = covered / n
        mcse_coverage = math.sqrt(coverage * (1.0 - coverage) / n)

    return MonteCarloSummary(
        replications=n,
        bias=bias,
        empirical_sd=empirical_sd,
        rmse=rmse,
        mcse_bias=empirical_sd / math.sqrt(n),
        coverage=coverage,
        mcse_coverage=mcse_coverage,
    )
