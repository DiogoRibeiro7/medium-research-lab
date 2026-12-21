"""Part 9: survival machine learning, on the SMART readings of Backblaze's hard drives.

python analysis.py --registry /path/to/data --output /path/to/new-dir

Reads two registry datasets pinned in inputs.json:

- backblaze-smart-landmarks-2026-12-17: every drive in Backblaze's data centres
  on 1 January 2024 and on 1 January 2025, with its model, capacity, data centre
  and 27 raw SMART attributes.
- backblaze-drive-stats-lifetimes-2026-12-14: one row per drive with its first
  day with failure = 1 and the last day it was seen.

Each landmark day starts a cohort of hard drives followed for 365 days: failure
is the event, and a drive that leaves without failing (retired, migrated) or is
still running after a year is censored. Models are trained on the 2024 cohort,
with a fifth of its drives held out for early stopping, and tested on the 2025
cohort: Backblaze's rule of thumb (any of SMART 5, 187, 188, 197, 198 above
zero), Cox models with and without SMART, gradient-boosted Cox trees, a random
survival forest and a neural Cox model. Every model is written here with numpy
and scipy. Results: Harrell's concordance, the share of failures among the
drives ranked riskiest, and permutation importance. Every number goes to
results.json.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import itertools
import json
import math
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
from scipy import optimize

Array = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]

HERE = Path(__file__).resolve().parent
LANDMARKS = ("2024-01-01", "2025-01-01")
HORIZON = 365
MIN_CAPACITY = 2_000_000_000_000  # below this the rows are solid-state boot drives
MIN_MODEL_DRIVES = 1000
HOURS_PER_YEAR = 8766.0
WARNING_ATTRIBUTES = (5, 187, 188, 197, 198)
LOG_ATTRIBUTES = (
    5,
    187,
    188,
    197,
    198,
    199,
    183,
    184,
    189,
    10,
    12,
    4,
    192,
    193,
    1,
    7,
    3,
    240,
    241,
    242,
)
ATTRIBUTE_NAMES = {
    1: "read error rate",
    3: "spin-up time",
    4: "start/stop count",
    5: "reallocated sectors",
    7: "seek error rate",
    9: "power-on hours",
    10: "spin retries",
    12: "power cycles",
    183: "runtime bad blocks",
    184: "end-to-end errors",
    187: "reported uncorrectable",
    188: "command timeouts",
    189: "high fly writes",
    192: "power-off retracts",
    193: "load cycles",
    194: "temperature",
    197: "pending sectors",
    198: "offline uncorrectable",
    199: "interface CRC errors",
    240: "head flying hours",
    241: "LBAs written",
    242: "LBAs read",
}
SEED = 20261217
VALIDATION_SHARE = 0.2
TOP_SHARES = (0.001, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def verified(root: Path, entry: Mapping[str, str]) -> Path:
    """Path of a pinned registry file, refused if its bytes differ from the pin."""
    path = root / entry["path"]
    if not path.is_file():
        raise FileNotFoundError(f"Missing pinned input: {entry['path']}")
    if sha256(path) != entry["sha256"]:
        raise ValueError(f"Digest mismatch: {entry['path']}")
    return path


# ---------------------------------------------------------------- reading


def read_lifetimes(paths: Iterable[Path]) -> dict[str, tuple[str, str]]:
    """Serial number to (first day with failure = 1, last day seen)."""
    out: dict[str, tuple[str, str]] = {}
    for path in paths:
        with path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                out[row["serial_number"]] = (row["failure_date"], row["last_date"])
    return out


def read_landmark(path: Path) -> list[dict[str, str]]:
    text = gzip.decompress(path.read_bytes()).decode("utf-8")
    return list(csv.DictReader(io.StringIO(text)))


@dataclass
class Cohort:
    landmark: str
    rows: list[dict[str, str]]
    time: Array
    event: Array
    counts: dict[str, int]


def build_cohort(
    rows: Sequence[dict[str, str]],
    life: Mapping[str, tuple[str, str]],
    landmark: str,
    horizon: int = HORIZON,
) -> Cohort:
    """Hard drives running on the landmark day, followed for `horizon` days (Part 10 uses a
    longer follow-up than the 365 days of this part)."""
    day = date.fromisoformat(landmark)
    kept: list[dict[str, str]] = []
    times: list[float] = []
    events: list[float] = []
    counts: Counter[str] = Counter()
    for row in rows:
        counts["rows"] += 1
        if row["failure"] == "1":
            counts["failed_on_landmark"] += 1
            continue
        capacity = int(row["capacity_bytes"]) if row["capacity_bytes"] else 0
        if capacity < MIN_CAPACITY:
            counts["solid_state_or_small"] += 1
            continue
        if not row["smart_9_raw"]:
            counts["no_power_on_hours"] += 1
            continue
        failure, last = life[row["serial_number"]]
        if failure and date.fromisoformat(failure) <= day:
            counts["failure_flag_before_landmark"] += 1
            continue
        if failure and (date.fromisoformat(failure) - day).days <= horizon:
            times.append(float((date.fromisoformat(failure) - day).days))
            events.append(1.0)
        else:
            times.append(float(min((date.fromisoformat(last) - day).days, horizon)))
            events.append(0.0)
        kept.append(row)
    time = np.array(times)
    event = np.array(events)
    counts["drives"] = len(kept)
    counts["failures"] = int(event.sum())
    counts["censored_before_horizon"] = int(((event == 0) & (time < horizon)).sum())
    return Cohort(landmark, kept, time, event, dict(counts))


# ---------------------------------------------------------------- features


def raw(row: Mapping[str, str], attribute: int) -> float | None:
    text = row[f"smart_{attribute}_raw"]
    return float(text) if text else None


@dataclass
class Design:
    names: list[str]
    groups: dict[str, list[int]]
    models: list[str]
    reference_model: str
    datacenters: list[str]


def make_design(train: Sequence[dict[str, str]]) -> Design:
    """Feature names from the training cohort: numeric features, then model and site dummies."""
    model_counts = Counter(row["model"] for row in train)
    models = sorted(m for m, n in model_counts.items() if n >= MIN_MODEL_DRIVES)
    reference_model = max(models, key=lambda m: (model_counts[m], m))
    models = [m for m in models if m != reference_model]
    site_counts = Counter(row["datacenter"] for row in train)
    reference_site = max(site_counts, key=lambda s: (site_counts[s], s))
    datacenters = sorted(s for s in site_counts if s != reference_site)
    names = ["age (years)", "capacity (TB)", "SMART 194: temperature"]
    names += [f"SMART {a}: {ATTRIBUTE_NAMES[a]}" for a in LOG_ATTRIBUTES]
    numeric = len(names)
    names += [f"model: {m}" for m in models] + ["model: other"]
    names += [f"datacenter: {s or 'not given'}" for s in datacenters]
    groups: dict[str, list[int]] = {name: [i] for i, name in enumerate(names[:numeric])}
    groups["drive model"] = list(range(numeric, numeric + len(models) + 1))
    groups["data centre"] = list(range(numeric + len(models) + 1, len(names)))
    return Design(names, groups, models, reference_model, datacenters)


def features(rows: Sequence[dict[str, str]], design: Design) -> Array:
    model_index = {m: i for i, m in enumerate(design.models)}
    site_index = {s: i for i, s in enumerate(design.datacenters)}
    numeric = 3 + len(LOG_ATTRIBUTES)
    x = np.zeros((len(rows), len(design.names)))
    for r, row in enumerate(rows):
        hours = raw(row, 9) or 0.0
        x[r, 0] = hours / HOURS_PER_YEAR
        x[r, 1] = int(row["capacity_bytes"]) / 1e12
        x[r, 2] = raw(row, 194) or 0.0
        for j, attribute in enumerate(LOG_ATTRIBUTES):
            value = raw(row, attribute)
            x[r, 3 + j] = math.log1p(value) if value is not None and value > 0 else 0.0
        model = row["model"]
        if model in model_index:
            x[r, numeric + model_index[model]] = 1.0
        elif model != design.reference_model:
            x[r, numeric + len(design.models)] = 1.0
        site = row["datacenter"]
        if site in site_index:
            x[r, numeric + len(design.models) + 1 + site_index[site]] = 1.0
    return x


def warning_count(rows: Sequence[dict[str, str]]) -> Array:
    return np.array(
        [sum(1 for a in WARNING_ATTRIBUTES if (raw(row, a) or 0.0) > 0) for row in rows],
        dtype=float,
    )


# ---------------------------------------------------------------- Cox partial likelihood


class RiskSets:
    """Sort order and tie groups for the Breslow partial likelihood."""

    def __init__(self, time: Array, event: Array) -> None:
        self.order = np.argsort(time, kind="stable")
        sorted_time = time[self.order]
        self.first = np.searchsorted(sorted_time, sorted_time, side="left")
        self.last = np.searchsorted(sorted_time, sorted_time, side="right") - 1
        self.event = event[self.order]
        self.events = float(event.sum())

    def terms(self, score: Array) -> tuple[float, Array, Array]:
        """Log partial likelihood, its gradient and minus the diagonal of its Hessian."""
        f = score[self.order]
        shift = f.max()
        w = np.exp(f - shift)
        suffix = np.cumsum(w[::-1])[::-1]
        s = suffix[self.first]
        loglik = float(np.sum(self.event * (f - shift - np.log(s))))
        a = np.cumsum(self.event / s)[self.last]
        b = np.cumsum(self.event / s**2)[self.last]
        gradient = self.event - w * a
        hessian = w * a - w**2 * b
        out_g = np.empty_like(gradient)
        out_h = np.empty_like(hessian)
        out_g[self.order] = gradient
        out_h[self.order] = hessian
        return loglik, out_g, out_h


def breslow_at(time: Array, event: Array, score: Array, horizon: float) -> float:
    """Breslow cumulative baseline hazard at the horizon, for exp(score)."""
    sets = RiskSets(time, event)
    f = score[sets.order]
    w = np.exp(f)
    suffix = np.cumsum(w[::-1])[::-1]
    s = suffix[sets.first]
    keep = (sets.event > 0) & (time[sets.order] <= horizon)
    return float(np.sum(1.0 / s[keep]))


@dataclass
class Standardiser:
    mean: Array
    scale: Array

    @classmethod
    def fit(cls, x: Array) -> Standardiser:
        scale = x.std(axis=0)
        scale[scale == 0] = 1.0
        return cls(x.mean(axis=0), scale)

    def __call__(self, x: Array) -> Array:
        return (x - self.mean) / self.scale


def fit_cox(x: Array, time: Array, event: Array, ridge: float = 1e-4) -> Array:
    """Ridge-penalised Cox coefficients (Breslow ties) by L-BFGS."""
    sets = RiskSets(time, event)
    n_events = sets.events

    def objective(beta: Array) -> tuple[float, Array]:
        loglik, gradient, _ = sets.terms(x @ beta)
        value = -loglik / n_events + 0.5 * ridge * float(beta @ beta)
        return value, -(x.T @ gradient) / n_events + ridge * beta

    result = optimize.minimize(
        objective,
        np.zeros(x.shape[1]),
        jac=True,
        method="L-BFGS-B",
        options={"maxiter": 2000, "gtol": 1e-9},
    )
    return np.asarray(result.x, dtype=float)


# ---------------------------------------------------------------- binning for trees


@dataclass
class Bins:
    edges: list[Array]

    @classmethod
    def fit(cls, x: Array, max_bins: int = 64) -> Bins:
        edges = []
        for j in range(x.shape[1]):
            column = x[:, j]
            quantiles = np.quantile(column, np.linspace(0, 1, max_bins + 1)[1:-1])
            edges.append(np.unique(quantiles))
        return cls(edges)

    def apply(self, x: Array) -> IntArray:
        """Bin indices, one row per feature (features by drives) for fast histograms."""
        out = np.empty((x.shape[1], x.shape[0]), dtype=np.int64)
        for j, edge in enumerate(self.edges):
            out[j] = np.searchsorted(edge, x[:, j], side="right")
        return out

    def size(self) -> int:
        return max(len(e) for e in self.edges) + 1


@dataclass
class Tree:
    feature: IntArray
    threshold: IntArray  # go left when bin <= threshold
    left: IntArray
    right: IntArray
    value: Array

    def predict(self, binned: IntArray) -> Array:
        node = np.zeros(binned.shape[1], dtype=np.int64)
        while True:
            internal = self.feature[node] >= 0
            if not internal.any():
                return self.value[node]
            rows = np.nonzero(internal)[0]
            current = node[rows]
            go_left = binned[self.feature[current], rows] <= self.threshold[current]
            node[rows] = np.where(go_left, self.left[current], self.right[current])


def make_tree(
    feature: Sequence[int],
    threshold: Sequence[int],
    left: Sequence[int],
    right: Sequence[int],
    value: Array,
) -> Tree:
    return Tree(
        np.array(feature, dtype=np.int64),
        np.array(threshold, dtype=np.int64),
        np.array(left, dtype=np.int64),
        np.array(right, dtype=np.int64),
        value,
    )


class TreeBuilder:
    """Level-wise tree growth on histograms of per-row statistics."""

    def __init__(self, binned: IntArray, n_bins: int) -> None:
        self.binned = binned
        self.n_bins = n_bins

    def histograms(
        self, node: IntArray, n_nodes: int, weights: Sequence[Array], rows: IntArray | None = None
    ) -> list[Array]:
        """For each weight vector: array (features, nodes, bins) of sums over the given rows."""
        p = self.binned.shape[0]
        out = [np.empty((p, n_nodes, self.n_bins)) for _ in weights]
        base = node * self.n_bins
        size = n_nodes * self.n_bins
        for j in range(p):
            column = self.binned[j] if rows is None else self.binned[j, rows]
            index = base + column
            for k, w in enumerate(weights):
                out[k][j] = np.bincount(index, weights=w, minlength=size).reshape(n_nodes, -1)
        return out


def boosting_tree(
    builder: TreeBuilder, gradient: Array, hessian: Array, depth: int, l2: float, min_hessian: float
) -> tuple[Tree, Array]:
    """One Newton regression tree on the Cox gradient and Hessian; returns the tree and its fit."""
    n = gradient.shape[0]
    node = np.zeros(n, dtype=np.int64)
    feature = [-1]
    threshold = [0]
    left = [-1]
    right = [-1]
    value = [0.0]
    frontier = [0]
    for _ in range(depth):
        n_frontier = len(frontier)
        lookup = np.full(len(feature), -1)
        lookup[frontier] = np.arange(n_frontier)
        local_node = lookup[node]
        rows = np.nonzero(local_node >= 0)[0]
        g_hist, h_hist = builder.histograms(
            local_node[rows], n_frontier, (gradient[rows], hessian[rows]), rows
        )
        g_left = np.cumsum(g_hist, axis=2)
        h_left = np.cumsum(h_hist, axis=2)
        g_total = g_left[:, :, -1:]
        h_total = h_left[:, :, -1:]
        g_right = g_total - g_left
        h_right = h_total - h_left
        gain = g_left**2 / (h_left + l2) + g_right**2 / (h_right + l2) - g_total**2 / (h_total + l2)
        gain[(h_left < min_hessian) | (h_right < min_hessian)] = -np.inf
        new_frontier = []
        for i, global_id in enumerate(frontier):
            flat = int(np.argmax(gain[:, i, :]))
            j, t = divmod(flat, builder.n_bins)
            if not np.isfinite(gain[j, i, t]) or gain[j, i, t] <= 0:
                continue
            feature[global_id] = j
            threshold[global_id] = t
            left[global_id] = len(feature)
            right[global_id] = len(feature) + 1
            for _ in range(2):
                feature.append(-1)
                threshold.append(0)
                left.append(-1)
                right.append(-1)
                value.append(0.0)
            new_frontier += [left[global_id], right[global_id]]
        if not new_frontier:
            break
        tree = make_tree(feature, threshold, left, right, np.zeros(len(feature)))
        node = route(tree, builder.binned, node)
        frontier = new_frontier
    leaves = np.unique(node)
    g_leaf = np.bincount(node, weights=gradient, minlength=len(feature))
    h_leaf = np.bincount(node, weights=hessian, minlength=len(feature))
    values = np.zeros(len(feature))
    values[leaves] = g_leaf[leaves] / (h_leaf[leaves] + l2)
    tree = make_tree(feature, threshold, left, right, values)
    return tree, values[node]


def route(tree: Tree, binned: IntArray, node: IntArray) -> IntArray:
    """Move rows one level down from their current nodes."""
    out = node.copy()
    internal = tree.feature[node] >= 0
    rows = np.nonzero(internal)[0]
    current = node[rows]
    go_left = binned[tree.feature[current], rows] <= tree.threshold[current]
    out[rows] = np.where(go_left, tree.left[current], tree.right[current])
    return out


@dataclass
class Booster:
    trees: list[Tree]
    rate: float

    def predict(self, binned: IntArray, rounds: int | None = None) -> Array:
        total = np.zeros(binned.shape[1])
        for tree in self.trees[:rounds]:
            total += self.rate * tree.predict(binned)
        return total


def fit_booster(
    binned: IntArray,
    n_bins: int,
    time: Array,
    event: Array,
    valid_binned: IntArray,
    valid_time: Array,
    valid_event: Array,
    rounds: int = 500,
    rate: float = 0.1,
    depth: int = 3,
    l2: float = 1.0,
    patience: int = 40,
) -> tuple[Booster, dict[str, Any]]:
    """Gradient-boosted Cox regression trees, stopped early on the held-out partial likelihood."""
    sets = RiskSets(time, event)
    valid_sets = RiskSets(valid_time, valid_event)
    builder = TreeBuilder(binned, n_bins)
    score = np.zeros(binned.shape[1])
    valid_score = np.zeros(valid_binned.shape[1])
    trees: list[Tree] = []
    history: list[float] = []
    best, best_round = -math.inf, 0
    for r in range(rounds):
        _, gradient, hessian = sets.terms(score)
        tree, fitted = boosting_tree(builder, gradient, hessian, depth, l2, min_hessian=1.0)
        trees.append(tree)
        score += rate * fitted
        valid_score += rate * tree.predict(valid_binned)
        loglik = valid_sets.terms(valid_score)[0] / valid_sets.events
        history.append(loglik)
        if loglik > best + 1e-9:
            best, best_round = loglik, r + 1
        elif r + 1 - best_round >= patience:
            break
    return Booster(trees[:best_round], rate), {
        "rounds_fitted": len(trees),
        "rounds_kept": best_round,
        "rate": rate,
        "depth": depth,
        "l2": l2,
        "validation_loglik_per_event": history,
    }


# ---------------------------------------------------------------- random survival forest


def nelson_aalen_by_node(
    node: IntArray, time: Array, event: Array, n_nodes: int, horizon: int
) -> tuple[Array, Array]:
    """Each row's Nelson-Aalen cumulative hazard within its node at its own time, and each
    node's cumulative hazard at the horizon."""
    key = node * (horizon + 1) + time.astype(np.int64)
    order = np.argsort(key, kind="stable")
    sorted_key = key[order]
    unique, start = np.unique(sorted_key, return_index=True)
    group_node = unique // (horizon + 1)
    node_end = np.searchsorted(sorted_key, (np.arange(n_nodes) + 1) * (horizon + 1), side="left")
    at_risk = node_end[group_node] - start
    deaths = np.add.reduceat(event[order], start)
    increments = deaths / at_risk
    cumulative = np.cumsum(increments)
    first_group = np.searchsorted(unique, np.arange(n_nodes) * (horizon + 1), side="left")
    offset = np.where(first_group > 0, cumulative[np.maximum(first_group - 1, 0)], 0.0)
    group_hazard = cumulative - offset[group_node]
    group_of_row = np.searchsorted(unique, key)
    row_hazard = group_hazard[group_of_row]
    last_group = np.searchsorted(unique, (np.arange(n_nodes) + 1) * (horizon + 1), side="left") - 1
    node_hazard = np.where(last_group >= first_group, group_hazard[np.maximum(last_group, 0)], 0.0)
    return row_hazard, node_hazard


