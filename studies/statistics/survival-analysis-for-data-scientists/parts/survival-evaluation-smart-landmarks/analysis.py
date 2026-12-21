"""Part 10: evaluating survival predictions, on the Part 9 models and Backblaze's hard drives.

python analysis.py --registry /path/to/data --output /path/to/new-dir

Reuses the cohorts and models of Part 9 (survival-ml-smart-landmarks/analysis.py,
imported, not copied) with a longer follow-up: every hard drive in service on
1 January 2024 (training) and 1 January 2025 (test), followed for 545 days, the
longest the data allow for the 2025 cohort (to 30 June 2026), and scored up to
day 540, by which every drive still followed has a known status. Each model now
predicts a survival curve, not only a ranking:

- Kaplan-Meier with no features, and Kaplan-Meier within each count of the five
  warning attributes (SMART 5, 187, 188, 197, 198), both from the training drives.
- Cox models on age and model, on age, model and the five, and on all features,
  with Breslow baseline hazards from the training drives.
- Gradient-boosted Cox trees and the neural Cox model of Part 9, with Breslow
  baselines on their scores.
- The random survival forest of Part 9, with each leaf's Nelson-Aalen curve.

The predictions are scored on held-out 2024 drives and on the 2025 cohort with
Harrell's and Uno's concordance, the cumulative/dynamic time-dependent AUC, the
Brier score with inverse probability of censoring weights, its integral and the
index of prediction accuracy, calibration at 365 days (by decile of predicted
risk, observed over expected, slope) and net benefit for a replacement rule at
365 days. Every number goes to results.json.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import numpy.typing as npt

Array = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]

HERE = Path(__file__).resolve().parent
PART9_PATH = HERE.parent / "survival-ml-smart-landmarks" / "analysis.py"
HORIZON = 545
EVALUATION_END = 540  # status at the end is known for every drive followed to day 545
TIMES = (90, 180, 365, EVALUATION_END)
GRID = np.array(sorted({*range(0, EVALUATION_END + 1, 15), *TIMES}), dtype=float)
CALIBRATION_TIME = 365
DECILES = 10
THRESHOLDS = (0.005, 0.01, 0.015, 0.02, 0.03, 0.04, 0.05, 0.075, 0.1, 0.15, 0.2, 0.3)
BOOTSTRAP = 200


def load_part9() -> ModuleType:
    spec = importlib.util.spec_from_file_location("survival_part9", PART9_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(PART9_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["survival_part9"] = module
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------- survival curves


def step_at(times: Array, values: Array, at: Array, before: float = 1.0) -> Array:
    """Right-continuous step function through (times, values), equal to `before` earlier."""
    index = np.searchsorted(times, at, side="right") - 1
    return np.where(index >= 0, values[np.maximum(index, 0)], before)


def kaplan_meier(time: Array, event: Array) -> tuple[Array, Array]:
    """Distinct event times and the Kaplan-Meier survival just after each."""
    order = np.argsort(time, kind="stable")
    t, e = time[order], event[order]
    unique, start = np.unique(t, return_index=True)
    at_risk = len(t) - start
    deaths = np.add.reduceat(e, start)
    keep = deaths > 0
    survival = np.cumprod(1.0 - deaths[keep] / at_risk[keep])
    return unique[keep], survival


def km_on_grid(time: Array, event: Array, grid: Array = GRID) -> Array:
    times, survival = kaplan_meier(time, event)
    return step_at(times, survival, grid)


@dataclass
class Censoring:
    """Kaplan-Meier of the censoring times (failures count as censored), for IPCW."""

    times: Array
    survival: Array

    @classmethod
    def fit(cls, time: Array, event: Array) -> Censoring:
        times, survival = kaplan_meier(time, 1.0 - event)
        return cls(times, survival)

    def at(self, t: Array) -> Array:
        return step_at(self.times, self.survival, t)

    def before(self, t: Array) -> Array:
        """Left limit G(t-), used for the weight of a failure at t."""
        index = np.searchsorted(self.times, t, side="left") - 1
        return np.where(index >= 0, self.survival[np.maximum(index, 0)], 1.0)


def breslow_curve(
    time: Array, event: Array, score: Array, shift: float, grid: Array = GRID
) -> Array:
    """Breslow cumulative baseline hazard on the grid, for exp(score - shift)."""
    order = np.argsort(time, kind="stable")
    t, e = time[order], event[order]
    w = np.exp(score[order] - shift)
    suffix = np.cumsum(w[::-1])[::-1]
    unique, start = np.unique(t, return_index=True)
    deaths = np.add.reduceat(e, start)
    increments = deaths / suffix[start]
    return step_at(unique, np.cumsum(increments), grid, before=0.0)


@dataclass
class Prediction:
    """A model's survival curves on the grid and its risk scores for ranking."""

    survival: Array  # drives by grid points
    score: Array  # higher is riskier, same order at every time

    def risk_at(self, t: float) -> Array:
        j = int(np.searchsorted(GRID, t))
        if GRID[j] != t:
            raise ValueError(f"{t} is not on the grid")
        return 1.0 - self.survival[:, j]


