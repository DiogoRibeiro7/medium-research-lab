import math
import time

import pytest

from medium_research.synthetic_control import (
    SyntheticControlError,
    fit,
    placebo_test,
    project_to_simplex,
    simplex_weights,
)


def test_projection_is_identity_on_the_simplex() -> None:
    assert project_to_simplex([0.2, 0.3, 0.5]) == pytest.approx([0.2, 0.3, 0.5])


def test_projection_of_known_point() -> None:
    projected = project_to_simplex([2.0, 0.0, 0.0])
    assert projected == pytest.approx([1.0, 0.0, 0.0])
    projected = project_to_simplex([0.5, 0.5, 0.5])
    assert projected == pytest.approx([1 / 3, 1 / 3, 1 / 3])
    assert math.fsum(project_to_simplex([-3.0, 1.7, 0.4, 9.0])) == pytest.approx(1.0)


def test_recovers_exact_convex_combination() -> None:
    donors = {
        "a": [1.0, 2.0, 3.0, 5.0, 8.0, 13.0],
        "b": [2.0, 1.0, 0.0, 1.0, 3.0, 2.0],
        "c": [0.0, 4.0, 1.0, 7.0, 2.0, 6.0],
    }
    truth = {"a": 0.5, "b": 0.3, "c": 0.2}
    treated = [sum(truth[k] * donors[k][t] for k in truth) for t in range(6)]
    result = fit(treated, donors, pre_periods=5)
    for name, weight in truth.items():
        assert result.weights[name] == pytest.approx(weight, abs=1e-6)
    assert result.pre_rmspe == pytest.approx(0.0, abs=1e-6)
    assert result.mean_post_gap == pytest.approx(0.0, abs=1e-6)


def test_post_period_effect_is_the_gap() -> None:
    donors = {"a": [0.0, 1.0, 2.0, 3.0, 4.0], "b": [1.0, 1.0, 1.0, 1.0, 1.0]}
    treated = [0.0, 1.0, 2.0, 3.0 + 0.5, 4.0 + 0.5]
    result = fit(treated, donors, pre_periods=3)
    assert result.weights["a"] == pytest.approx(1.0, abs=1e-8)
    assert result.gaps[3:] == pytest.approx((0.5, 0.5), abs=1e-8)
    assert result.mean_post_gap == pytest.approx(0.5, abs=1e-8)


def test_demeaned_fit_ignores_constant_level_difference() -> None:
    donors = {"a": [0.0, 1.0, 0.0, 1.0, 0.0], "b": [1.0, 0.0, 1.0, 0.0, 1.0]}
    treated = [10.0, 11.0, 10.0, 11.0, 10.2]
    plain = fit(treated, donors, pre_periods=4)
    demeaned = fit(treated, donors, pre_periods=4, demean=True)
    assert plain.pre_rmspe > 5.0
    assert demeaned.pre_rmspe == pytest.approx(0.0, abs=1e-8)
    assert demeaned.weights["a"] == pytest.approx(1.0, abs=1e-8)
    assert demeaned.mean_post_gap == pytest.approx(0.2, abs=1e-8)


def test_placebo_rank_and_p_value() -> None:
    base = [math.sin(0.7 * t) for t in range(12)]
    series = {
        f"d{k}": [value + 0.05 * math.cos(1.3 * t + k) for t, value in enumerate(base)]
        for k in range(5)
    }
    series["treated"] = [value + (1.0 if t >= 8 else 0.0) for t, value in enumerate(base)]
    result = placebo_test("treated", series, pre_periods=8)
    assert result.rmspe_ratio_rank == 1
    assert result.p_value == pytest.approx(1 / 6)
    assert "treated" not in result.treated.weights
    for name, placebo in result.placebos.items():
        assert "treated" not in placebo.weights
        assert name not in placebo.weights


def test_rejects_invalid_inputs() -> None:
    with pytest.raises(SyntheticControlError):
        fit([1.0, 2.0, 3.0], {"a": [1.0, 2.0]}, pre_periods=2)
    with pytest.raises(SyntheticControlError):
        fit([1.0, 2.0, 3.0], {"a": [1.0, 2.0, 3.0]}, pre_periods=3)
    with pytest.raises(SyntheticControlError):
        fit([1.0, float("nan"), 3.0], {"a": [1.0, 2.0, 3.0]}, pre_periods=2)
    with pytest.raises(SyntheticControlError):
        simplex_weights([], [])


def test_solver_is_fast_enough_for_placebo_inference() -> None:
    periods, donors = 36, 24
    paths = {
        f"d{k}": [math.sin(0.1 * (k + 1) * t) + 0.01 * k * t for t in range(periods)]
        for k in range(donors)
    }
    started = time.perf_counter()
    result = fit(paths["d0"], {k: v for k, v in paths.items() if k != "d0"}, pre_periods=30)
    assert time.perf_counter() - started < 5.0
    assert math.fsum(result.weights.values()) == pytest.approx(1.0)


def test_solution_satisfies_optimality_conditions() -> None:
    periods, count = 30, 12
    donors = [
        [math.sin(0.3 * (j + 1) * t + j) + 0.02 * j * t for t in range(periods)]
        for j in range(count)
    ]
    target = [math.cos(0.25 * t) + 0.05 * t for t in range(periods)]
    weights, _ = simplex_weights(target, donors)
    assert math.fsum(weights) == pytest.approx(1.0)
    assert min(weights) >= 0.0
    residual = [
        math.fsum(weights[j] * donors[j][t] for j in range(count)) - target[t]
        for t in range(periods)
    ]
    gradient = [math.fsum(donors[j][t] * residual[t] for t in range(periods)) for j in range(count)]
    support = [j for j in range(count) if weights[j] > 1e-9]
    level = math.fsum(gradient[j] for j in support) / len(support)
    for j in support:
        assert gradient[j] == pytest.approx(level, abs=1e-6)
    for j in range(count):
        if j not in support:
            assert gradient[j] >= level - 1e-6
    for k in range(count):
        vertex = [1.0 if j == k else 0.0 for j in range(count)]
        loss_vertex = math.fsum(
            (math.fsum(vertex[j] * donors[j][t] for j in range(count)) - target[t]) ** 2
            for t in range(periods)
        )
        assert math.fsum(r * r for r in residual) <= loss_vertex + 1e-9