def survival_tree(
    binned: IntArray,
    n_bins: int,
    time: Array,
    event: Array,
    rng: np.random.Generator,
    max_depth: int,
    min_leaf_events: float,
    mtry: int,
    horizon: int,
) -> Tree:
    """A survival tree split on observed minus expected events (log-rank numerator)."""
    p, n = binned.shape
    node = np.zeros(n, dtype=np.int64)
    feature = [-1]
    threshold = [0]
    left = [-1]
    right = [-1]
    frontier = [0]
    builder = TreeBuilder(binned, n_bins)
    for _ in range(max_depth):
        n_frontier = len(frontier)
        lookup = np.full(len(feature), -1)
        lookup[frontier] = np.arange(n_frontier)
        local = lookup[node]
        rows = np.nonzero(local >= 0)[0]
        expected, _ = nelson_aalen_by_node(
            local[rows], time[rows], event[rows], n_frontier, horizon
        )
        o_hist, e_hist = builder.histograms(local[rows], n_frontier, (event[rows], expected), rows)
        o_left = np.cumsum(o_hist, axis=2)
        e_left = np.cumsum(e_hist, axis=2)
        o_total = o_left[:, :, -1:]
        e_total = e_left[:, :, -1:]
        e_right = e_total - e_left
        o_right = o_total - o_left
        with np.errstate(divide="ignore", invalid="ignore"):
            statistic = (o_left - e_left) ** 2 * (1.0 / e_left + 1.0 / e_right)
        statistic[(o_left < min_leaf_events) | (o_right < min_leaf_events)] = -np.inf
        statistic[~np.isfinite(statistic)] = -np.inf
        new_frontier = []
        for i, global_id in enumerate(frontier):
            allowed = rng.choice(p, size=mtry, replace=False)
            block = statistic[allowed, i, :]
            flat = int(np.argmax(block))
            k, t = divmod(flat, n_bins)
            if not np.isfinite(block[k, t]) or block[k, t] <= 0:
                continue
            feature[global_id] = int(allowed[k])
            threshold[global_id] = t
            left[global_id] = len(feature)
            right[global_id] = len(feature) + 1
            for _ in range(2):
                feature.append(-1)
                threshold.append(0)
                left.append(-1)
                right.append(-1)
            new_frontier += [left[global_id], right[global_id]]
        if not new_frontier:
            break
        tree = make_tree(feature, threshold, left, right, np.zeros(len(feature)))
        node = route(tree, binned, node)
        frontier = new_frontier
    _, node_hazard = nelson_aalen_by_node(node, time, event, len(feature), horizon)
    return make_tree(feature, threshold, left, right, node_hazard)