def cox_like(
    score_fit: Array, time: Array, event: Array, scores: Sequence[Array]
) -> list[Prediction]:
    shift = float(score_fit.max())
    baseline = breslow_curve(time, event, score_fit, shift)
    out = []
    for s in scores:
        survival = np.exp(-np.outer(np.exp(s - shift), baseline))
        out.append(Prediction(survival, s))
    return out


def km_by_group(
    group_fit: Array, time: Array, event: Array, groups: Sequence[Array]
) -> list[Prediction]:
    keys = np.unique(group_fit)
    curves = np.vstack([km_on_grid(time[group_fit == g], event[group_fit == g]) for g in keys])
    out = []
    for group in groups:
        index = np.clip(np.searchsorted(keys, group), 0, len(keys) - 1)
        survival = curves[index]
        out.append(Prediction(survival, 1.0 - survival[:, -1]))
    return out


# ---------------------------------------------------------------- forest with leaf curves


def node_curves(
    node: IntArray, time: Array, event: Array, n_nodes: int, grid: Array = GRID
) -> Array:
    """Nelson-Aalen cumulative hazard of every node on the grid (nodes by grid points)."""
    span = HORIZON + 1
    key = node * span + time.astype(np.int64)
    order = np.argsort(key, kind="stable")
    sorted_key = key[order]
    unique, start = np.unique(sorted_key, return_index=True)
    group_node = unique // span
    node_end = np.searchsorted(sorted_key, (np.arange(n_nodes) + 1) * span, side="left")
    at_risk = node_end[group_node] - start
    deaths = np.add.reduceat(event[order], start)
    cumulative = np.cumsum(deaths / at_risk)
    first_group = np.searchsorted(unique, np.arange(n_nodes) * span, side="left")
    offset = np.where(first_group > 0, cumulative[np.maximum(first_group - 1, 0)], 0.0)
    out = np.zeros((n_nodes, len(grid)))
    for j, g in enumerate(grid):
        last = np.searchsorted(unique, np.arange(n_nodes) * span + int(g), side="right") - 1
        has = last >= first_group
        out[:, j] = np.where(has, cumulative[np.maximum(last, 0)] - offset, 0.0)
    return out


def leaves(tree: Any, binned: IntArray) -> IntArray:
    node = np.zeros(binned.shape[1], dtype=np.int64)
    while True:
        internal = tree.feature[node] >= 0
        if not internal.any():
            return node
        rows = np.nonzero(internal)[0]
        current = node[rows]
        go_left = binned[tree.feature[current], rows] <= tree.threshold[current]
        node[rows] = np.where(go_left, tree.left[current], tree.right[current])


