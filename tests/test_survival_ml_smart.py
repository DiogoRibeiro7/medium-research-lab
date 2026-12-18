"""Survival Part 9 (survival machine learning, Backblaze SMART landmarks) on synthetic inputs."""

import itertools
import math
import runpy
from pathlib import Path
from typing import Any

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("scipy.optimize")

PART = (
    Path(__file__).resolve().parents[1]
    / "studies/statistics/survival-analysis-for-data-scientists/parts"
    / "survival-ml-smart-landmarks"
)
M: dict[str, Any] = runpy.run_path(str(PART / "analysis.py"))


def row(
    serial: str, model: str = "M1", capacity: int = 12_000_000_000_000, **smart: int
) -> dict[str, str]:
    out = {
        "serial_number": serial,
        "model": model,
        "capacity_bytes": str(capacity),
        "failure": "0",
        "datacenter": "phx1",
        "cluster_id": "0",
        "vault_id": "1",
        "pod_id": "1",
    }
    for a in (
        1,
        3,
        4,
        5,
        7,
        9,
        10,
        12,
        183,
        184,
        187,
        188,
        189,
        190,
        191,
        192,
        193,
        194,
        195,
        196,
        197,
        198,
        199,
        200,
        240,
        241,
        242,
    ):
        out[f"smart_{a}_raw"] = str(smart[f"s{a}"]) if f"s{a}" in smart else ""
    return out


def simulate(n: int, seed: int = 1) -> tuple[Any, Any, Any]:
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, 3))
    hazard = 0.002 * np.exp(0.8 * x[:, 0] + 1.2 * (x[:, 1] > 1.0))
    failure = rng.exponential(1 / hazard)
    censor = rng.uniform(100, 600, n)
    time = np.floor(np.minimum(np.minimum(failure, censor), 365.0))
    event = ((failure <= censor) & (failure <= 365.0)).astype(float)
    return x, time, event


def test_cohort_events_and_censoring() -> None:
    rows = [
        row("A", s9=1000),  # fails on day 10
        row("B", s9=1000),  # fails after the horizon: censored at 365
        row("C", s9=1000),  # retired on day 100
        row("D", s9=1000),  # failure flag before the landmark: dropped
        row("E", capacity=250_000_000_000, s9=1000),  # boot SSD: dropped
        {**row("F", s9=1000), "failure": "1"},  # failed that day: dropped
        row("G"),  # no power-on hours: dropped
    ]
    life = {
        "A": ("2024-01-11", "2024-01-11"),
        "B": ("2025-03-01", "2025-03-01"),
        "C": ("", "2024-04-10"),
        "D": ("2023-12-01", "2024-06-01"),
        "E": ("", "2026-06-30"),
        "F": ("2024-01-01", "2024-01-01"),
        "G": ("", "2026-06-30"),
    }
    cohort = M["build_cohort"](rows, life, "2024-01-01")
    assert [r["serial_number"] for r in cohort.rows] == ["A", "B", "C"]
    assert cohort.time.tolist() == [10.0, 365.0, 100.0]
    assert cohort.event.tolist() == [1.0, 0.0, 0.0]
    assert cohort.counts["failure_flag_before_landmark"] == 1
    assert cohort.counts["solid_state_or_small"] == 1
    assert cohort.counts["failed_on_landmark"] == 1
    assert cohort.counts["no_power_on_hours"] == 1
    assert cohort.counts["censored_before_horizon"] == 1


def test_features_dummies_and_missing_values() -> None:
    train = [row(f"a{i}", "BIG", s9=8766, s5=0) for i in range(1200)]
    train += [row(f"b{i}", "SMALL", s9=8766) for i in range(1000)]
    train += [row("c", "RARE", s9=8766)]
    design = M["make_design"](train)
    assert design.reference_model == "BIG"
    assert design.models == ["SMALL"]
    x = M["features"]([row("t1", "BIG", s9=17532, s5=7), row("t2", "NEW", s9=0)], design)
    names = design.names
    assert x[0, names.index("age (years)")] == pytest.approx(2.0)
    assert x[0, names.index("SMART 5: reallocated sectors")] == pytest.approx(math.log1p(7))
    assert x[1, names.index("SMART 5: reallocated sectors")] == 0.0
    assert x[0, names.index("model: other")] == 0.0
    assert x[1, names.index("model: other")] == 1.0
    assert x[0, names.index("model: SMALL")] == 0.0