@dataclass
class Forest:
    trees: list[Tree]

    def predict(self, binned: IntArray) -> Array:
        return np.mean([tree.predict(binned) for tree in self.trees], axis=0)


def fit_forest(
    binned: IntArray,
    n_bins: int,
    time: Array,
    event: Array,
    n_trees: int = 100,
    sample: int = 60_000,
    max_depth: int = 14,
    min_leaf_events: float = 3.0,
    seed: int = SEED,
) -> tuple[Forest, dict[str, Any]]:
    rng = np.random.default_rng(seed)
    p = binned.shape[0]
    mtry = max(1, round(math.sqrt(p)))
    trees = []
    for _ in range(n_trees):
        rows = rng.choice(binned.shape[1], size=min(sample, binned.shape[1]), replace=False)
        trees.append(
            survival_tree(
                np.ascontiguousarray(binned[:, rows]),
                n_bins,
                time[rows],
                event[rows],
                rng,
                max_depth,
                min_leaf_events,
                mtry,
                HORIZON,
            )
        )
    return Forest(trees), {
        "trees": n_trees,
        "sample_per_tree": sample,
        "max_depth": max_depth,
        "min_leaf_events": min_leaf_events,
        "features_per_split": mtry,
        "leaves_mean": float(np.mean([(t.feature < 0).sum() for t in trees])),
    }


