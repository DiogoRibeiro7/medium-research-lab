"""Known-answer checks for the shared Monte Carlo summaries."""

import math
from dataclasses import asdict

import pytest

from medium_research.statistics import summarize_estimates


def test_known_performance() -> None:
    result = summarize_estimates([0, 2, 4], 2, intervals=[(0, 1), (2, 2), (1, 4)])
    assert result.replications == 3
    assert result.bias == 0
    assert result.empirical_sd == 2
    assert result.rmse == pytest.approx(math.sqrt(8 / 3))
    assert result.mcse_bias == pytest.approx(2 / math.sqrt(3))
    assert result.coverage == pytest.approx(2 / 3)
    assert result.mcse_coverage == pytest.approx(math.sqrt(2 / 27))


def test_constant_bias() -> None:
    result = summarize_estimates([3, 3], 1)
    assert asdict(result) == {
        "replications": 2,
        "bias": 2.0,
        "empirical_sd": 0.0,
        "rmse": 2.0,
        "mcse_bias": 0.0,
        "coverage": None,
        "mcse_coverage": None,
    }


def test_perfect_estimates_and_boundary_coverage() -> None:
    result = summarize_estimates([1, 1], 1, intervals=[(1, 2), (0, 1)])
    assert result.rmse == 0
    assert result.coverage == 1
    assert result.mcse_coverage == 0


@pytest.mark.parametrize("scale", [1e-200, 1e200])
def test_rmse_avoids_unnecessary_underflow_and_overflow(scale: float) -> None:
    result = summarize_estimates([-scale, scale], 0)
    assert result.rmse / scale == pytest.approx(1.0)


@pytest.mark.parametrize("estimates", [[], [1]])
def test_insufficient_replications(estimates: list[float]) -> None:
    with pytest.raises(ValueError, match="At least two"):
        summarize_estimates(estimates, 0)


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf, True])
def test_nonfinite_or_boolean_estimate(value: float) -> None:
    with pytest.raises(ValueError, match="estimate must be a finite number"):
        summarize_estimates([0, value], 0)


def test_sd_is_not_lost_when_truth_is_far_from_estimates() -> None:
    result = summarize_estimates([1, 2], 1e20)
    assert result.empirical_sd == pytest.approx(math.sqrt(0.5))


def test_nonfinite_truth() -> None:
    with pytest.raises(ValueError, match="truth must be a finite number"):
        summarize_estimates([0, 1], math.inf)


def test_unrepresentable_error() -> None:
    with pytest.raises(ValueError, match="error must be a finite number"):
        summarize_estimates([1e308, 1e308], -1e308)


def test_interval_count() -> None:
    with pytest.raises(ValueError, match="One interval"):
        summarize_estimates([0, 1], 0, intervals=[(0, 1)])


def test_reversed_interval() -> None:
    with pytest.raises(ValueError, match="endpoints are reversed"):
        summarize_estimates([0, 1], 0, intervals=[(0, 1), (2, 1)])


def test_nonfinite_interval() -> None:
    with pytest.raises(ValueError, match="upper endpoint must be a finite number"):
        summarize_estimates([0, 1], 0, intervals=[(0, 1), (0, math.nan)])