def test_partial_likelihood_gradient_matches_finite_differences() -> None:
    rng = np.random.default_rng(3)
    time = rng.integers(0, 20, 60).astype(float)
    event = (rng.random(60) < 0.5).astype(float)
    score = rng.normal(size=60)
    sets = M["RiskSets"](time, event)
    loglik, gradient, hessian = sets.terms(score)
    for i in (0, 7, 31):
        step = np.zeros(60)
        step[i] = 1e-6
        numeric = (sets.terms(score + step)[0] - sets.terms(score - step)[0]) / 2e-6
        assert gradient[i] == pytest.approx(numeric, rel=1e-5, abs=1e-8)
        second = (sets.terms(score + step)[1][i] - sets.terms(score - step)[1][i]) / 2e-6
        assert hessian[i] == pytest.approx(-second, rel=1e-4, abs=1e-8)
    brute = 0.0
    for i in np.nonzero(event)[0]:
        brute += score[i] - math.log(np.exp(score[time >= time[i]]).sum())
    assert loglik == pytest.approx(brute)


def test_cox_recovers_coefficient_and_concordance() -> None:
    x, time, event = simulate(6000)
    beta = M["fit_cox"](x[:, :1], time, event, ridge=0.0)
    assert beta[0] == pytest.approx(0.8, abs=0.1)
    assert M["harrell_c"](time, event, x[:, 0]) > 0.6


def test_harrell_c_against_brute_force() -> None:
    rng = np.random.default_rng(5)
    time = rng.integers(0, 10, 80).astype(float)
    event = (rng.random(80) < 0.4).astype(float)
    risk = np.round(rng.normal(size=80), 1)
    concordant = comparable = 0.0
    for i, j in itertools.permutations(range(80), 2):
        if event[i] and time[i] < time[j]:
            comparable += 1
            concordant += 1.0 if risk[i] > risk[j] else 0.5 if risk[i] == risk[j] else 0.0
    assert M["harrell_c"](time, event, risk) == pytest.approx(concordant / comparable)
    assert M["harrell_c"](time, event, -time) > M["harrell_c"](time, event, time)
    assert M["harrell_c"](time, event, np.zeros(80)) == pytest.approx(0.5)


def test_nelson_aalen_by_node_against_brute_force() -> None:
    rng = np.random.default_rng(7)
    node = rng.integers(0, 3, 50)
    time = rng.integers(0, 12, 50).astype(float)
    event = (rng.random(50) < 0.5).astype(float)
    row_h, node_h = M["nelson_aalen_by_node"](node, time, event, 4, 365)
    for k in range(3):
        mask = node == k
        for i in np.nonzero(mask)[0]:
            expected = sum(
                event[mask & (time == t)].sum() / (mask & (time >= t)).sum()
                for t in np.unique(time[mask])
                if t <= time[i]
            )
            assert row_h[i] == pytest.approx(expected)
        assert node_h[k] == pytest.approx(row_h[mask].max())
    assert node_h[3] == 0.0


def test_trees_and_network_learn_a_threshold_effect() -> None:
    x, time, event = simulate(8000)
    xv, tv, ev = simulate(4000, seed=2)
    bins = M["Bins"].fit(x, max_bins=16)
    b, bv = bins.apply(x), bins.apply(xv)
    booster, info = M["fit_booster"](b, bins.size(), time, event, bv, tv, ev, rounds=60, rate=0.2)
    c_boost = M["harrell_c"](tv, ev, booster.predict(bv))
    forest, _ = M["fit_forest"](b, bins.size(), time, event, n_trees=10, sample=4000, max_depth=4)
    c_forest = M["harrell_c"](tv, ev, forest.predict(bv))
    c_linear = M["harrell_c"](tv, ev, xv[:, 0])
    assert info["rounds_kept"] >= 1
    assert c_boost > c_linear + 0.02
    assert c_forest > c_linear + 0.02
    standard = M["Standardiser"].fit(x)
    net, net_info = M["fit_network"](
        standard(x), time, event, standard(xv), tv, ev, hidden=(8,), epochs=150, rate=1e-2
    )
    assert net_info["best_epoch"] > 1
    assert M["harrell_c"](tv, ev, net.predict(standard(xv))) > c_linear


def test_capture_counts_the_riskiest_drives() -> None:
    event = np.array([1.0, 0, 0, 1, 0, 0, 0, 0, 0, 1])
    risk = np.array([9.0, 1, 2, 8, 3, 4, 5, 6, 7, 0])
    top = M["capture"](event, risk, shares=(0.2, 0.5))
    assert top[0]["failures"] == 2.0
    assert top[0]["share_of_failures"] == pytest.approx(2 / 3)
    assert top[1]["failure_rate"] == pytest.approx(0.4)