# ---------------------------------------------------------------- neural Cox model


@dataclass
class Network:
    weights: list[Array]
    biases: list[Array]

    def forward(self, x: Array) -> tuple[Array, list[Array]]:
        activations = [x]
        h = x
        for k, (w, b) in enumerate(zip(self.weights, self.biases, strict=True)):
            h = h @ w + b
            if k < len(self.weights) - 1:
                h = np.maximum(h, 0.0)
            activations.append(h)
        return h[:, 0], activations

    def predict(self, x: Array) -> Array:
        return self.forward(x)[0]


def fit_network(
    x: Array,
    time: Array,
    event: Array,
    valid_x: Array,
    valid_time: Array,
    valid_event: Array,
    hidden: Sequence[int] = (32, 16),
    epochs: int = 600,
    rate: float = 3e-3,
    decay: float = 1e-4,
    patience: int = 40,
    seed: int = SEED,
) -> tuple[Network, dict[str, Any]]:
    """A multilayer perceptron trained on the full-batch Cox partial likelihood with Adam."""
    rng = np.random.default_rng(seed)
    sizes = [x.shape[1], *hidden, 1]
    weights = [rng.normal(0, math.sqrt(2.0 / a), (a, b)) for a, b in itertools.pairwise(sizes)]
    weights[-1] *= 0.1
    biases = [np.zeros(b) for b in sizes[1:]]
    net = Network(weights, biases)
    params = [*net.weights, *net.biases]
    m = [np.zeros_like(q) for q in params]
    v = [np.zeros_like(q) for q in params]
    sets = RiskSets(time, event)
    valid_sets = RiskSets(valid_time, valid_event)
    best, best_epoch = -math.inf, 0
    best_params = [q.copy() for q in params]
    history = []
    for epoch in range(1, epochs + 1):
        score, activations = net.forward(x)
        _, gradient, _ = sets.terms(score)
        delta = (-gradient / sets.events)[:, None]
        grads_w: list[Array] = []
        grads_b: list[Array] = []
        for k in range(len(net.weights) - 1, -1, -1):
            grads_w.insert(0, activations[k].T @ delta + decay * net.weights[k])
            grads_b.insert(0, delta.sum(axis=0))
            if k > 0:
                delta = (delta @ net.weights[k].T) * (activations[k] > 0)
        grads = [*grads_w, *grads_b]
        for i, (q, g) in enumerate(zip(params, grads, strict=True)):
            m[i] = 0.9 * m[i] + 0.1 * g
            v[i] = 0.999 * v[i] + 0.001 * g * g
            q -= rate * (m[i] / (1 - 0.9**epoch)) / (np.sqrt(v[i] / (1 - 0.999**epoch)) + 1e-8)
        loglik = valid_sets.terms(net.predict(valid_x))[0] / valid_sets.events
        history.append(loglik)
        if loglik > best + 1e-9:
            best, best_epoch = loglik, epoch
            best_params = [q.copy() for q in params]
        elif epoch - best_epoch >= patience:
            break
    k = len(net.weights)
    final = Network([q.copy() for q in best_params[:k]], [q.copy() for q in best_params[k:]])
    return final, {
        "hidden": list(hidden),
        "epochs_run": len(history),
        "best_epoch": best_epoch,
        "rate": rate,
        "decay": decay,
        "validation_loglik_per_event": history,
    }


