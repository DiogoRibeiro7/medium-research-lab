"""Survival Part 10 (evaluating survival predictions) on synthetic inputs."""

import importlib.util
import itertools
import math
import sys
from pathlib import Path
from typing import Any

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("scipy.optimize")

PART = (
    Path(__file__).resolve().parents[1]
    / "studies/statistics/survival-analysis-for-data-scientists/parts"
    / "survival-evaluation-smart-landmarks"
)
_spec = importlib.util.spec_from_file_location("survival_part10", PART / "analysis.py")
assert _spec is not None and _spec.loader is not None
M: Any = importlib.util.module_from_spec(_spec)
sys.modules["survival_part10"] = M
_spec.loader.exec_module(M)
P9: Any = M.load_part9()


def simulate(n: int, seed: int = 1, censor: bool = True) -> tuple[Any, Any, Any, Any]:
    """Exponential failures with a known rate, uniform censoring, daily times up to the horizon."""
    rng = np.random.default_rng(seed)
    x = rng.normal(size=n)
    rate = 0.001 * np.exp(0.9 * x)
    failure = rng.exponential(1 / rate)
    stop = rng.uniform(100, 900, n) if censor else np.full(n, 1e9)
    time = np.floor(np.minimum(np.minimum(failure, stop), float(M.HORIZON)))
    event = ((failure <= stop) & (failure <= M.HORIZON)).astype(float)
    return x, rate, time, event


def test_kaplan_meier_and_censoring_weights() -> None:
    time = np.array([1.0, 2, 2, 3, 4, 5])
    event = np.array([1.0, 1, 0, 1, 0, 1])
    times, survival = M.kaplan_meier(time, event)
    assert times.tolist() == [1.0, 2.0, 3.0, 5.0]
    assert survival.tolist() == pytest.approx([5 / 6, 5 / 6 * 4 / 5, 5 / 6 * 4 / 5 * 2 / 3, 0.0])
    censoring = M.Censoring.fit(time, event)  # reverse Kaplan-Meier: 5 at risk at time 2
    assert censoring.at(np.array([2.0]))[0] == pytest.approx(4 / 5)
    assert censoring.before(np.array([2.0]))[0] == pytest.approx(1.0)
    assert censoring.before(np.array([3.0]))[0] == pytest.approx(4 / 5)
    assert censoring.at(np.array([4.0]))[0] == pytest.approx(4 / 5 * 1 / 2)


def test_breslow_with_zero_scores_is_nelson_aalen() -> None:
    _, _, time, event = simulate(400, seed=3)
    baseline = M.breslow_curve(time, event, np.zeros(len(time)), 0.0)
    for j, g in enumerate(M.GRID):
        expected = sum(
            event[time == t].sum() / (time >= t).sum() for t in np.unique(time) if t <= g
        )
        assert baseline[j] == pytest.approx(expected)
    curves = M.node_curves(np.zeros(len(time), dtype=np.int64), time, event, 2)
    assert curves[0] == pytest.approx(baseline)
    assert curves[1] == pytest.approx(np.zeros(len(M.GRID)))


def test_uno_equals_harrell_without_censoring_and_auc_against_brute_force() -> None:
    _, _, time, event = simulate(300, seed=4, censor=False)
    rng = np.random.default_rng(9)
    score = np.round(rng.normal(size=300), 1)
    censoring = M.Censoring.fit(time, event)
    assert M.uno_c(time, event, score, M.HORIZON + 1, censoring) == pytest.approx(
        P9.harrell_c(time, event, score)
    )
    _, _, time, event = simulate(200, seed=5)
    censoring = M.Censoring.fit(time, event)
    t = 365.0
    wins = total = 0.0
    for i, j in itertools.product(range(200), repeat=2):
        if time[i] <= t and event[i] and time[j] > t:
            w = 1 / censoring.before(np.array([time[i]]))[0]
            total += w
            wins += w * (1.0 if score[i] > score[j] else 0.5 if score[i] == score[j] else 0.0)
    assert M.auc_at(time, event, score[:200], t, censoring) == pytest.approx(wins / total)


def test_brier_without_censoring_is_the_plain_mean_square() -> None:
    _, rate, time, event = simulate(500, seed=6, censor=False)
    censoring = M.Censoring.fit(time, event)
    survival = np.exp(-rate * 365.0)
    terms = M.brier_terms(time, event, survival, 365.0, censoring)
    alive = (time > 365).astype(float)
    assert terms.mean() == pytest.approx(np.mean((alive - survival) ** 2))


def test_true_model_is_accurate_and_calibrated() -> None:
    _, rate, time, event = simulate(20000, seed=7)
    censoring = M.Censoring.fit(time, event)
    true = M.Prediction(np.exp(-np.outer(rate, M.GRID)), rate)
    null = M.Prediction(np.tile(M.km_on_grid(time, event), (len(time), 1)), np.zeros(len(time)))
    null_ibs = M.integrated_brier_terms(time, event, null.survival, censoring)
    null_brier = {
        t: M.brier_terms(
            time, event, null.survival[:, int(np.searchsorted(M.GRID, t))], float(t), censoring
        )
        for t in M.TIMES
    }
    scored, _ = M.score_model(P9, true, time, event, censoring, null_ibs, null_brier)
    assert scored["ipa_integrated"] > 0.02
    assert scored["calibration_365"]["observed_over_expected"] == pytest.approx(1.0, abs=0.05)
    assert scored["calibration_slope_365"] == pytest.approx(1.0, abs=0.1)
    assert scored["auc"]["365"] > 0.65
    doubled = M.Prediction(np.exp(-np.outer(2 * rate, M.GRID)), rate)
    worse, _ = M.score_model(P9, doubled, time, event, censoring, null_ibs, null_brier)
    assert worse["calibration_365"]["observed_over_expected"] < 0.75
    assert worse["auc"]["365"] == pytest.approx(scored["auc"]["365"])
    assert worse["integrated_brier"] > scored["integrated_brier"]


def test_net_benefit_extremes() -> None:
    _, rate, time, event = simulate(5000, seed=8)
    risk = 1 - np.exp(-rate * 365.0)
    rows = M.net_benefit(time, event, risk, 365.0)
    assert [r["threshold"] for r in rows] == list(M.THRESHOLDS)
    assert rows[0]["share_replaced"] >= rows[-1]["share_replaced"]
    everyone = M.net_benefit(time, event, np.ones(len(time)), 365.0)[0]
    f = M.observed_risk(time, event, 365.0)
    p = M.THRESHOLDS[0]
    assert everyone["net_benefit"] == pytest.approx(f - (1 - f) * p / (1 - p))
    nobody = M.net_benefit(time, event, np.zeros(len(time)), 365.0)[0]
    assert nobody["net_benefit"] == 0.0
    assert math.isclose(nobody["share_replaced"], 0.0)
