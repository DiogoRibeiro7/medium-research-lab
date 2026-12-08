"""Tests for synthetic difference-in-differences."""

import math
from random import Random

import pytest

from medium_research.synthetic_control import SyntheticControlError
from medium_research.synthetic_did import fit, noise_level, placebo


def _panel(
    effect: float, *, units: int = 12, pre: int = 20, post: int = 8, seed: int = 7
) -> tuple[list[float], dict[str, list[float]]]:
    """A factor panel: unit level, common trend, unit loading on a common shock, small noise."""
    rng = Random(seed)
    periods = pre + post
    trend = [0.5 * t for t in range(periods)]
    shock = [math.sin(t / 3.0) * 4.0 for t in range(periods)]
    donors: dict[str, list[float]] = {}
    loadings = [0.5 + rng.random() for _ in range(units)]
    for j in range(units):
        level = 100.0 + 10.0 * rng.random()
        donors[f"d{j}"] = [
            level + trend[t] + loadings[j] * shock[t] + rng.gauss(0.0, 0.2) for t in range(periods)
        ]
    target_loading = 0.5 * (loadings[0] + loadings[1])
    treated = [
        130.0
        + trend[t]
        + target_loading * shock[t]
        + rng.gauss(0.0, 0.2)
        + (effect if t >= pre else 0.0)
        for t in range(periods)
    ]
    return treated, donors


def test_recovers_additive_effect() -> None:
    treated, donors = _panel(5.0)
    result = fit(treated, donors, 20)
    assert result.tau == pytest.approx(5.0, abs=0.4)
    assert sum(result.unit_weights.values()) == pytest.approx(1.0)
    assert min(result.unit_weights.values()) >= 0.0
    assert sum(result.time_weights) == pytest.approx(1.0)
    assert min(result.time_weights) >= 0.0
    assert len(result.gaps) == 28
    post_mean = sum(result.gaps[20:]) / 8
    assert post_mean == pytest.approx(result.tau)


def test_no_effect_gives_small_tau_and_placebo_rank() -> None:
    treated, donors = _panel(0.0, seed=11)
    result = fit(treated, donors, 20)
    assert abs(result.tau) < 0.6
    summary = placebo(result, donors, 20)
    assert set(summary.estimates) == set(donors)
    assert summary.standard_error > 0
    assert 1 <= summary.rank <= len(donors) + 1
    assert 0 < summary.p_value <= 1


def test_large_effect_ranks_first() -> None:
    treated, donors = _panel(20.0, seed=3)
    result = fit(treated, donors, 20)
    summary = placebo(result, donors, 20)
    assert summary.rank == 1


def test_level_difference_is_absorbed() -> None:
    treated, donors = _panel(0.0, seed=5)
    shifted = [value + 500.0 for value in treated]
    a = fit(treated, donors, 20)
    b = fit(shifted, donors, 20)
    assert b.tau == pytest.approx(a.tau, abs=1e-6)


def test_post_period_subset() -> None:
    treated, donors = _panel(3.0)
    result = fit(treated, donors, 20, post_periods=[20, 21, 22])
    assert result.post_periods == (20, 21, 22)
    assert result.tau == pytest.approx(sum(result.gaps[20:23]) / 3)


def test_noise_level() -> None:
    assert noise_level([[0.0, 1.0, 2.0], [0.0, 1.0, 2.0]], 3) == pytest.approx(0.0)
    with pytest.raises(SyntheticControlError):
        noise_level([[1.0, 2.0]], 2)


@pytest.mark.parametrize(
    ("pre", "post"),
    [(1, None), (28, None), (20, [5]), (20, [])],
)
def test_invalid_windows(pre: int, post: list[int] | None) -> None:
    treated, donors = _panel(0.0)
    with pytest.raises(SyntheticControlError):
        fit(treated, donors, pre, post)


def test_invalid_panels() -> None:
    treated, donors = _panel(0.0)
    with pytest.raises(SyntheticControlError):
        fit(treated, {"d0": donors["d0"]}, 20)
    with pytest.raises(SyntheticControlError):
        fit(treated, {"a": donors["d0"], "b": donors["d1"][:-1]}, 20)
    with pytest.raises(SyntheticControlError):
        fit([*treated[:-1], math.nan], donors, 20)
    result = fit(treated, donors, 20)
    with pytest.raises(SyntheticControlError):
        placebo(result, {"a": donors["d0"], "b": donors["d1"]}, 20)