@dataclass
class CurveForest:
    trees: list[Any]
    curves: list[Array]

    def predict(self, binned: IntArray) -> Prediction:
        total = np.zeros((binned.shape[1], len(GRID)))
        for tree, curve in zip(self.trees, self.curves, strict=True):
            total += curve[leaves(tree, binned)]
        hazard = total / len(self.trees)
        return Prediction(np.exp(-hazard), hazard[:, -1])


def fit_curve_forest(
    part9: ModuleType,
    binned: IntArray,
    n_bins: int,
    time: Array,
    event: Array,
    n_trees: int = 100,
    sample: int = 60_000,
    max_depth: int = 14,
    min_leaf_events: float = 3.0,
) -> CurveForest:
    """Part 9's forest, grown the same way, keeping each tree's sample to estimate leaf curves."""
    rng = np.random.default_rng(part9.SEED)
    p = binned.shape[0]
    mtry = max(1, round(math.sqrt(p)))
    trees, curves = [], []
    for _ in range(n_trees):
        rows = rng.choice(binned.shape[1], size=min(sample, binned.shape[1]), replace=False)
        sub = np.ascontiguousarray(binned[:, rows])
        tree = part9.survival_tree(
            sub, n_bins, time[rows], event[rows], rng, max_depth, min_leaf_events, mtry, HORIZON
        )
        trees.append(tree)
        curves.append(node_curves(leaves(tree, sub), time[rows], event[rows], len(tree.feature)))
    return CurveForest(trees, curves)


# ---------------------------------------------------------------- metrics


def uno_c(time: Array, event: Array, score: Array, tau: float, censoring: Censoring) -> float:
    """Uno's concordance truncated at tau: Harrell's pairs weighted by 1/G(t_i-)^2."""
    events = np.nonzero((event > 0) & (time < tau))[0]
    t_event = time[events]
    r_event = score[events]
    weight = 1.0 / censoring.before(t_event) ** 2
    concordant = np.zeros(len(events))
    comparable = np.zeros(len(events))
    for value in np.unique(time):
        later = t_event < value
        if not later.any():
            continue
        bucket = np.sort(score[time == value])
        below = np.searchsorted(bucket, r_event[later], side="left")
        upto = np.searchsorted(bucket, r_event[later], side="right")
        concordant[later] += below + 0.5 * (upto - below)
        comparable[later] += len(bucket)
    return float((weight * concordant).sum() / (weight * comparable).sum())


def auc_at(time: Array, event: Array, risk: Array, t: float, censoring: Censoring) -> float:
    """Cumulative/dynamic AUC: failures by t (weighted 1/G(T-)) against drives still running."""
    cases = np.nonzero((time <= t) & (event > 0))[0]
    controls = np.sort(risk[time > t])
    weight = 1.0 / censoring.before(time[cases])
    below = np.searchsorted(controls, risk[cases], side="left")
    upto = np.searchsorted(controls, risk[cases], side="right")
    wins = below + 0.5 * (upto - below)
    return float((weight * wins).sum() / (weight.sum() * len(controls)))


def brier_terms(
    time: Array, event: Array, survival_t: Array, t: float, censoring: Censoring
) -> Array:
    """Per-drive contributions to the IPCW Brier score at t (Graf et al.), averaging to it."""
    failed = (time <= t) & (event > 0)
    alive = time > t
    out = np.zeros(len(time))
    out[failed] = survival_t[failed] ** 2 / censoring.before(time[failed])
    out[alive] = (1.0 - survival_t[alive]) ** 2 / float(censoring.at(np.array([t]))[0])
    return out


def integrated_brier_terms(
    time: Array, event: Array, survival: Array, censoring: Censoring
) -> Array:
    """Per-drive integral of the Brier contributions over the grid (trapezoid), over its span."""
    terms = np.column_stack(
        [brier_terms(time, event, survival[:, j], float(g), censoring) for j, g in enumerate(GRID)]
    )
    widths = np.diff(GRID)
    area = ((terms[:, 1:] + terms[:, :-1]) / 2.0 * widths).sum(axis=1)
    return np.asarray(area / (GRID[-1] - GRID[0]), dtype=float)