# ---------------------------------------------------------------- evaluation


def harrell_c(time: Array, event: Array, risk: Array) -> float:
    """Harrell's concordance: pairs where one drive fails strictly before the other's time."""
    events = np.nonzero(event > 0)[0]
    t_event = time[events]
    r_event = risk[events]
    concordant = np.zeros(len(events))
    comparable = np.zeros(len(events))
    for tau in np.unique(time):
        bucket = np.sort(risk[time == tau])
        later = t_event < tau
        if not later.any():
            continue
        below = np.searchsorted(bucket, r_event[later], side="left")
        upto = np.searchsorted(bucket, r_event[later], side="right")
        concordant[later] += below + 0.5 * (upto - below)
        comparable[later] += len(bucket)
    return float(concordant.sum() / comparable.sum())


def capture(
    event: Array, risk: Array, shares: Sequence[float] = TOP_SHARES
) -> list[dict[str, float]]:
    """Failures within the horizon among the drives ranked riskiest (ties broken at random)."""
    rng = np.random.default_rng(SEED)
    order = np.lexsort((rng.random(len(risk)), -risk))
    total = event.sum()
    out = []
    for share in shares:
        k = max(1, round(share * len(risk)))
        caught = event[order[:k]].sum()
        out.append(
            {
                "share_of_drives": share,
                "drives": k,
                "failures": float(caught),
                "share_of_failures": float(caught / total),
                "failure_rate": float(caught / k),
            }
        )
    return out


