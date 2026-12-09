"""Figures and checks for an essay on the general form of model architectures.

The essay argues that neural networks and classical machine learning models are
assembled from a small set of components. Nothing here uses external data. The
script computes five figures and a summary of every number the essay quotes:

1. ``general-block``: the general block with its slots and the pieces that fill them.
2. ``token-mixers``: eight ways of mixing information across positions, each written
   as an n-by-n matrix, with the rank of an off-diagonal block for the causal ones.
3. ``kernel-attention``: a Nadaraya-Watson kernel smoother computed as softmax
   attention, and random Fourier features as a network layer with frozen weights.
4. ``boosting-residual``: gradient boosting partial sums against the intermediate
   readouts of a residual network, trained end to end and trained block by block.
5. ``bill-of-materials``: which components each of 25 named models uses.

Run from the repository root:

    PYTHONPATH=src python studies/machine-learning/architecture-general-form/\
parts/brick-catalogue/figures.py --output-dir ../architecture-general-form-run
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from medium_research.visualisation import FigureMetadata, FigureProfile, export_pair

SEED = 20261209
Array = NDArray[np.float64]

BLUE = "#2b6cb0"
ORANGE = "#dd6b20"
TEAL = "#2c7a7b"
GREY = "#718096"
INK = "#1a202c"
PAPER = "#f7fafc"


# ---------------------------------------------------------------------------
# Token mixers written as matrices
# ---------------------------------------------------------------------------


def pooling_minus_identity(n: int, window: int = 3) -> Array:
    """Average pooling over a centred window, edges not padded, minus the input."""
    half = window // 2
    a = np.zeros((n, n))
    for i in range(n):
        lo, hi = max(0, i - half), min(n, i + half + 1)
        a[i, lo:hi] = 1.0 / (hi - lo)
    return a - np.eye(n)


def convolution_matrix(n: int, kernel: Sequence[float]) -> Array:
    """Centred one-dimensional convolution with zero padding as a Toeplitz matrix."""
    k = np.asarray(kernel, dtype=float)
    half = len(k) // 2
    a = np.zeros((n, n))
    for i in range(n):
        for offset, weight in enumerate(k):
            j = i + offset - half
            if 0 <= j < n:
                a[i, j] = weight
    return a


def fourier_real(n: int) -> Array:
    """Real part of the unnormalised discrete Fourier transform along positions."""
    idx = np.arange(n)
    return np.cos(2.0 * np.pi * np.outer(idx, idx) / n)


def graph_mixer(n: int) -> Array:
    """GCN propagation matrix D^-1/2 (A + I) D^-1/2 for a ring with four chords."""
    adj = np.zeros((n, n))
    for i in range(n):
        adj[i, (i + 1) % n] = adj[(i + 1) % n, i] = 1.0
    for i, j in [(0, 8), (3, 11), (5, 13), (2, 6)]:
        adj[i, j] = adj[j, i] = 1.0
    a_hat = adj + np.eye(n)
    d = 1.0 / np.sqrt(a_hat.sum(axis=1))
    return np.asarray(d[:, None] * a_hat * d[None, :])


def lti_state_space(n: int, state: int, rng: np.random.Generator) -> Array:
    """Time-invariant diagonal state space model: A_ij = sum_k C_k a_k^(i-j) B_k, i >= j."""
    decay = np.exp(-np.linspace(0.08, 0.9, state))
    b = rng.normal(size=state)
    c = rng.normal(size=state)
    a = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1):
            a[i, j] = float(np.sum(c * decay ** (i - j) * b))
    return a


def selective_state_space(x: Array, state: int, rng: np.random.Generator) -> Array:
    """Selective (input-dependent) diagonal state space model on one channel.

    Step sizes, input and output projections depend on the input at each position:
    delta_t = softplus(w x_t + v), abar_t = exp(-delta_t lambda), bbar_t = delta_t B x_t,
    c_t = C x_t. The mixing matrix is A_ij = sum_k c_ik (prod_{s=j+1..i} abar_sk) bbar_jk.
    """
    n = x.shape[0]
    lam = np.linspace(0.3, 1.5, state)
    w, v = 1.2, -0.2
    delta = np.log1p(np.exp(w * x + v))
    abar = np.exp(-delta[:, None] * lam[None, :])
    b_proj = rng.normal(size=state)
    c_proj = rng.normal(size=state)
    bbar = delta[:, None] * (b_proj[None, :] * x[:, None])
    c_t = c_proj[None, :] * x[:, None]
    a = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1):
            decay = np.prod(abar[j + 1 : i + 1], axis=0) if i > j else np.ones(state)
            a[i, j] = float(np.sum(c_t[i] * decay * bbar[j]))
    return a


def linear_attention(q: Array, k: Array) -> Array:
    """Causal linear attention with the feature map elu(z) + 1 (Katharopoulos et al.)."""

    def phi(z: Array) -> Array:
        return np.where(z > 0, z + 1.0, np.exp(z))

    scores = phi(q) @ phi(k).T
    mask = np.tril(np.ones_like(scores))
    scores = scores * mask
    return np.asarray(scores / scores.sum(axis=1, keepdims=True))


def softmax_attention(q: Array, k: Array) -> Array:
    """Causal scaled dot-product attention."""
    scores = q @ k.T / math.sqrt(q.shape[1])
    mask = np.tril(np.ones_like(scores, dtype=bool))
    scores = np.where(mask, scores, -np.inf)
    scores = scores - scores.max(axis=1, keepdims=True)
    weights = np.exp(scores)
    return np.asarray(weights / weights.sum(axis=1, keepdims=True))


def numerical_rank(block: Array, rtol: float = 1e-9) -> int:
    """Rank counting singular values above rtol times the largest."""
    s = np.linalg.svd(block, compute_uv=False)
    if s.size == 0 or s[0] == 0.0:
        return 0
    return int(np.sum(s > rtol * s[0]))


@dataclass(frozen=True)
class MixerPanel:
    key: str
    title: str
    subtitle: str
    matrix: Array


def token_mixer_panels(n: int, rng: np.random.Generator) -> tuple[list[MixerPanel], dict[str, Any]]:
    x = rng.normal(size=n)
    d_model, d_key = 6, 3
    features = rng.normal(size=(n, d_model))
    w_q = rng.normal(size=(d_model, d_key)) / math.sqrt(d_model)
    w_k = rng.normal(size=(d_model, d_key)) / math.sqrt(d_model)
    q, k = features @ w_q, features @ w_k
    lti_state, selective_state = 4, 2
    panels = [
        MixerPanel(
            "pooling", "Average pooling", "minus the input (PoolFormer)", pooling_minus_identity(n)
        ),
        MixerPanel(
            "convolution",
            "Convolution",
            "kernel of width 5 (CNN)",
            convolution_matrix(n, [0.15, -0.35, 0.8, 0.4, -0.2]),
        ),
        MixerPanel("fourier", "Fourier transform", "real part (FNet)", fourier_real(n)),
        MixerPanel("graph", "Graph propagation", "ring with four chords (GCN)", graph_mixer(n)),
        MixerPanel(
            "lti-ssm",
            "Time-invariant SSM",
            f"S4-style, state size {lti_state}",
            lti_state_space(n, lti_state, rng),
        ),
        MixerPanel(
            "selective-ssm",
            "Selective SSM",
            f"Mamba-style, state size {selective_state}",
            selective_state_space(x, selective_state, rng),
        ),
        MixerPanel(
            "linear-attention",
            "Linear attention",
            f"feature map of size {d_key}",
            linear_attention(q, k),
        ),
        MixerPanel(
            "softmax-attention",
            "Softmax attention",
            "causal (Transformer)",
            softmax_attention(q, k),
        ),
    ]
    half = n // 2
    ranks: dict[str, Any] = {}
    for panel in panels[4:]:
        ranks[panel.key] = numerical_rank(panel.matrix[half:, :half])
    toeplitz_lti = bool(
        np.allclose(panels[4].matrix[1:, 1:], panels[4].matrix[:-1, :-1], atol=1e-12)
    )
    toeplitz_selective = bool(
        np.allclose(panels[5].matrix[1:, 1:], panels[5].matrix[:-1, :-1], atol=1e-12)
    )
    summary = {
        "n_positions": n,
        "off_diagonal_block": f"rows {half}-{n - 1}, columns 0-{half - 1}",
        "off_diagonal_block_rank": ranks,
        "bounds": {
            "lti-ssm": lti_state,
            "selective-ssm": selective_state,
            "linear-attention": d_key,
            "softmax-attention": half,
        },
        "lti_ssm_is_toeplitz": toeplitz_lti,
        "selective_ssm_is_toeplitz": toeplitz_selective,
        "attention_rows_sum_to_one": bool(
            np.allclose(panels[7].matrix.sum(axis=1), 1.0)
            and np.allclose(panels[6].matrix.sum(axis=1), 1.0)
        ),
        "causal_mixers_lower_triangular": bool(
            all(np.allclose(np.triu(p.matrix, 1), 0.0) for p in panels[4:])
        ),
    }
    return panels, summary


# ---------------------------------------------------------------------------
# Kernel smoother as attention, random features as a frozen layer
# ---------------------------------------------------------------------------


def kernel_attention_experiment(rng: np.random.Generator) -> dict[str, Any]:
    n_train, bandwidth = 40, 0.06
    x_train = np.sort(rng.uniform(0.0, 1.0, size=n_train))
    y_train = np.sin(2 * np.pi * x_train) + rng.normal(scale=0.25, size=n_train)
    x_test = np.linspace(0.0, 1.0, 241)

    # Nadaraya-Watson with a Gaussian kernel.
    sq = (x_test[:, None] - x_train[None, :]) ** 2
    kern = np.exp(-sq / (2 * bandwidth**2))
    nw_weights = kern / kern.sum(axis=1, keepdims=True)
    nw = nw_weights @ y_train

    # The same smoother written as dot-product attention with a key bias:
    # queries x_test, keys x_train, values y_train, scores q.k / h^2 - |k|^2 / (2 h^2).
    scores = np.outer(x_test, x_train) / bandwidth**2 - (x_train**2)[None, :] / (2 * bandwidth**2)
    scores = scores - scores.max(axis=1, keepdims=True)
    att = np.exp(scores)
    att_weights = att / att.sum(axis=1, keepdims=True)
    att_out = att_weights @ y_train

    # Random Fourier features for the same kernel: a layer cos(omega x + b) with frozen
    # random weights, followed by a learned linear map.
    gram = np.exp(-((x_train[:, None] - x_train[None, :]) ** 2) / (2 * bandwidth**2))
    sizes = [10, 30, 100, 300, 1000, 3000, 10000]
    repeats = 20
    errors: list[float] = []
    for size in sizes:
        err = 0.0
        for _ in range(repeats):
            omega = rng.normal(scale=1.0 / bandwidth, size=size)
            phase = rng.uniform(0.0, 2 * np.pi, size=size)
            z = math.sqrt(2.0 / size) * np.cos(np.outer(x_train, omega) + phase[None, :])
            err += float(np.mean(np.abs(z @ z.T - gram)))
        errors.append(err / repeats)
    slope = float(np.polyfit(np.log(sizes), np.log(errors), 1)[0])

    # Kernel ridge regression against ridge regression on 3000 random features.
    ridge = 1e-2
    alpha = np.linalg.solve(gram + ridge * np.eye(n_train), y_train)
    kern_test = np.exp(-((x_test[:, None] - x_train[None, :]) ** 2) / (2 * bandwidth**2))
    krr = kern_test @ alpha
    size = 3000
    omega = rng.normal(scale=1.0 / bandwidth, size=size)
    phase = rng.uniform(0.0, 2 * np.pi, size=size)
    z_train = math.sqrt(2.0 / size) * np.cos(np.outer(x_train, omega) + phase[None, :])
    z_test = math.sqrt(2.0 / size) * np.cos(np.outer(x_test, omega) + phase[None, :])
    beta = np.linalg.solve(z_train.T @ z_train + ridge * np.eye(size), z_train.T @ y_train)
    rff = z_test @ beta

    return {
        "x_train": x_train,
        "y_train": y_train,
        "x_test": x_test,
        "nw": nw,
        "attention": att_out,
        "weights": att_weights,
        "sizes": sizes,
        "errors": errors,
        "summary": {
            "n_train": n_train,
            "bandwidth": bandwidth,
            "max_abs_difference_nw_vs_attention": float(np.max(np.abs(nw - att_out))),
            "max_abs_difference_weights": float(np.max(np.abs(nw_weights - att_weights))),
            "rff_sizes": sizes,
            "rff_mean_abs_gram_error": [round(e, 5) for e in errors],
            "rff_log_log_slope": round(slope, 3),
            "rff_repeats": repeats,
            "krr_vs_rff_3000_max_abs_prediction_gap": float(np.max(np.abs(krr - rff))),
            "ridge": ridge,
        },
    }


# ---------------------------------------------------------------------------
# Gradient boosting and residual networks
# ---------------------------------------------------------------------------


@dataclass
class TreeNode:
    leaf_value: float | None = None
    threshold: float = 0.0
    left: TreeNode | None = None
    right: TreeNode | None = None

    def predict(self, x: Array) -> Array:
        if self.leaf_value is not None:
            return np.full(x.shape, self.leaf_value)
        assert self.left is not None and self.right is not None
        out = np.empty_like(x)
        mask = x <= self.threshold
        out[mask] = self.left.predict(x[mask])
        out[~mask] = self.right.predict(x[~mask])
        return out


def fit_tree(x: Array, r: Array, depth: int, min_leaf: int = 5) -> TreeNode:
    """Least-squares regression tree on one feature, exhaustive split search."""
    if depth == 0 or x.size < 2 * min_leaf:
        return TreeNode(leaf_value=float(r.mean()))
    order = np.argsort(x)
    xs, rs = x[order], r[order]
    csum = np.cumsum(rs)
    csq = np.cumsum(rs**2)
    total, total_sq, n = csum[-1], csq[-1], xs.size
    best, best_i = math.inf, -1
    for i in range(min_leaf, n - min_leaf + 1):
        if xs[i - 1] == xs[i]:
            continue
        left_sse = csq[i - 1] - csum[i - 1] ** 2 / i
        right_sse = (total_sq - csq[i - 1]) - (total - csum[i - 1]) ** 2 / (n - i)
        if left_sse + right_sse < best:
            best, best_i = left_sse + right_sse, i
    if best_i < 0:
        return TreeNode(leaf_value=float(r.mean()))
    threshold = 0.5 * (xs[best_i - 1] + xs[best_i])
    mask = x <= threshold
    return TreeNode(
        threshold=float(threshold),
        left=fit_tree(x[mask], r[mask], depth - 1, min_leaf),
        right=fit_tree(x[~mask], r[~mask], depth - 1, min_leaf),
    )


def gradient_boosting(
    x: Array, y: Array, grid: Array, rounds: int, shrinkage: float, depth: int
) -> tuple[list[Array], list[float]]:
    """L2 gradient boosting: each tree is fitted to the current residual."""
    f_train = np.full_like(y, y.mean())
    f_grid = np.full_like(grid, y.mean())
    stages, mse = [f_grid.copy()], [float(np.mean((y - f_train) ** 2))]
    for _ in range(rounds):
        tree = fit_tree(x, y - f_train, depth)
        f_train = f_train + shrinkage * tree.predict(x)
        f_grid = f_grid + shrinkage * tree.predict(grid)
        stages.append(f_grid.copy())
        mse.append(float(np.mean((y - f_train) ** 2)))
    return stages, mse


@dataclass
class ResNet:
    """h0 = U x + c; h_l = h_{l-1} + V_l tanh(W_l h_{l-1} + b_l); y = w.h_L + beta."""

    u: Array
    c: Array
    w_blocks: list[Array]
    b_blocks: list[Array]
    v_blocks: list[Array]
    w_out: Array
    beta: Array
    adam: dict[str, list[Array]] = field(default_factory=dict)

    @classmethod
    def create(cls, width: int, hidden: int, blocks: int, rng: np.random.Generator) -> ResNet:
        return cls(
            u=rng.normal(scale=1.0, size=width),
            c=rng.normal(scale=0.5, size=width),
            w_blocks=[
                rng.normal(scale=1.0 / math.sqrt(width), size=(hidden, width))
                for _ in range(blocks)
            ],
            b_blocks=[rng.normal(scale=0.5, size=hidden) for _ in range(blocks)],
            v_blocks=[
                rng.normal(scale=0.1 / math.sqrt(hidden), size=(width, hidden))
                for _ in range(blocks)
            ],
            w_out=rng.normal(scale=1.0 / math.sqrt(width), size=width),
            beta=np.zeros(1),
        )

    def params(self) -> dict[str, Array]:
        out: dict[str, Array] = {"u": self.u, "c": self.c, "w_out": self.w_out, "beta": self.beta}
        for i, (w, b, v) in enumerate(
            zip(self.w_blocks, self.b_blocks, self.v_blocks, strict=True)
        ):
            out[f"w{i}"], out[f"b{i}"], out[f"v{i}"] = w, b, v
        return out

    def stream(self, x: Array, depth: int | None = None) -> tuple[list[Array], list[Array]]:
        """Residual stream h_0..h_depth and hidden activations of each block."""
        depth = len(self.w_blocks) if depth is None else depth
        h = x[:, None] * self.u[None, :] + self.c[None, :]
        hs, acts = [h], []
        for i in range(depth):
            a = np.tanh(h @ self.w_blocks[i].T + self.b_blocks[i][None, :])
            h = h + a @ self.v_blocks[i].T
            hs.append(h)
            acts.append(a)
        return hs, acts

    def readouts(self, x: Array) -> list[Array]:
        hs, _ = self.stream(x)
        return [h @ self.w_out + self.beta[0] for h in hs]

    def gradients(self, x: Array, y: Array, depth: int) -> tuple[float, dict[str, Array]]:
        hs, acts = self.stream(x, depth)
        pred = hs[-1] @ self.w_out + self.beta[0]
        n = y.size
        resid = pred - y
        loss = float(np.mean(resid**2))
        dpred = 2.0 * resid / n
        grads: dict[str, Array] = {
            "w_out": hs[-1].T @ dpred,
            "beta": np.array([dpred.sum()]),
        }
        dh = dpred[:, None] * self.w_out[None, :]
        for i in reversed(range(depth)):
            a = acts[i]
            grads[f"v{i}"] = dh.T @ a
            da = dh @ self.v_blocks[i]
            dz = da * (1.0 - a**2)
            grads[f"w{i}"] = dz.T @ hs[i]
            grads[f"b{i}"] = dz.sum(axis=0)
            dh = dh + dz @ self.w_blocks[i]
        grads["u"] = (dh * x[:, None]).sum(axis=0)
        grads["c"] = dh.sum(axis=0)
        return loss, grads

    def train(
        self, x: Array, y: Array, depth: int, names: Sequence[str], steps: int, lr: float
    ) -> float:
        """Adam on the named parameters only; the rest stay fixed."""
        params = self.params()
        state = {name: [np.zeros_like(params[name]), np.zeros_like(params[name])] for name in names}
        b1, b2, eps = 0.9, 0.999, 1e-8
        loss = math.inf
        for t in range(1, steps + 1):
            loss, grads = self.gradients(x, y, depth)
            for name in names:
                m, v = state[name]
                g = grads[name]
                m *= b1
                m += (1 - b1) * g
                v *= b2
                v += (1 - b2) * g**2
                m_hat = m / (1 - b1**t)
                v_hat = v / (1 - b2**t)
                params[name] -= lr * m_hat / (np.sqrt(v_hat) + eps)
        return loss


def check_gradients(rng: np.random.Generator) -> float:
    """Largest relative error between backpropagation and central differences."""
    net = ResNet.create(width=3, hidden=4, blocks=2, rng=rng)
    x = rng.uniform(-1, 1, size=7)
    y = rng.normal(size=7)
    _, grads = net.gradients(x, y, depth=2)
    worst = 0.0
    params = net.params()
    for name, value in params.items():
        flat = value.reshape(-1)
        for idx in range(flat.size):
            old = flat[idx]
            flat[idx] = old + 1e-6
            up, _ = net.gradients(x, y, 2)
            flat[idx] = old - 1e-6
            down, _ = net.gradients(x, y, 2)
            flat[idx] = old
            numeric = (up - down) / 2e-6
            analytic = grads[name].reshape(-1)[idx]
            worst = max(worst, abs(numeric - analytic) / max(1e-8, abs(numeric) + abs(analytic)))
    return worst


def boosting_residual_experiment(rng: np.random.Generator) -> dict[str, Any]:
    n = 200
    x = np.sort(rng.uniform(-3.0, 3.0, size=n))
    truth = np.sin(2.0 * x) + 0.3 * x
    y = truth + rng.normal(scale=0.15, size=n)
    grid = np.linspace(-3.0, 3.0, 400)
    rounds, shrinkage, depth = 40, 0.3, 2
    gb_stages, gb_mse = gradient_boosting(x, y, grid, rounds, shrinkage, depth)

    width, hidden, blocks = 8, 3, 8
    init_seed = int(rng.integers(0, 2**31 - 1))

    end_to_end = ResNet.create(width, hidden, blocks, np.random.default_rng(init_seed))
    names_all = list(end_to_end.params())
    e2e_loss = end_to_end.train(x, y, blocks, names_all, steps=6000, lr=0.01)
    e2e_mse = [float(np.mean((y - r) ** 2)) for r in end_to_end.readouts(x)]

    stagewise = ResNet.create(width, hidden, blocks, np.random.default_rng(init_seed))
    stagewise.train(x, y, 0, ["u", "c", "w_out", "beta"], steps=3000, lr=0.02)
    for i in range(blocks):
        stagewise.train(x, y, i + 1, [f"w{i}", f"b{i}", f"v{i}"], steps=2000, lr=0.01)
    sw_mse = [float(np.mean((y - r) ** 2)) for r in stagewise.readouts(x)]

    return {
        "x": x,
        "y": y,
        "grid": grid,
        "truth_grid": np.sin(2.0 * grid) + 0.3 * grid,
        "gb_stages": gb_stages,
        "e2e_readouts": end_to_end.readouts(grid),
        "sw_readouts": stagewise.readouts(grid),
        "summary": {
            "n": n,
            "noise_sd": 0.15,
            "target": "sin(2x) + 0.3x on [-3, 3]",
            "noise_variance": 0.0225,
            "boosting": {
                "rounds": rounds,
                "shrinkage": shrinkage,
                "tree_depth": depth,
                "train_mse_by_round": [round(v, 4) for v in gb_mse],
            },
            "resnet": {
                "width": width,
                "hidden": hidden,
                "blocks": blocks,
                "activation": "tanh",
                "optimiser": "Adam, full batch",
            },
            "end_to_end": {
                "steps": 6000,
                "lr": 0.01,
                "final_loss": round(e2e_loss, 4),
                "train_mse_by_readout": [round(v, 4) for v in e2e_mse],
            },
            "block_by_block": {
                "lift_and_readout_steps": 3000,
                "steps_per_block": 2000,
                "train_mse_by_readout": [round(v, 4) for v in sw_mse],
            },
        },
    }


# ---------------------------------------------------------------------------
# Bill of materials
# ---------------------------------------------------------------------------

COLUMNS: list[tuple[str, str]] = [
    ("Feature map", "Learned embedding or lift"),
    ("Feature map", "Fixed basis (splines, kernel, random, positional)"),
    ("Feature map", "Split indicators"),
    ("Within a position", "Linear map"),
    ("Within a position", "Pointwise nonlinearity or link"),
    ("Within a position", "Gate (elementwise product)"),
    ("Across positions", "Convolution"),
    ("Across positions", "Recurrence or state space"),
    ("Across positions", "Attention"),
    ("Across positions", "Pooling, Fourier or dense mixing"),
    ("Across positions", "Graph message passing"),
    ("Across positions", "Mixing over training rows"),
    ("Joins", "Composition (depth)"),
    ("Joins", "Sum (residual, additive, stagewise)"),
    ("Joins", "Average (ensemble)"),
    ("Joins", "Routing (hard or soft)"),
    ("Joins", "Normalisation"),
]
COL = {name: i for i, (_, name) in enumerate(COLUMNS)}

LIFT, BASIS, SPLITS = "Learned embedding or lift", COLUMNS[1][1], "Split indicators"
LINEAR, NONLIN, GATE = "Linear map", "Pointwise nonlinearity or link", COLUMNS[5][1]
CONV, REC, ATT, POOL = "Convolution", "Recurrence or state space", "Attention", COLUMNS[9][1]
GRAPH, ROWS = "Graph message passing", "Mixing over training rows"
DEPTH, SUM, AVG, ROUTE, NORM = (
    COLUMNS[12][1],
    COLUMNS[13][1],
    COLUMNS[14][1],
    COLUMNS[15][1],
    "Normalisation",
)

TRANSFORMER = [LIFT, BASIS, LINEAR, NONLIN, ATT, DEPTH, SUM, NORM]

MODELS: list[tuple[str, int, str, list[str]]] = [
    ("Logistic regression", 1958, "classical", [LINEAR, NONLIN]),
    ("k-nearest neighbours", 1967, "classical", [ROWS]),
    ("Decision tree (CART)", 1984, "classical", [SPLITS, LINEAR, DEPTH, ROUTE]),
    ("Generalised additive model", 1986, "classical", [BASIS, LINEAR, NONLIN, SUM]),
    ("Multilayer perceptron", 1986, "neural", [LIFT, LINEAR, NONLIN, DEPTH]),
    ("Mixture of experts", 1991, "classical", [LINEAR, NONLIN, ROUTE]),
    ("Support vector machine", 1995, "classical", [BASIS, LINEAR, ROWS]),
    ("LSTM", 1997, "neural", [LIFT, LINEAR, NONLIN, GATE, REC, DEPTH, SUM]),
    ("LeNet-5", 1998, "neural", [LINEAR, NONLIN, CONV, POOL, DEPTH]),
    ("Random forest", 2001, "classical", [SPLITS, LINEAR, DEPTH, AVG, ROUTE]),
    ("Gradient boosting", 2001, "classical", [SPLITS, LINEAR, DEPTH, SUM, ROUTE]),
    ("Random features", 2007, "classical", [BASIS, LINEAR, NONLIN]),
    ("RNN with attention", 2015, "neural", [LIFT, LINEAR, NONLIN, GATE, REC, ATT, DEPTH, SUM]),
    ("ResNet", 2016, "neural", [LIFT, LINEAR, NONLIN, CONV, POOL, DEPTH, SUM, NORM]),
    ("Transformer", 2017, "neural", TRANSFORMER),
    ("Graph convolutional network", 2017, "neural", [LIFT, LINEAR, NONLIN, GRAPH, DEPTH]),
    ("MLP-Mixer", 2021, "neural", [LIFT, LINEAR, NONLIN, POOL, DEPTH, SUM, NORM]),
    ("FNet", 2021, "neural", [LIFT, LINEAR, NONLIN, POOL, DEPTH, SUM, NORM]),
    ("Switch Transformer", 2021, "neural", [LIFT, LINEAR, NONLIN, ATT, DEPTH, SUM, ROUTE, NORM]),
    ("PoolFormer", 2022, "neural", [LIFT, LINEAR, NONLIN, POOL, DEPTH, SUM, NORM]),
    ("ConvNeXt", 2022, "neural", [LIFT, LINEAR, NONLIN, CONV, POOL, DEPTH, SUM, NORM]),
    ("TabPFN", 2023, "neural", [LIFT, LINEAR, NONLIN, ATT, ROWS, DEPTH, SUM, NORM]),
    ("Mamba", 2023, "neural", [LIFT, LINEAR, NONLIN, GATE, CONV, REC, DEPTH, SUM, NORM]),
    (
        "Jamba",
        2024,
        "neural",
        [LIFT, LINEAR, NONLIN, GATE, CONV, REC, ATT, DEPTH, SUM, ROUTE, NORM],
    ),
    ("Kolmogorov-Arnold network", 2024, "neural", [BASIS, LINEAR, NONLIN, DEPTH, SUM]),
]


def bill_of_materials() -> tuple[Array, dict[str, Any]]:
    matrix = np.zeros((len(MODELS), len(COLUMNS)))
    for r, (_, _, _, parts) in enumerate(MODELS):
        for part in parts:
            matrix[r, COL[part]] = 1.0
    first_year: dict[str, int] = {}
    first_model: dict[str, str] = {}
    for c, (_, name) in enumerate(COLUMNS):
        rows = [r for r in range(len(MODELS)) if matrix[r, c] > 0]
        r0 = min(rows, key=lambda r: MODELS[r][1])
        first_year[name], first_model[name] = MODELS[r0][1], MODELS[r0][0]
    latest_new = max(first_year.values())
    counts = {MODELS[r][0]: int(matrix[r].sum()) for r in range(len(MODELS))}
    summary = {
        "n_models": len(MODELS),
        "n_columns": len(COLUMNS),
        "first_year_by_column": first_year,
        "first_model_by_column": first_model,
        "latest_year_a_column_first_appears": latest_new,
        "models_after_that_year": [m[0] for m in MODELS if m[1] > latest_new],
        "components_per_model": counts,
        "max_components": int(matrix.sum(axis=1).max()),
        "min_components": int(matrix.sum(axis=1).min()),
        "column_usage": {name: int(matrix[:, c].sum()) for c, (_, name) in enumerate(COLUMNS)},
    }
    return matrix, summary


# ---------------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------------


def new_figure(profile: FigureProfile) -> Any:
    figure_module = import_module("matplotlib.figure")
    return figure_module.Figure(figsize=(profile.width_inches, profile.height_inches))


def is_print(profile: FigureProfile) -> bool:
    return profile.format == "pdf"


def draw_general_block(profile: FigureProfile) -> Any:
    patches = import_module("matplotlib.patches")
    fig = new_figure(profile)
    ax = fig.add_axes((0.0, 0.0, 1.0, 1.0))
    ax.set_xlim(0, 100)
    pr = is_print(profile)
    ax.set_ylim(0, 60 if profile.show_title else 53)
    ax.axis("off")
    fs = profile.font_points
    small = fs - (1.5 if pr else 1.0)

    def box(
        x: float,
        y: float,
        w: float,
        h: float,
        text: str,
        face: str,
        size: float = fs,
        weight: str = "normal",
    ) -> None:
        ax.add_patch(
            patches.FancyBboxPatch(
                (x, y),
                w,
                h,
                boxstyle="round,pad=0.25,rounding_size=1.2",
                linewidth=0.8,
                edgecolor=INK,
                facecolor=face,
            )
        )
        ax.text(
            x + w / 2,
            y + h / 2,
            text,
            ha="center",
            va="center",
            fontsize=size,
            color=INK,
            weight=weight,
            linespacing=1.15,
        )

    def arrow(x0: float, x1: float, y: float) -> None:
        ax.annotate(
            "",
            xy=(x1, y),
            xytext=(x0, y),
            arrowprops={
                "arrowstyle": "-|>",
                "color": INK,
                "lw": 0.9,
                "shrinkA": 0,
                "shrinkB": 0,
                "mutation_scale": 8,
            },
        )

    if profile.show_title:
        ax.text(
            50,
            58.5,
            "One block, five slots",
            ha="center",
            va="top",
            fontsize=fs + 1,
            weight="bold",
            color=INK,
        )

    y0, h = 36.0, 8.0
    mid = y0 + h / 2
    ax.add_patch(
        patches.FancyBboxPatch(
            (24.0, 31.5),
            56.0,
            19.0,
            boxstyle="round,pad=0.3,rounding_size=2",
            linewidth=1.0,
            edgecolor=GREY,
            facecolor=PAPER,
            linestyle=(0, (4, 2)),
        )
    )
    ax.text(
        52.0,
        33.6,
        "repeated L times",
        ha="center",
        va="center",
        fontsize=small,
        color=GREY,
        style="italic",
    )
    box(0.6, y0, 9.4, h, "Input\nn \u00d7 d", "white", size=small)
    box(12.0, y0, 9.6, h, "Feature\nmap", "#e6f0fa", size=small)
    box(26.0, y0, 4.6, h, "N", "white", size=small)
    box(32.6, y0, 12.0, h, "Mix across\npositions", "#fdebd3", size=small)
    box(46.6, y0 + 2.0, 3.8, 4.0, "+", "white", size=fs, weight="bold")
    box(52.4, y0, 4.6, h, "N", "white", size=small)
    box(59.0, y0, 12.0, h, "Mix within\na position", "#e0f2f1", size=small)
    box(73.0, y0 + 2.0, 3.8, 4.0, "+", "white", size=fs, weight="bold")
    box(83.0, y0, 10.4, h, "Readout", "#ede9fe", size=small)
    ax.text(97.6, mid, "ŷ", ha="center", va="center", fontsize=fs + 1, color=INK)
    for x_a, x_b in [
        (10.3, 11.7),
        (21.9, 25.7),
        (30.9, 32.3),
        (44.9, 46.3),
        (50.7, 52.1),
        (57.3, 58.7),
        (71.3, 72.7),
        (77.1, 82.7),
        (93.7, 96.4),
    ]:
        arrow(x_a, x_b, mid)
    # Skip connections, drawn above the row.
    top = 47.5
    ax.plot([24.8, 24.8, 48.5, 48.5], [mid, top, top, y0 + 6.3], color=BLUE, lw=1.0)
    ax.plot([51.5, 51.5, 74.9, 74.9], [mid, top, top, y0 + 6.3], color=BLUE, lw=1.0)
    ax.text(
        36.6,
        top + 1.3,
        "skip connection",
        ha="center",
        va="bottom",
        fontsize=small - 0.5,
        color=BLUE,
    )

    if pr:
        bins = [
            ("Feature map", "embedding\nsplines, kernel\nsplit indicators\nrandom features"),
            (
                "Across positions",
                "pooling, Fourier\nconvolution\nstate space\nattention, graph\ntraining rows",
            ),
            ("Within a position", "linear, MLP\ngated MLP\nexperts, router\nsplines"),
            ("Joins", "sum, product\nrouting\naverage\nnormalisation"),
            ("Sharing", "positions\ntime steps\ngraph nodes\nset items\nlayers"),
        ]
    else:
        bins = [
            (
                "Feature map",
                "learned embedding\nsplines or kernel\nsplit indicators\nrandom features",
            ),
            (
                "Across positions",
                "none, pooling, Fourier\nconvolution\nrecurrence, state space\n"
                "attention, graph\ntraining rows",
            ),
            (
                "Within a position",
                "linear map\nMLP, gated MLP\nexperts with a router\nsplines on edges",
            ),
            (
                "Joins",
                "sum (residuals,\nboosting)\nproduct (gates)\nrouting, average\nnormalisation",
            ),
            (
                "Sharing",
                "across positions\nacross time\nacross graph nodes\nacross set items\n"
                "across layers",
            ),
        ]
    faces = ["#e6f0fa", "#fdebd3", "#e0f2f1", "#eef2f7", "#ede9fe"]
    width, gap = 18.8, 1.3
    for k, ((head, body), face) in enumerate(zip(bins, faces, strict=True)):
        x0 = 0.6 + k * (width + gap)
        ax.add_patch(
            patches.FancyBboxPatch(
                (x0, 1.5),
                width,
                22.5,
                boxstyle="round,pad=0.25,rounding_size=1.2",
                linewidth=0.7,
                edgecolor=GREY,
                facecolor=face,
            )
        )
        ax.text(
            x0 + width / 2,
            22.6,
            head,
            ha="center",
            va="top",
            fontsize=small + 0.5,
            weight="bold",
            color=INK,
        )
        ax.text(
            x0 + width / 2,
            18.4,
            body,
            ha="center",
            va="top",
            fontsize=small,
            color=INK,
            linespacing=1.4,
        )
    ax.text(
        50,
        27.4,
        "pieces that fit each slot",
        ha="center",
        va="center",
        fontsize=small,
        color=GREY,
        style="italic",
    )
    return fig


def draw_token_mixers(
    panels: list[MixerPanel], ranks: dict[str, Any]
) -> Callable[[FigureProfile], Any]:
    def draw(profile: FigureProfile) -> Any:
        fig = new_figure(profile)
        fs = profile.font_points
        top = 0.86 if profile.show_title else 0.93
        grid = fig.add_gridspec(
            2, 4, left=0.02, right=0.98, bottom=0.03, top=top, wspace=0.12, hspace=0.42
        )
        for idx, panel in enumerate(panels):
            ax = fig.add_subplot(grid[idx // 4, idx % 4])
            m = panel.matrix
            lim = float(np.max(np.abs(m))) or 1.0
            ax.imshow(m, cmap="RdBu_r", vmin=-lim, vmax=lim, interpolation="nearest")
            ax.set_xticks([])
            ax.set_yticks([])
            for spine in ax.spines.values():
                spine.set_linewidth(0.5)
                spine.set_color(GREY)
            ax.set_title(
                f"{panel.title}\n{panel.subtitle}",
                fontsize=fs - (1.5 if is_print(profile) else 1),
                color=INK,
                pad=3,
                linespacing=1.1,
            )
            if panel.key in ranks:
                ax.text(
                    0.96,
                    0.95,
                    f"block rank {ranks[panel.key]}",
                    transform=ax.transAxes,
                    ha="right",
                    va="top",
                    fontsize=fs - (1.5 if is_print(profile) else 1),
                    color=INK,
                )
            if panel.key in ranks:
                n = m.shape[0]
                h = n // 2
                rect = import_module("matplotlib.patches").Rectangle(
                    (-0.5, h - 0.5), h, h, fill=False, edgecolor=INK, lw=0.8, linestyle="--"
                )
                ax.add_patch(rect)
        if profile.show_title:
            fig.suptitle(
                "Every way of mixing positions is an n \u00d7 n matrix",
                fontsize=fs + 1,
                weight="bold",
                y=0.985,
            )
        return fig

    return draw


def draw_kernel_attention(exp: dict[str, Any]) -> Callable[[FigureProfile], Any]:
    def draw(profile: FigureProfile) -> Any:
        fig = new_figure(profile)
        fs = profile.font_points
        top = 0.80 if profile.show_title else 0.90
        pr = is_print(profile)
        grid = fig.add_gridspec(
            1,
            3,
            left=0.11 if pr else 0.085,
            right=0.985,
            bottom=0.2 if pr else 0.17,
            top=top,
            wspace=0.5 if pr else 0.42,
            width_ratios=[1.15, 1.0, 1.0],
        )
        ax1 = fig.add_subplot(grid[0])
        ax1.scatter(
            exp["x_train"],
            exp["y_train"],
            s=6 if is_print(profile) else 12,
            color=GREY,
            zorder=3,
            label="training rows",
        )
        ax1.plot(exp["x_test"], exp["nw"], color=BLUE, lw=2.6, label="kernel smoother")
        ax1.plot(
            exp["x_test"],
            exp["attention"],
            color=ORANGE,
            lw=1.0,
            ls="--",
            label="softmax attention",
        )
        ax1.set_xlabel("x")
        ax1.set_ylabel("prediction")
        ax1.legend(frameon=False, fontsize=fs - 1.5, loc="upper right", handlelength=1.5)
        if pr:
            ax1.get_legend().remove()
        ax1.set_title(
            "(a) Two names" if pr else "(a) Same curve, two names", fontsize=fs, loc="left"
        )

        ax2 = fig.add_subplot(grid[1])
        w = exp["weights"]
        ax2.imshow(
            w,
            aspect="auto",
            cmap="Blues",
            interpolation="nearest",
            extent=(0.5, w.shape[1] + 0.5, 1.0, 0.0),
        )
        ax2.set_xlabel("training row" if pr else "training row (sorted by x)")
        ax2.set_ylabel("query x")
        ax2.set_title("(b) Weights" if pr else "(b) Attention weights", fontsize=fs, loc="left")

        ax3 = fig.add_subplot(grid[2])
        ax3.loglog(
            exp["sizes"], exp["errors"], "o-", color=TEAL, ms=3, lw=1.2, label="random features"
        )
        ref = exp["errors"][0] * (np.asarray(exp["sizes"]) / exp["sizes"][0]) ** -0.5
        ax3.loglog(exp["sizes"], ref, color=GREY, lw=0.8, ls=":", label="slope \u22121/2")
        ax3.set_xlabel("frozen random units D")
        ax3.set_ylabel("mean kernel error")
        ax3.legend(frameon=False, fontsize=fs - 1.5, loc="lower left")
        ax3.set_title(
            "(c) Frozen layer" if pr else "(c) Frozen random layer", fontsize=fs, loc="left"
        )
        if pr:
            ax3.set_xlabel("frozen units D")
        for ax in (ax1, ax2, ax3):
            ax.tick_params(labelsize=fs - 1)
            for side in ("top", "right"):
                ax.spines[side].set_visible(False)
        if profile.show_title:
            fig.suptitle(
                "A kernel smoother is attention over the training rows",
                fontsize=fs + 1,
                weight="bold",
                y=0.98,
            )
        return fig

    return draw


def draw_boosting_residual(exp: dict[str, Any]) -> Callable[[FigureProfile], Any]:
    cmap = import_module("matplotlib").colormaps["viridis"]

    def draw(profile: FigureProfile) -> Any:
        fig = new_figure(profile)
        fs = profile.font_points
        top = 0.80 if profile.show_title else 0.90
        pr = is_print(profile)
        grid = fig.add_gridspec(
            1,
            3,
            left=0.1 if pr else 0.065,
            right=0.99,
            bottom=0.2 if pr else 0.17,
            top=top,
            wspace=0.12,
        )
        axes = [fig.add_subplot(grid[i]) for i in range(3)]
        for ax in axes[1:]:
            ax.sharey(axes[0])
        grid_x = exp["grid"]
        panels = [
            (
                "(a) Boosting" if pr else "(a) Gradient boosting",
                exp["gb_stages"],
                [0, 1, 3, 10, 40],
                "round",
            ),
            (
                "(b) End to end" if pr else "(b) Residual net, end to end",
                exp["e2e_readouts"],
                list(range(len(exp["e2e_readouts"]))),
                "block",
            ),
            (
                "(c) Block by block" if pr else "(c) Same net, block by block",
                exp["sw_readouts"],
                list(range(len(exp["sw_readouts"]))),
                "block",
            ),
        ]
        for ax, (title, stages, picks, unit) in zip(axes, panels, strict=True):
            ax.scatter(
                exp["x"], exp["y"], s=2 if is_print(profile) else 4, color="#cbd5e0", zorder=1
            )
            for k, idx in enumerate(picks):
                colour = cmap(0.1 + 0.8 * k / max(1, len(picks) - 1))
                label = f"{unit} {idx}" if (k in (0, len(picks) - 1) or unit == "round") else None
                ax.plot(
                    grid_x,
                    stages[idx],
                    color=colour,
                    lw=1.1 if k < len(picks) - 1 else 1.8,
                    label=label,
                    zorder=2 + k,
                )
            ax.plot(grid_x, exp["truth_grid"], color=INK, lw=0.6, ls=":", zorder=10)
            ax.set_title(title, fontsize=fs, loc="left")
            ax.set_xlabel("x")
            ax.tick_params(labelsize=fs - 1)
            ax.set_ylim(-2.6, 2.6)
            for side in ("top", "right"):
                ax.spines[side].set_visible(False)
            ax.legend(frameon=False, fontsize=fs - 2, loc="upper left", handlelength=1.2, ncol=1)
        axes[0].set_ylabel("readout" if pr else "readout of the running sum")
        for ax in axes[1:]:
            ax.tick_params(labelleft=False)
        if profile.show_title:
            fig.suptitle(
                "Boosting and residual networks share the sum",
                fontsize=fs + 1,
                weight="bold",
                y=0.98,
            )
        return fig

    return draw


def draw_bill(matrix: Array) -> Callable[[FigureProfile], Any]:
    def draw(profile: FigureProfile) -> Any:
        fig = new_figure(profile)
        fs = profile.font_points
        pr = is_print(profile)
        ax = fig.add_axes((0.30, 0.06, 0.645, 0.76) if not pr else (0.33, 0.07, 0.615, 0.76))
        n_rows, n_cols = matrix.shape
        ax.set_xlim(-0.5, n_cols - 0.5)
        ax.set_ylim(n_rows - 0.5, -0.5)
        group_edges = [3, 6, 12]
        for edge in group_edges:
            ax.axvline(edge - 0.5, color=GREY, lw=0.5)
        for r in range(n_rows):
            if r % 2 == 0:
                ax.axhspan(r - 0.5, r + 0.5, color="#f1f5f9", lw=0)
        for r in range(n_rows):
            kind = MODELS[r][2]
            colour = BLUE if kind == "neural" else ORANGE
            cols = np.nonzero(matrix[r])[0]
            ax.scatter(
                cols,
                np.full(cols.shape, r),
                s=(9 if pr else 26),
                color=colour,
                zorder=3,
                linewidths=0,
            )
        ax.set_yticks(range(n_rows))
        ax.set_yticklabels([f"{m[0]} ({m[1]})" for m in MODELS], fontsize=fs - (2 if pr else 1.5))
        for label, model in zip(ax.get_yticklabels(), MODELS, strict=True):
            label.set_color(BLUE if model[2] == "neural" else ORANGE)
        ax.set_xticks(range(n_cols))
        short = [
            "Embedding",
            "Fixed basis",
            "Split indicators",
            "Linear map",
            "Nonlinearity",
            "Gate",
            "Convolution",
            "Recurrence or SSM",
            "Attention",
            "Pool, Fourier, dense",
            "Graph",
            "Training rows",
            "Depth",
            "Sum",
            "Average",
            "Routing",
            "Normalisation",
        ]
        ax.set_xticklabels(
            short, rotation=55, ha="left", rotation_mode="anchor", fontsize=fs - (2 if pr else 1.5)
        )
        heads = [
            (1.0, "feature\nmap"),
            (4.0, "within a\nposition"),
            (8.5, "across\npositions"),
            (14.0, "joins"),
        ]
        for x_head, text in heads:
            ax.text(
                x_head,
                n_rows - 0.5 + (0.9 if pr else 0.7),
                text,
                ha="center",
                va="top",
                fontsize=fs - (2 if pr else 1.5),
                color=GREY,
                style="italic",
            )
        ax.xaxis.tick_top()
        ax.tick_params(length=0)
        for spine in ax.spines.values():
            spine.set_visible(False)
        if profile.show_title:
            fig.suptitle(
                f"Bill of materials: {n_rows} named models, {n_cols} kinds of piece",
                fontsize=fs + 1,
                weight="bold",
                y=0.995,
            )
        return fig

    return draw


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def to_jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: to_jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [to_jsonable(v) for v in value]
    if isinstance(value, np.floating):
        return float(value)
    if isinstance(value, np.integer):
        return int(value)
    return value


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--no-figures", action="store_true")
    args = parser.parse_args(argv)
    out: Path = args.output_dir
    (out / "results").mkdir(parents=True, exist_ok=False)

    rng = np.random.default_rng(SEED)
    panels, mixer_summary = token_mixer_panels(16, rng)
    kern = kernel_attention_experiment(rng)
    grad_error = check_gradients(np.random.default_rng(SEED + 1))
    boost = boosting_residual_experiment(rng)
    bill, bill_summary = bill_of_materials()

    summary = {
        "seed": SEED,
        "token_mixers": mixer_summary,
        "kernel_attention": kern["summary"],
        "boosting_residual": boost["summary"],
        "gradient_check_max_relative_error": grad_error,
        "bill_of_materials": bill_summary,
    }
    (out / "results" / "summary.json").write_text(
        json.dumps(to_jsonable(summary), indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    if args.no_figures:
        return 0

    figures = out / "figures"
    figures.mkdir()
    export_pair(
        figures,
        FigureMetadata(
            "general-block",
            "One block, five slots",
            "The general block: a feature map, then L repetitions of normalise, mix across "
            "positions, add, normalise, mix within each position, add, then a readout. The "
            "boxes below list pieces that fill each slot.",
            "Diagram with a row of boxes, input, feature map, a dashed frame repeated L times "
            "holding normalisation, mixing across positions, an addition, normalisation and "
            "mixing within a position with skip connections drawn above, then a readout. Below, "
            "five boxes list the pieces for each slot: feature maps, mixers across positions, "
            "mixers within a position, joins and sharing patterns.",
            "Author's diagram.",
            "theoretical",
        ),
        draw_general_block,
        height_ratio=0.6,
    )
    ranks = mixer_summary["off_diagonal_block_rank"]
    export_pair(
        figures,
        FigureMetadata(
            "token-mixers",
            "Every way of mixing positions is an n \u00d7 n matrix",
            "Mixing matrices for 16 positions. Top row: patterns fixed before the input is "
            "seen. Bottom row: causal mixers for ordered sequences. Red positive, blue "
            "negative, each panel scaled to its own largest entry. The dashed square is the "
            "lower-left 8 \u00d7 8 block whose rank is printed.",
            "Eight heat maps of 16 by 16 matrices. Top row: average pooling minus the input, a "
            "band of three diagonals; convolution, a band of five diagonals; the real part of "
            "the Fourier transform, a dense cosine pattern; graph propagation, a sparse "
            "symmetric pattern. Bottom row, all lower triangular: a time-invariant state space "
            f"model with block rank {ranks['lti-ssm']}; a selective state space model with "
            f"block rank {ranks['selective-ssm']}; linear attention with block rank "
            f"{ranks['linear-attention']}; softmax attention with block rank "
            f"{ranks['softmax-attention']}.",
            "Computed by the author with seeded random weights.",
            "synthetic",
        ),
        draw_token_mixers(panels, ranks),
        height_ratio=0.62,
    )
    ks = kern["summary"]
    export_pair(
        figures,
        FigureMetadata(
            "kernel-attention",
            "A kernel smoother is attention over the training rows",
            "(a) A Gaussian kernel smoother (bandwidth 0.06) on 40 noisy points from a sine "
            "wave, and the same smoother computed as softmax attention with the test points as "
            "queries, the training points as keys and their labels as values. (b) The attention "
            "weights. (c) Random Fourier features: mean absolute error of the approximated "
            f"kernel matrix against the number of frozen random units, {ks['rff_repeats']} "
            "draws per size.",
            "Three panels. Left: grey training points around a sine wave with a blue curve and "
            "an orange dashed curve lying exactly on top of each other. Middle: a heat map "
            "whose bright band runs diagonally, each query weighting nearby training rows. "
            "Right: a log-log line falling from about 0.2 at 10 units to about 0.006 at "
            "10,000 units, parallel to a reference line of slope minus one half.",
            "Computed by the author on simulated data.",
            "synthetic",
        ),
        draw_kernel_attention(kern),
        height_ratio=0.42,
    )
    bs = boost["summary"]
    export_pair(
        figures,
        FigureMetadata(
            "boosting-residual",
            "Boosting and residual networks share the sum",
            "200 noisy points from sin(2x) + 0.3x (dotted). (a) Gradient boosting with "
            "depth-2 trees and shrinkage 0.3, partial sums after 0, 1, 3, 10 and 40 rounds. "
            f"(b) A residual network with {bs['resnet']['blocks']} tanh blocks (stream width "
            f"{bs['resnet']['width']}, {bs['resnet']['hidden']} hidden units per block) "
            "trained end to end, "
            "readout applied to the running sum after each block. (c) The same network, same "
            "initial weights, trained one block at a time against a fixed readout.",
            "Three panels sharing a y axis. Left: boosting curves move from a flat line toward "
            "the wavy target, step by step. Middle: the end-to-end network's intermediate "
            "readouts are far from the target and only the last one fits. Right: the "
            "block-by-block network's readouts approach the target one block after another, "
            "like the boosting curves.",
            "Computed by the author on simulated data.",
            "synthetic",
        ),
        draw_boosting_residual(boost),
        height_ratio=0.42,
    )
    export_pair(
        figures,
        FigureMetadata(
            "bill-of-materials",
            "Bill of materials",
            "Which kinds of piece each named model uses, at the resolution of this figure. "
            "Orange: classical machine learning. Blue: neural networks. Years are first "
            "publication. Columns are grouped into feature maps, mixing within a position, "
            "mixing across positions and joins.",
            f"Dot matrix with {len(MODELS)} models as rows, ordered by year from logistic "
            "regression (1958) "
            "to the Kolmogorov-Arnold network (2024), and 17 kinds of piece as columns. "
            "Classical models use few columns, mostly linear maps, split indicators, sums, "
            "averages and routing. Neural models after 2016 share a core of embedding, linear "
            "map, nonlinearity, depth, sum and normalisation, and differ mainly in the "
            "across-positions columns.",
            "Author's classification of the cited papers.",
            "theoretical",
        ),
        draw_bill(bill),
        height_ratio=0.95,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