def observed_risk(time: Array, event: Array, t: float) -> float:
    times, survival = kaplan_meier(time, event)
    return float(1.0 - step_at(times, survival, np.array([t]))[0])


def calibration(time: Array, event: Array, risk: Array, t: float) -> dict[str, Any]:
    """Observed (Kaplan-Meier) against mean predicted risk at t, overall and by decile."""
    order = np.argsort(risk, kind="stable")
    groups = np.array_split(order, DECILES)
    deciles = [
        {
            "predicted": float(risk[g].mean()),
            "observed": observed_risk(time[g], event[g], t),
            "drives": len(g),
        }
        for g in groups
    ]
    observed = observed_risk(time, event, t)
    expected = float(risk.mean())
    return {
        "observed": observed,
        "expected": expected,
        "observed_over_expected": observed / expected,
        "deciles": deciles,
    }


def calibration_slope(part9: ModuleType, time: Array, event: Array, risk: Array, t: float) -> float:
    """Cox regression of the outcome, truncated at t, on the complementary log-log of the
    predicted risk: 1 means the spread of the predictions is right, below 1 too wide, above 1
    too narrow."""
    clipped = np.clip(risk, 1e-9, 1 - 1e-9)
    cloglog = np.log(-np.log(1.0 - clipped))
    truncated_event = np.where(time <= t, event, 0.0)
    truncated_time = np.minimum(time, t)
    x = (cloglog - cloglog.mean())[:, None]
    return float(part9.fit_cox(x, truncated_time, truncated_event, ridge=0.0)[0])


def net_benefit(time: Array, event: Array, risk: Array, t: float) -> list[dict[str, float]]:
    """Net benefit of replacing every drive whose predicted risk by t is at least the threshold,
    with Kaplan-Meier risks among the replaced drives (Vickers et al. 2008)."""
    n = len(time)
    out = []
    for p in THRESHOLDS:
        chosen = risk >= p
        share = float(chosen.mean())
        if share == 0:
            out.append({"threshold": p, "share_replaced": 0.0, "net_benefit": 0.0})
            continue
        f = observed_risk(time[chosen], event[chosen], t)
        out.append(
            {
                "threshold": p,
                "share_replaced": share,
                "net_benefit": f * share - (1 - f) * share * p / (1 - p),
                "replaced": int(chosen.sum()),
                "of": n,
            }
        )
    return out


def score_model(
    part9: ModuleType,
    prediction: Prediction,
    time: Array,
    event: Array,
    censoring: Censoring,
    null_ibs: Array,
    null_brier: Mapping[int, Array],
    ranking: bool = True,
) -> tuple[dict[str, Any], Array]:
    ibs_terms = integrated_brier_terms(time, event, prediction.survival, censoring)
    risk365 = prediction.risk_at(CALIBRATION_TIME)
    out: dict[str, Any] = {
        "integrated_brier": float(ibs_terms.mean()),
        "ipa_integrated": float(1.0 - ibs_terms.mean() / null_ibs.mean()),
        "brier": {},
        "ipa": {},
        "auc": {},
        "calibration_365": calibration(time, event, risk365, CALIBRATION_TIME),
    }
    for t in TIMES:
        j = int(np.searchsorted(GRID, t))
        b = brier_terms(time, event, prediction.survival[:, j], float(t), censoring)
        out["brier"][str(t)] = float(b.mean())
        out["ipa"][str(t)] = float(1.0 - b.mean() / null_brier[t].mean())
    if ranking:
        out["harrell_c"] = float(part9.harrell_c(time, event, prediction.score))
        out["uno_c_540"] = uno_c(time, event, prediction.score, EVALUATION_END, censoring)
        out["uno_c_365"] = uno_c(time, event, prediction.score, CALIBRATION_TIME, censoring)
        for t in TIMES:
            out["auc"][str(t)] = auc_at(time, event, prediction.risk_at(t), t, censoring)
        out["calibration_slope_365"] = calibration_slope(
            part9, time, event, risk365, CALIBRATION_TIME
        )
    return out, ibs_terms