def capture_curve(event: Array, risk: Array, points: int = 200) -> list[list[float]]:
    rng = np.random.default_rng(SEED)
    order = np.lexsort((rng.random(len(risk)), -risk))
    caught = np.cumsum(event[order]) / event.sum()
    n = len(risk)
    xs = np.unique(np.round(np.geomspace(1, n, points)).astype(int))
    return [[float(x / n), float(caught[x - 1])] for x in xs]


def bootstrap_concordance(
    time: Array,
    event: Array,
    scores: Mapping[str, Array],
    reference: str,
    resamples: int = 100,
    seed: int = SEED,
) -> dict[str, dict[str, Any]]:
    """Paired bootstrap of drives: spread of each model's concordance and of its difference
    from a reference model, on the same resamples."""
    rng = np.random.default_rng(seed)
    n = len(time)
    draws: dict[str, list[float]] = {name: [] for name in scores}
    for _ in range(resamples):
        rows = rng.integers(0, n, n)
        for name, score in scores.items():
            draws[name].append(harrell_c(time[rows], event[rows], score[rows]))
    out = {}
    for name, values in draws.items():
        c = np.array(values)
        difference = c - np.array(draws[reference])
        out[name] = {
            "sd": float(c.std(ddof=1)),
            "interval_95": [float(q) for q in np.percentile(c, [2.5, 97.5])],
            "difference_from_reference_interval_95": [
                float(q) for q in np.percentile(difference, [2.5, 97.5])
            ],
        }
    return {"reference": {"name": reference, "resamples": resamples}, "models": out}


def permutation_importance(
    predict: Callable[[Array], Array],
    x: Array,
    time: Array,
    event: Array,
    groups: Mapping[str, list[int]],
    base: float,
    seed: int = SEED,
) -> dict[str, float]:
    rng = np.random.default_rng(seed)
    out = {}
    for name, columns in groups.items():
        shuffled = x.copy()
        permutation = rng.permutation(x.shape[0])
        shuffled[:, columns] = x[permutation][:, columns]
        out[name] = base - harrell_c(time, event, predict(shuffled))
    return out


