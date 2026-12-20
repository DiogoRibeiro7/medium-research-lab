"""Deterministic CPU validation-only neural benchmark on verified load windows.

No function in the validation runner constructs holdout forecast days. The
raw source audit still verifies the full registered vintage. All fitting uses
2016-2021, and all model selection uses only 2022-2023.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import resource
import statistics
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import cast

import numpy as np
import torch
from baselines import arrays, calendar, metrics, split_days
from models import (
    CNNConfig,
    Member,
    Mode,
    Pair,
    batch_permutation,
    joint_update,
    member_update,
    parameter_count,
    seeded_pair,
    seeded_single,
    single_update,
    training_plan,
)
from numpy.typing import NDArray
from source_data import load_materialised_panel
from torch import Tensor
from torch.optim import Adam
from windows import COUNTRIES, ForecastDay, Panel

STUDY = Path(__file__).resolve().parent
Array = NDArray[np.float64]
MODES: tuple[Mode, ...] = (
    "single",
    "independent",
    "alternating-zero",
    "cooperative",
    "joint-fusion",
)


@dataclass(frozen=True)
class Tensors:
    """One chronologically ordered split with immutable origins and actual MW."""

    origins: tuple[int, ...]
    history: Tensor
    calendar: Tensor
    target: Tensor
    actual_mw: Array

    def __len__(self) -> int:
        return len(self.origins)


@dataclass(frozen=True)
class Prepared:
    train: Tensors
    validation: Tensors
    scales: Array
    rejected_train: int
    rejected_validation: int


@dataclass(frozen=True)
class Settings:
    epochs: int
    block_epochs: int
    batch_size: int
    learning_rate: float
    inference_batch_size: int = 128

    def __post_init__(self) -> None:
        if min(self.epochs, self.block_epochs, self.batch_size, self.inference_batch_size) < 1:
            raise ValueError("positive training and batch sizes required")
        if not math.isfinite(self.learning_rate) or self.learning_rate <= 0:
            raise ValueError("positive finite learning rate required")


@dataclass(frozen=True)
class Run:
    label: str
    mode: Mode
    width: int
    seed: int
    epochs: int
    block_epochs: int
    batch_size: int
    learning_rate: float
    parameters: int
    member_updates: tuple[int, ...]
    optimizer_calls: int
    training_examples_per_member: tuple[int, ...]
    encoder_forward_examples: int
    head_forward_examples: int
    approx_training_macs: int
    approx_inference_macs: int
    training_seconds: float
    inference_seconds: float
    final_member_epoch_mse: tuple[float, ...]
    validation_mae: float
    validation_metrics: dict[str, object]
    prediction_sha256: str


def _tensor_split(days: list[ForecastDay], scales: Array) -> Tensors:
    h, y = arrays(days)
    origins = tuple(day.origin for day in days)
    return Tensors(
        origins=origins,
        history=torch.from_numpy(np.ascontiguousarray(h / scales, dtype=np.float32)),
        calendar=torch.from_numpy(
            np.ascontiguousarray(
                np.stack([calendar(origin) for origin in origins]), dtype=np.float32
            )
        ),
        target=torch.from_numpy(np.ascontiguousarray(y / scales, dtype=np.float32)),
        actual_mw=y,
    )


def prepare(panel: Panel) -> Prepared:
    """Prepare only the predefined train/validation splits and train-only scales."""
    train, rejected_train = split_days(panel, 2016, 2022)
    validation, rejected_val = split_days(panel, 2022, 2024)
    _, train_targets = arrays(train)
    scales = np.asarray(np.mean(np.abs(train_targets), axis=(0, 1)), dtype=np.float64)
    if np.any(~np.isfinite(scales)) or np.any(scales <= 0):
        raise ValueError("invalid training-only country scales")
    return Prepared(
        _tensor_split(train, scales),
        _tensor_split(validation, scales),
        scales,
        rejected_train,
        rejected_val,
    )


def forward_macs(config: CNNConfig) -> tuple[int, int]:
    """Approximate encoder/head MACs per example, ignoring activation/pool overhead."""
    w, e, h = config.width, config.embedding, config.head_width
    encoder = 168 * (5 * 4 * w + 2 * 5 * w * w) + 21 * w * e
    head = (2 * e + 4) * h + h * 96
    return encoder, head


def approx_training_macs(config: CNNConfig, mode: Mode, examples_per_member: int) -> int:
    """Forward plus an approximate two forward-equivalents backward per active member.

    One additional encoder forward per active example is required in cooperation.
    Joint fusion computes both encoders once and backpropagates their accumulated
    gradients; this is a layer-MAC proxy, not a measured FLOP count.
    """
    encoder, head = forward_macs(config)
    members = 1 if mode == "single" else 2
    active_examples = members * examples_per_member
    return active_examples * (3 * (encoder + head) + (encoder if mode == "cooperative" else 0))


def compute_match_epochs(config: CNNConfig, cooperative_epochs: int) -> int:
    """Ceiling of the estimated same-example cooperative to independent budget."""
    numerator = approx_training_macs(config, "cooperative", cooperative_epochs)
    denominator = approx_training_macs(config, "independent", 1)
    return (numerator + denominator - 1) // denominator


def matching_single_width(config: CNNConfig) -> int:
    """Choose the closest allocated-parameter single CNN; ties prefer smaller width."""
    target = parameter_count(seeded_pair(config, "cooperative", 0))
    return min(
        range(config.width, 3 * config.width + 1),
        key=lambda w: (
            abs(
                parameter_count(seeded_single(CNNConfig(w, config.embedding, config.head_width), 0))
                - target
            ),
            w,
        ),
    )


def fit_validation(
    data: Prepared,
    config: CNNConfig,
    mode: Mode,
    seed: int,
    settings: Settings,
    label: str,
) -> Run:
    """Train one model/control with exact matched active-member batch streams."""
    train, val = data.train, data.validation
    if not len(train) or not len(val):
        raise ValueError("nonempty train and validation required")
    optimizers: tuple[Adam, ...]
    if mode == "single":
        model: Member | Pair = seeded_single(config, seed)
        optimizers = (Adam(model.parameters(), lr=settings.learning_rate),)
        members = 1
    else:
        model = seeded_pair(config, mode, seed)
        optimizers = (
            (Adam(model.parameters(), lr=settings.learning_rate),)
            if mode == "joint-fusion"
            else (
                Adam(model.first.parameters(), lr=settings.learning_rate),
                Adam(model.second.parameters(), lr=settings.learning_rate),
            )
        )
        members = 2

    updates = [0] * members
    examples = [0] * members
    final_losses = [0.0] * members
    calls = encoder_forwards = head_forwards = 0
    start = time.perf_counter()
    for epoch in training_plan(mode, settings.epochs, settings.block_epochs):
        permutation = batch_permutation(len(train), seed, epoch.data_epoch)
        losses = [0.0] * members
        for offset in range(0, len(train), settings.batch_size):
            ids = permutation[offset : offset + settings.batch_size]
            x = train.history.index_select(0, ids)
            c = train.calendar.index_select(0, ids)
            y = train.target.index_select(0, ids)
            n = len(ids)
            if isinstance(model, Member):
                value = single_update(model, optimizers[0], x, c, y)
                losses[0] += value * n
                calls += 1
            elif mode == "joint-fusion":
                value = joint_update(model, optimizers[0], x, c, y)
                # joint_update reports the average of both head losses.
                for member in epoch.members:
                    losses[member] += value * n
                calls += 1
            else:
                for member in epoch.members:
                    value = member_update(model, member, optimizers[member], x, c, y)
                    losses[member] += value * n
                    calls += 1
            for member in epoch.members:
                updates[member] += 1
                examples[member] += n
                encoder_forwards += n * (2 if mode == "cooperative" else 1)
                head_forwards += n
        for member in epoch.members:
            final_losses[member] = losses[member] / len(train)
    train_seconds = time.perf_counter() - start
    expected_updates = math.ceil(len(train) / settings.batch_size) * settings.epochs
    if (
        updates != [expected_updates] * members
        or examples != [len(train) * settings.epochs] * members
    ):
        raise RuntimeError("active-member budget mismatch")

    model.eval()
    prediction_batches: list[Tensor] = []
    start = time.perf_counter()
    with torch.inference_mode():
        for offset in range(0, len(val), settings.inference_batch_size):
            stop = offset + settings.inference_batch_size
            predicted = cast(Tensor, model(val.history[offset:stop], val.calendar[offset:stop]))
            if not torch.isfinite(predicted).all().item():
                raise ValueError("nonfinite validation predictions")
            prediction_batches.append(predicted.cpu())
    inference_seconds = time.perf_counter() - start
    normalized = torch.cat(prediction_batches, dim=0).numpy()
    sha = hashlib.sha256(np.asarray(normalized, dtype="<f4", order="C").tobytes()).hexdigest()
    predicted_mw = np.asarray(normalized, dtype=np.float64) * data.scales
    val_loss = float(np.mean(np.abs(predicted_mw - val.actual_mw) / data.scales))
    encoder, head = forward_macs(config)
    return Run(
        label,
        mode,
        config.width,
        seed,
        settings.epochs,
        settings.block_epochs,
        settings.batch_size,
        settings.learning_rate,
        parameter_count(model),
        tuple(updates),
        calls,
        tuple(examples),
        encoder_forwards,
        head_forwards,
        approx_training_macs(config, mode, len(train) * settings.epochs),
        len(val) * members * (encoder + head),
        train_seconds,
        inference_seconds,
        tuple(final_losses),
        val_loss,
        metrics(predicted_mw, val.actual_mw, data.scales),
        sha,
    )


def select_candidate(
    runs: list[Run], widths: tuple[int, ...], blocks: tuple[int, ...], seeds: tuple[int, ...]
) -> tuple[tuple[int, int], list[dict[str, object]]]:
    """Select shared width/block by equal-weight primary-pair validation loss."""
    candidates: list[tuple[float, int, int]] = []
    table: list[dict[str, object]] = []
    for width in widths:
        for block in blocks:
            pairs: list[float] = []
            for seed in seeds:
                independent = [
                    r
                    for r in runs
                    if r.label == "tuning"
                    and r.seed == seed
                    and r.width == width
                    and r.mode == "independent"
                ]
                cooperative = [
                    r
                    for r in runs
                    if r.label == "tuning"
                    and r.seed == seed
                    and r.width == width
                    and r.block_epochs == block
                    and r.mode == "cooperative"
                ]
                if len(independent) != 1 or len(cooperative) != 1:
                    raise ValueError("missing or duplicate primary tuning runs")
                pairs.append((independent[0].validation_mae + cooperative[0].validation_mae) / 2)
            objective = statistics.mean(pairs)
            candidates.append((objective, width, block))
            table.append({"width": width, "block_epochs": block, "selection_mae": objective})
    _, width, block = min(candidates)
    return (width, block), table


def _train_suite(data: Prepared, plan: dict[str, object]) -> tuple[list[Run], dict[str, object]]:
    widths = tuple(cast(list[int], plan["width_candidates"]))
    blocks = tuple(cast(list[int], plan["block_epoch_candidates"]))
    seeds = tuple(cast(list[int], plan["tuning_seeds"]))
    embedding = cast(int, plan["embedding"])
    head = cast(int, plan["head_width"])
    epochs = cast(int, plan["epochs_per_member"])
    batch = cast(int, plan["batch_size"])
    lr = cast(float, plan["learning_rate"])
    inference_batch = cast(int, plan["inference_batch_size"])
    runs: list[Run] = []

    def add(mode: Mode, width: int, block: int, seed: int, n_epochs: int, label: str) -> Run:
        print(
            f"Start {label} {mode} width={width} block={block} seed={seed} epochs={n_epochs}",
            flush=True,
        )
        result = fit_validation(
            data,
            CNNConfig(width, embedding, head),
            mode,
            seed,
            Settings(n_epochs, block, batch, lr, inference_batch),
            label,
        )
        runs.append(result)
        print(
            f"Done {label} {mode} seed={seed}: nMAE={result.validation_mae:.6f}, "
            f"{result.training_seconds:.2f}s training",
            flush=True,
        )
        return result

    zero_block = max(blocks)
    for width in widths:
        for seed in seeds:
            add("single", width, 1, seed, epochs, "tuning")
            independent = add("independent", width, 1, seed, epochs, "tuning")
            zero = add("alternating-zero", width, zero_block, seed, epochs, "tuning")
            if independent.prediction_sha256 != zero.prediction_sha256:
                raise RuntimeError("independent/zero-transfer deterministic control mismatch")
            add("joint-fusion", width, 1, seed, epochs, "tuning")
            for block in blocks:
                add("cooperative", width, block, seed, epochs, "tuning")

    (width, block), candidates = select_candidate(runs, widths, blocks, seeds)
    config = CNNConfig(width, embedding, head)
    wide = matching_single_width(config)
    extra_epochs = compute_match_epochs(config, epochs)
    for seed in seeds:
        add("single", wide, 1, seed, epochs, "wide-single")
        add("independent", width, 1, seed, extra_epochs, "compute-matched-independent")
    selected = {
        "width": width,
        "embedding": embedding,
        "head_width": head,
        "block_epochs": block,
        "epochs_per_member": epochs,
        "batch_size": batch,
        "learning_rate": lr,
        "wide_single_width": wide,
        "compute_matched_independent_epochs": extra_epochs,
        "selection_candidates": candidates,
        "confirmation_seeds": plan["confirmation_seeds"],
    }
    return runs, selected


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    plan_path = STUDY / "validation-plan.json"
    plan: dict[str, object] = json.loads(plan_path.read_bytes())
    if torch.__version__ != "2.8.0+cpu" or torch.version.cuda is not None:
        raise RuntimeError("requires locked CPU-only PyTorch runtime")
    torch.set_num_threads(cast(int, plan["torch_threads"]))
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    panel, _ = load_materialised_panel(STUDY / "raw-contract.json", args.workspace)
    data = prepare(panel)
    runs, selected = _train_suite(data, plan)
    result = {
        "schema_version": 1,
        "plan_sha256": hashlib.sha256(plan_path.read_bytes()).hexdigest(),
        "raw_contract_sha256": hashlib.sha256(
            (STUDY / "raw-contract.json").read_bytes()
        ).hexdigest(),
        "implementation_sha256": {
            name: hashlib.sha256((STUDY / name).read_bytes()).hexdigest()
            for name in ("source_data.py", "windows.py", "baselines.py", "models.py", "training.py")
        },
        "runtime": {
            "python": platform.python_version(),
            "torch": torch.__version__,
            "numpy": np.__version__,
            "torch_threads": torch.get_num_threads(),
            "deterministic": torch.are_deterministic_algorithms_enabled(),
            "platform": platform.platform(),
            "process_peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        },
        "training": {"complete_days": len(data.train), "rejected_days": data.rejected_train},
        "validation": {
            "complete_days": len(data.validation),
            "rejected_days": data.rejected_validation,
        },
        "training_scales_mw": dict(zip(COUNTRIES, [float(x) for x in data.scales], strict=True)),
        "holdout_scored": False,
        "selected": selected,
        "runs": [asdict(run) for run in runs],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(result, output, indent=2, allow_nan=False)
        output.write("\n")


if __name__ == "__main__":
    main()