def oracle_factor(survival: Array, target: float) -> float:
    """Factor k on every cumulative hazard that makes the mean predicted risk at 365 days equal
    the observed risk: an oracle, since the observed risk is only known afterwards."""
    j = int(np.searchsorted(GRID, CALIBRATION_TIME))
    hazard = -np.log(np.clip(survival[:, j], 1e-300, 1.0))
    low, high = 1e-3, 1e3
    for _ in range(200):
        mid = math.sqrt(low * high)
        if float(np.mean(1.0 - np.exp(-mid * hazard))) < target:
            low = mid
        else:
            high = mid
    return math.sqrt(low * high)


def recalibrated(prediction: Prediction, factor: float) -> Prediction:
    hazard = -np.log(np.clip(prediction.survival, 1e-300, 1.0))
    return Prediction(np.exp(-factor * hazard), prediction.score)


# ---------------------------------------------------------------- analysis


def analyse(part9: ModuleType, train: Any, test: Any) -> dict[str, Any]:
    design = part9.make_design(train.rows)
    x_all = part9.features(train.rows, design)
    x_test = part9.features(test.rows, design)
    rng = np.random.default_rng(part9.SEED)
    valid = np.less(rng.random(x_all.shape[0]), part9.VALIDATION_SHARE)
    fit = np.logical_not(valid)
    t_all, e_all = train.time, train.event
    x_fit, t_fit, e_fit = x_all[fit], t_all[fit], e_all[fit]
    x_val, t_val, e_val = x_all[valid], t_all[valid], e_all[valid]
    t_test, e_test = test.time, test.event
    standard = part9.Standardiser.fit(x_fit)
    z_fit, z_val, z_test = standard(x_fit), standard(x_val), standard(x_test)
    bins = part9.Bins.fit(x_fit)
    n_bins = bins.size()
    b_fit, b_val, b_test = bins.apply(x_fit), bins.apply(x_val), bins.apply(x_test)

    model_cols = design.groups["drive model"]
    base_cols = [0, *model_cols]
    warning_cols = [3 + part9.LOG_ATTRIBUTES.index(a) for a in part9.WARNING_ATTRIBUTES]
    warn_all = part9.warning_count(train.rows)
    warn_fit, warn_val = warn_all[fit], warn_all[valid]
    warn_test = part9.warning_count(test.rows)

    predictions: dict[str, tuple[Prediction, Prediction]] = {}
    details: dict[str, Any] = {}
    null = km_on_grid(t_fit, e_fit)
    predictions["Kaplan-Meier, no features"] = (
        Prediction(np.tile(null, (len(t_val), 1)), np.zeros(len(t_val))),
        Prediction(np.tile(null, (len(t_test), 1)), np.zeros(len(t_test))),
    )
    val_km, test_km = km_by_group(warn_fit, t_fit, e_fit, (warn_val, warn_test))
    predictions["Kaplan-Meier by warning count"] = (val_km, test_km)

    for name, cols in (
        ("Cox: age and model", base_cols),
        ("Cox: age, model and the five", [*base_cols, *warning_cols]),
        ("Cox: all features", list(range(len(design.names)))),
    ):
        beta = part9.fit_cox(z_fit[:, cols], t_fit, e_fit)
        v, t = cox_like(
            z_fit[:, cols] @ beta, t_fit, e_fit, (z_val[:, cols] @ beta, z_test[:, cols] @ beta)
        )
        predictions[name] = (v, t)

    booster, boost_info = part9.fit_booster(b_fit, n_bins, t_fit, e_fit, b_val, t_val, e_val)
    v, t = cox_like(
        booster.predict(b_fit), t_fit, e_fit, (booster.predict(b_val), booster.predict(b_test))
    )
    predictions["Gradient-boosted Cox trees"] = (v, t)
    details["boosting"] = {k: boost_info[k] for k in ("rounds_kept", "rounds_fitted")}

    forest = fit_curve_forest(part9, b_fit, n_bins, t_fit, e_fit)
    predictions["Random survival forest"] = (forest.predict(b_val), forest.predict(b_test))

    network, net_info = part9.fit_network(z_fit, t_fit, e_fit, z_val, t_val, e_val)
    v, t = cox_like(
        network.predict(z_fit), t_fit, e_fit, (network.predict(z_val), network.predict(z_test))
    )
    predictions["Neural Cox model"] = (v, t)
    details["network"] = {k: net_info[k] for k in ("best_epoch", "epochs_run")}

    results: dict[str, Any] = {"validation_2024": {}, "test_2025": {}}
    ibs_terms: dict[str, Array] = {}
    for label, time, event, index in (
        ("validation_2024", t_val, e_val, 0),
        ("test_2025", t_test, e_test, 1),
    ):
        censoring = Censoring.fit(time, event)
        null_prediction = predictions["Kaplan-Meier, no features"][index]
        null_ibs = integrated_brier_terms(time, event, null_prediction.survival, censoring)
        null_brier = {
            t: brier_terms(
                time,
                event,
                null_prediction.survival[:, int(np.searchsorted(GRID, t))],
                float(t),
                censoring,
            )
            for t in TIMES
        }
        for name, pair in predictions.items():
            scored, terms = score_model(
                part9,
                pair[index],
                time,
                event,
                censoring,
                null_ibs,
                null_brier,
                ranking=name != "Kaplan-Meier, no features",
            )
            results[label][name] = scored
            if label == "test_2025":
                ibs_terms[name] = terms
        results[label]["_cohort"] = {
            "drives": len(time),
            "failures": int(event.sum()),
            "censored_before_horizon": int(((event == 0) & (time < HORIZON)).sum()),
            "observed_risk": {str(t): observed_risk(time, event, t) for t in TIMES},
            "censoring_survival": {
                str(t): float(censoring.at(np.array([float(t)]))[0]) for t in TIMES
            },
        }

    censoring = Censoring.fit(t_test, e_test)
    target = observed_risk(t_test, e_test, CALIBRATION_TIME)
    null_test_prediction = predictions["Kaplan-Meier, no features"][1]
    null_terms = integrated_brier_terms(t_test, e_test, null_test_prediction.survival, censoring)
    j365 = int(np.searchsorted(GRID, CALIBRATION_TIME))
    null_365 = brier_terms(
        t_test, e_test, null_test_prediction.survival[:, j365], float(CALIBRATION_TIME), censoring
    )
    oracle: dict[str, Any] = {}
    for name, pair in predictions.items():
        factor = oracle_factor(pair[1].survival, target)
        adjusted = recalibrated(pair[1], factor)
        terms = integrated_brier_terms(t_test, e_test, adjusted.survival, censoring)
        b365 = brier_terms(
            t_test, e_test, adjusted.survival[:, j365], float(CALIBRATION_TIME), censoring
        )
        oracle[name] = {
            "hazard_factor": factor,
            "integrated_brier": float(terms.mean()),
            "ipa_integrated_against_original_null": float(1.0 - terms.mean() / null_terms.mean()),
            "ipa_365_against_original_null": float(1.0 - b365.mean() / null_365.mean()),
        }
    curve_models = (
        "Kaplan-Meier by warning count",
        "Cox: all features",
        "Gradient-boosted Cox trees",
        "Random survival forest",
        "Neural Cox model",
    )
    auc_curves = {
        name: [
            [
                float(g),
                auc_at(t_test, e_test, predictions[name][1].risk_at(float(g)), float(g), censoring),
            ]
            for g in GRID[2:]
        ]
        for name in curve_models
    }
    null_test = predictions["Kaplan-Meier, no features"][1]
    ipa_curves: dict[str, list[list[float]]] = {}
    for name in curve_models:
        rows = []
        for j, g in enumerate(GRID[1:], start=1):
            b = brier_terms(
                t_test, e_test, predictions[name][1].survival[:, j], float(g), censoring
            )
            b0 = brier_terms(t_test, e_test, null_test.survival[:, j], float(g), censoring)
            rows.append([float(g), float(1.0 - b.mean() / b0.mean())])
        ipa_curves[name] = rows
    benefit = {
        name: net_benefit(
            t_test, e_test, predictions[name][1].risk_at(CALIBRATION_TIME), CALIBRATION_TIME
        )
        for name in predictions
        if name != "Kaplan-Meier, no features"
    }
    f_all = observed_risk(t_test, e_test, CALIBRATION_TIME)
    benefit["Replace every drive"] = [
        {"threshold": p, "share_replaced": 1.0, "net_benefit": f_all - (1 - f_all) * p / (1 - p)}
        for p in THRESHOLDS
    ]

    rng_boot = np.random.default_rng(part9.SEED)
    n = len(t_test)
    reference = "Cox: all features"
    draws: dict[str, list[float]] = {name: [] for name in ibs_terms}
    for _ in range(BOOTSTRAP):
        rows_b = rng_boot.integers(0, n, n)
        null_mean = ibs_terms["Kaplan-Meier, no features"][rows_b].mean()
        for name, terms in ibs_terms.items():
            draws[name].append(1.0 - terms[rows_b].mean() / null_mean)
    bootstrap = {
        name: {
            "ipa_interval_95": [float(q) for q in np.percentile(values, [2.5, 97.5])],
            "difference_from_reference_interval_95": [
                float(q)
                for q in np.percentile(np.array(values) - np.array(draws[reference]), [2.5, 97.5])
            ],
        }
        for name, values in draws.items()
    }

    return {
        "horizon_days": HORIZON,
        "grid_days": [float(g) for g in GRID],
        "times": list(TIMES),
        "split": {
            "fit_drives": int(fit.sum()),
            "fit_failures": int(e_fit.sum()),
            "validation_drives": int(valid.sum()),
            "validation_failures": int(e_val.sum()),
            "test_drives": n,
            "test_failures": int(e_test.sum()),
        },
        "cohorts": {"2024": train.counts, "2025": test.counts},
        "scores": results,
        "auc_curves_test_2025": auc_curves,
        "ipa_curves_test_2025": ipa_curves,
        "net_benefit_365_test_2025": benefit,
        "bootstrap_ipa_test_2025": {
            "reference": reference,
            "resamples": BOOTSTRAP,
            "models": bootstrap,
        },
        "oracle_recalibration_test_2025": oracle,
        "details": details,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    part9 = load_part9()
    inputs = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
    files = inputs["files"]

    def verify(entry: Mapping[str, str]) -> Path:
        return Path(part9.verified(args.registry, entry))

    life = part9.read_lifetimes(
        verify(entry) for name, entry in sorted(files.items()) if name.startswith("lifetimes_")
    )
    cohorts = [
        part9.build_cohort(
            part9.read_landmark(verify(files[f"landmark_{day[:4]}"])), life, day, HORIZON
        )
        for day in part9.LANDMARKS
    ]
    results = analyse(part9, *cohorts)
    results["inputs"] = {
        "registry_commit": inputs["registry_commit"],
        "datasets": inputs["datasets"],
        "files": [entry["path"] for entry in files.values()],
        "part9_code": "../survival-ml-smart-landmarks/analysis.py",
    }
    args.output.mkdir(parents=False, exist_ok=False)
    (args.output / "results.json").write_text(
        json.dumps(results, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