# ---------------------------------------------------------------- analysis


def describe(cohort: Cohort) -> dict[str, Any]:
    rows = cohort.rows
    warnings = warning_count(rows)
    flagged = warnings > 0
    ages = np.array([(raw(r, 9) or 0.0) / HOURS_PER_YEAR for r in rows])
    failed = cohort.event > 0
    return {
        **cohort.counts,
        "models": len({r["model"] for r in rows}),
        "failure_share": float(cohort.event.mean()),
        "age_quartiles": [float(q) for q in np.percentile(ages, [25, 50, 75])],
        "flagged_share": float(flagged.mean()),
        "failure_rate_flagged": float(cohort.event[flagged].mean()),
        "failure_rate_unflagged": float(cohort.event[~flagged].mean()),
        "failures_flagged_share": float(cohort.event[flagged].sum() / cohort.event.sum()),
        "failures_by_warning_count": {
            str(k): int(((warnings == k) & failed).sum())
            for k in range(len(WARNING_ATTRIBUTES) + 1)
        },
        "drives_by_warning_count": {
            str(k): int((warnings == k).sum()) for k in range(len(WARNING_ATTRIBUTES) + 1)
        },
        "attribute_nonzero_share": {
            str(a): float(np.mean([(raw(r, a) or 0.0) > 0 for r in rows]))
            for a in WARNING_ATTRIBUTES
        },
        "attribute_failure_rate_nonzero": {
            str(a): float(cohort.event[np.array([(raw(r, a) or 0.0) > 0 for r in rows])].mean())
            for a in WARNING_ATTRIBUTES
        },
    }


def analyse(train_cohort: Cohort, test_cohort: Cohort) -> dict[str, Any]:
    design = make_design(train_cohort.rows)
    x_all = features(train_cohort.rows, design)
    x_test = features(test_cohort.rows, design)
    rng = np.random.default_rng(SEED)
    valid_mask: npt.NDArray[np.bool_] = np.less(rng.random(x_all.shape[0]), VALIDATION_SHARE)
    fit_rows: npt.NDArray[np.bool_] = np.logical_not(valid_mask)
    t_all, e_all = train_cohort.time, train_cohort.event
    x_fit, t_fit, e_fit = x_all[fit_rows], t_all[fit_rows], e_all[fit_rows]
    x_val, t_val, e_val = x_all[valid_mask], t_all[valid_mask], e_all[valid_mask]
    t_test, e_test = test_cohort.time, test_cohort.event

    standard = Standardiser.fit(x_fit)
    z_fit, z_val, z_test = standard(x_fit), standard(x_val), standard(x_test)
    bins = Bins.fit(x_fit)
    n_bins = bins.size()
    b_fit, b_val, b_test = bins.apply(x_fit), bins.apply(x_val), bins.apply(x_test)

    numeric = 3 + len(LOG_ATTRIBUTES)
    model_cols = design.groups["drive model"]
    base_cols = [0, *model_cols]
    warning_cols = [3 + LOG_ATTRIBUTES.index(a) for a in WARNING_ATTRIBUTES]

    scores: dict[str, tuple[Array, Array]] = {}
    details: dict[str, Any] = {}

    warn_val = warning_count([train_cohort.rows[i] for i in np.nonzero(valid_mask)[0]])
    warn_test = warning_count(test_cohort.rows)
    scores["Backblaze rule (any of five)"] = (
        (warn_val > 0).astype(float),
        (warn_test > 0).astype(float),
    )
    scores["Count of the five attributes"] = (warn_val, warn_test)

    def cox(name: str, columns: Sequence[int]) -> Array:
        cols = list(columns)
        beta = fit_cox(z_fit[:, cols], t_fit, e_fit)
        scores[name] = (z_val[:, cols] @ beta, z_test[:, cols] @ beta)
        return beta

    cox("Cox: age and model", base_cols)
    cox("Cox: age, model and the five", [*base_cols, *warning_cols])
    full_cols = list(range(len(design.names)))
    beta_full = cox("Cox: all features", full_cols)
    details["cox_all_features"] = {
        "coefficients_per_sd": {design.names[j]: float(beta_full[j]) for j in range(numeric)},
        "scale": {design.names[j]: float(standard.scale[j]) for j in range(numeric)},
        "baseline_cumulative_hazard_365": breslow_at(t_fit, e_fit, z_fit @ beta_full, HORIZON),
    }

    booster, boost_info = fit_booster(b_fit, n_bins, t_fit, e_fit, b_val, t_val, e_val)
    scores["Gradient-boosted Cox trees"] = (booster.predict(b_val), booster.predict(b_test))
    details["boosting"] = boost_info

    small = [*base_cols, *warning_cols]
    small_booster, small_info = fit_booster(
        b_fit[small], n_bins, t_fit, e_fit, b_val[small], t_val, e_val
    )
    scores["Boosted trees: age, model and the five"] = (
        small_booster.predict(b_val[small]),
        small_booster.predict(b_test[small]),
    )
    details["boosting_age_model_five"] = small_info

    forest, forest_info = fit_forest(b_fit, n_bins, t_fit, e_fit)
    scores["Random survival forest"] = (forest.predict(b_val), forest.predict(b_test))
    details["forest"] = forest_info

    network, net_info = fit_network(z_fit, t_fit, e_fit, z_val, t_val, e_val)
    scores["Neural Cox model"] = (network.predict(z_val), network.predict(z_test))
    details["network"] = net_info
    other_seeds = {}
    for offset in (1, 2):
        other, other_info = fit_network(
            z_fit, t_fit, e_fit, z_val, t_val, e_val, seed=SEED + offset
        )
        other_seeds[str(SEED + offset)] = {
            "best_epoch": other_info["best_epoch"],
            "c_validation_2024": harrell_c(t_val, e_val, other.predict(z_val)),
            "c_test_2025": harrell_c(t_test, e_test, other.predict(z_test)),
        }
    details["network_other_seeds"] = other_seeds

    seen = {r["serial_number"] for r in train_cohort.rows}
    returning = np.array([r["serial_number"] in seen for r in test_cohort.rows])
    models: dict[str, Any] = {}
    for name, (val_score, test_score) in scores.items():
        models[name] = {
            "c_validation_2024": harrell_c(t_val, e_val, val_score),
            "c_test_2025": harrell_c(t_test, e_test, test_score),
            "c_test_2025_drives_in_2024_cohort": harrell_c(
                t_test[returning], e_test[returning], test_score[returning]
            ),
            "c_test_2025_new_drives": harrell_c(
                t_test[~returning], e_test[~returning], test_score[~returning]
            ),
            "capture_test_2025": capture(e_test, test_score),
        }
    curves = {name: capture_curve(e_test, s[1]) for name, s in scores.items()}
    details["bootstrap_test_2025"] = bootstrap_concordance(
        t_test, e_test, {name: s[1] for name, s in scores.items()}, "Cox: all features"
    )

    best = "Gradient-boosted Cox trees"
    base_c = models[best]["c_test_2025"]
    importance_groups = {
        name: cols for name, cols in design.groups.items() if name not in ("capacity (TB)",)
    }
    importance_groups["capacity (TB)"] = [1]
    details["permutation_importance_boosting_test_2025"] = permutation_importance(
        lambda x: booster.predict(bins.apply(x)), x_test, t_test, e_test, importance_groups, base_c
    )
    network_c = models["Neural Cox model"]["c_test_2025"]
    details["permutation_importance_network_test_2025"] = permutation_importance(
        lambda x: network.predict(standard(x)),
        x_test,
        t_test,
        e_test,
        importance_groups,
        network_c,
    )

    silent = (e_test > 0) & (warn_test == 0)
    silent_found = {}
    for name in (
        "Cox: age and model",
        "Cox: all features",
        best,
        "Random survival forest",
        "Neural Cox model",
    ):
        test_score = scores[name][1]
        threshold_rank = np.argsort(np.argsort(-test_score, kind="stable"), kind="stable")
        top = threshold_rank < round(0.05 * len(test_score))
        silent_found[name] = {
            "silent_failures": int(silent.sum()),
            "silent_in_top_5_percent": int(np.sum(np.logical_and(silent, top))),
            "flagged_failures_in_top_5_percent": int(
                np.sum(np.logical_and(np.logical_and(e_test > 0, ~silent), top))
            ),
        }
    unseen = sum(
        r["model"] not in (*design.models, design.reference_model) for r in test_cohort.rows
    )
    return {
        "cohorts": {"2024": describe(train_cohort), "2025": describe(test_cohort)},
        "split": {
            "fit_drives": int(fit_rows.sum()),
            "fit_failures": int(e_fit.sum()),
            "validation_drives": int(valid_mask.sum()),
            "validation_failures": int(e_val.sum()),
            "test_drives": len(t_test),
            "test_drives_in_2024_cohort": int(returning.sum()),
            "test_failures_in_2024_cohort": int(e_test[returning].sum()),
            "test_failures": int(e_test.sum()),
        },
        "design": {
            "features": design.names,
            "reference_model": design.reference_model,
            "models_with_dummies": design.models,
            "min_model_drives": MIN_MODEL_DRIVES,
            "test_drives_in_models_without_dummy": unseen,
            "bins": n_bins,
        },
        "models": models,
        "capture_curves_test_2025": curves,
        "silent_failures_test_2025": silent_found,
        "details": details,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    inputs = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
    files = inputs["files"]
    life = read_lifetimes(
        verified(args.registry, entry)
        for name, entry in sorted(files.items())
        if name.startswith("lifetimes_")
    )
    cohorts = [
        build_cohort(
            read_landmark(verified(args.registry, files[f"landmark_{day[:4]}"])), life, day
        )
        for day in LANDMARKS
    ]
    results = analyse(*cohorts)
    results["inputs"] = {
        "registry_commit": inputs["registry_commit"],
        "datasets": inputs["datasets"],
        "files": [entry["path"] for entry in files.values()],
    }
    args.output.mkdir(parents=False, exist_ok=False)
    (args.output / "results.json").write_text(
        json.dumps(results, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
