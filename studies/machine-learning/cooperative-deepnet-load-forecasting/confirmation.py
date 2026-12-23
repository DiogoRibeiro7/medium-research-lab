"""Confirmation runner for the frozen Co-DeepNet experiment.

Uses the validated model/update primitives and a prediction-returning version
of the validated training loop. No tuning or retraining on validation/test.
Validate prediction identity on the original validation split before scoring.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import multiprocessing
import os
import platform
import resource
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import numpy as np
import torch
from baselines import arrays, features, metrics, ridge_predictions, split_days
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
from training import (
    Run,
    Settings,
    Tensors,
    _tensor_split,
    approx_training_macs,
    forward_macs,
    prepare,
)
from windows import COUNTRIES, Panel

STUDY = Path(__file__).resolve().parent
Array = NDArray[np.float64]
METHODS = (
    "single",
    "independent",
    "alternating-zero",
    "cooperative",
    "joint-fusion",
    "wide-single",
    "compute-matched-independent",
)
BASELINES = ("daily_naive", "weekly_naive", "ridge")


def sha256(path: Path) -> str:
    """Return the SHA-256 identity of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_freeze(study: Path = STUDY) -> dict[str, Any]:
    """Fail closed if any freeze input or validated implementation changed."""
    plan: dict[str, Any] = json.loads((study / "confirmation-plan.json").read_bytes())
    for name, key in (
        ("validation-results.json", "validation_evidence_sha256"),
        ("validation-plan.json", "validation_plan_sha256"),
        ("raw-contract.json", "raw_contract_sha256"),
    ):
        if sha256(study / name) != plan[key]:
            raise ValueError(f"freeze hash mismatch: {name}")
    val = json.loads((study / "validation-results.json").read_bytes())
    for name, digest in val["implementation_sha256"].items():
        if sha256(study / name) != digest:
            raise ValueError(f"validated implementation changed: {name}")
    if (
        plan["status"] != "frozen_before_test_scoring"
        or val["holdout_scored"]
        or plan["seeds"] != list(range(10))
        or plan["model_modes"] != list(METHODS)
        or plan["training_years"] != [2016, 2021]
        or plan["test_years"] != [2024, 2025]
    ):
        raise ValueError("unexpected confirmation freeze")
    if any(val["selected"][key] != value for key, value in plan["config"].items()):
        raise ValueError("configuration diverges from validation selection")
    return plan


def configure_runtime(plan: dict[str, Any]) -> None:
    """Select the frozen single-threaded deterministic CPU implementation."""
    if torch.__version__ != "2.8.0+cpu" or torch.version.cuda is not None:
        raise RuntimeError("requires locked CPU-only PyTorch runtime")
    torch.set_num_threads(plan["torch_threads"])
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)


def settings_for(plan: dict[str, Any], label: str) -> tuple[CNNConfig, Mode, Settings]:
    """Derive each comparison directly from the frozen plan."""
    c = plan["config"]
    mode = cast(Mode, label)
    width = c["width"]
    epochs = c["epochs_per_member"]
    if label == "wide-single":
        mode = "single"
        width = c["wide_single_width"]
    elif label == "compute-matched-independent":
        mode = "independent"
        epochs = c["compute_matched_independent_epochs"]
    elif label not in METHODS:
        raise ValueError(f"unknown method: {label}")
    return (
        CNNConfig(width, c["embedding"], c["head_width"]),
        mode,
        Settings(
            epochs,
            c["block_epochs"],
            c["batch_size"],
            c["learning_rate"],
            plan["inference_batch_size"],
        ),
    )


def fit_forecast(
    train: Tensors,
    evaluation: Tensors,
    scales: Array,
    config: CNNConfig,
    mode: Mode,
    seed: int,
    settings: Settings,
    label: str,
) -> tuple[dict[str, object], Array]:
    """Train one model/control with exact matched active-member batch streams."""
    val = evaluation
    if not len(train) or not len(val):
        raise ValueError("nonempty train and evaluation required")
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
                raise ValueError("nonfinite evaluation predictions")
            prediction_batches.append(predicted.cpu())
    inference_seconds = time.perf_counter() - start
    normalized = torch.cat(prediction_batches, dim=0).numpy()
    sha = hashlib.sha256(np.asarray(normalized, dtype="<f4", order="C").tobytes()).hexdigest()
    predicted_mw = np.asarray(normalized, dtype=np.float64) * scales
    val_loss = float(np.mean(np.abs(predicted_mw - val.actual_mw) / scales))
    encoder, head = forward_macs(config)
    run = Run(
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
        metrics(predicted_mw, val.actual_mw, scales),
        sha,
    )

    record = asdict(run)
    record["nmae"] = record.pop("validation_mae")
    record["metrics"] = record.pop("validation_metrics")
    return record, predicted_mw


def check_validation_replay(panel: Panel, plan: dict[str, Any]) -> dict[str, str]:
    """Confirm exact prediction identity before ever constructing test windows."""
    data = prepare(panel)
    reference = json.loads((STUDY / "validation-results.json").read_bytes())
    hashes: dict[str, str] = {}
    for label in ("independent", "cooperative"):
        config, mode, settings = settings_for(plan, label)
        run, _ = fit_forecast(
            data.train, data.validation, data.scales, config, mode, 100, settings, label
        )
        expected = next(
            row
            for row in reference["runs"]
            if row["label"] == "tuning"
            and row["mode"] == mode
            and row["seed"] == 100
            and row["width"] == config.width
            and row["block_epochs"] == settings.block_epochs
        )
        if (
            run["prediction_sha256"] != expected["prediction_sha256"]
            or run["nmae"] != expected["validation_mae"]
        ):
            raise RuntimeError(f"validation replay mismatch: {label}")
        hashes[label] = str(run["prediction_sha256"])
        print(f"Verified frozen validation prediction identity: {label}", flush=True)
    return hashes


@dataclass(frozen=True)
class ConfirmationData:
    """Train and final chronological test splits; the validation split is not fitted."""

    train: Tensors
    test: Tensors
    scales: Array
    baseline_predictions: dict[str, Array]
    rejected_train: int
    rejected_test: int


def prepare_confirmation(panel: Panel, plan: dict[str, Any]) -> ConfirmationData:
    """Build common windows, train-only scales and frozen seasonal/ridge predictions."""
    train, rejected_train = split_days(panel, 2016, 2022)
    test, rejected_test = split_days(panel, 2024, 2026)
    h_train, y_train = arrays(train)
    h_test, y_test = arrays(test)
    scales = np.asarray(np.mean(np.abs(y_train), axis=(0, 1)), dtype=np.float64)
    if np.any(~np.isfinite(scales)) or np.any(scales <= 0):
        raise ValueError("invalid training scales")
    ridge = (
        ridge_predictions(
            features(train, h_train, scales),
            (y_train / scales).reshape(len(train), -1),
            features(test, h_test, scales),
            plan["baselines"]["ridge_alpha"],
        ).reshape(y_test.shape)
        * scales
    )
    return ConfirmationData(
        _tensor_split(train, scales),
        _tensor_split(test, scales),
        scales,
        {"daily_naive": h_test[:, -24:, :], "weekly_naive": h_test[:, :24, :], "ridge": ridge},
        rejected_train,
        rejected_test,
    )


def diagnostics(prediction: Array, test: Tensors, scales: Array) -> tuple[Array, dict[str, object]]:
    """Retain paired daily losses and descriptive country, horizon and seasonal scores."""
    if prediction.shape != test.actual_mw.shape or not np.isfinite(prediction).all():
        raise ValueError("invalid prediction array")
    absolute = np.abs(prediction - test.actual_mw) / scales
    daily = np.mean(absolute, axis=(1, 2))
    month = np.array([datetime.fromtimestamp(day, UTC).month for day in test.origins])
    seasons = {"DJF": (12, 1, 2), "MAM": (3, 4, 5), "JJA": (6, 7, 8), "SON": (9, 10, 11)}
    season_scores = {
        label: {"days": int(mask.sum()), "nmae": float(daily[mask].mean())}
        for label, months in seasons.items()
        if (mask := np.isin(month, months)).any()
    }
    return daily, {
        **metrics(prediction, test.actual_mw, scales),
        "country_nmae": dict(zip(COUNTRIES, np.mean(absolute, axis=(0, 1)).tolist(), strict=True)),
        "horizon_nmae": np.mean(absolute, axis=(0, 2)).tolist(),
        "season_nmae": season_scores,
    }


def write_json(path: Path, payload: object) -> None:
    with path.open("x", encoding="utf-8") as file:
        json.dump(payload, file, indent=2, allow_nan=False)
        file.write("\n")


def write_losses(path: Path, origins: tuple[int, ...], losses: dict[str, Array]) -> None:
    """Write all eligible origins at round-trip precision, with one column per method."""
    with path.open("x", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["origin_utc", *losses])
        for i, origin in enumerate(origins):
            writer.writerow(
                [
                    datetime.fromtimestamp(origin, UTC).date().isoformat(),
                    *(repr(float(values[i])) for values in losses.values()),
                ]
            )


@dataclass(frozen=True)
class ArraySplit:
    """Plain NumPy transport avoids tensor IPC/socket requirements between workers."""

    origins: tuple[int, ...]
    history: NDArray[np.float32]
    calendar: NDArray[np.float32]
    target: NDArray[np.float32]
    actual_mw: Array

    @classmethod
    def from_tensors(cls, split: Tensors) -> ArraySplit:
        return cls(
            split.origins,
            split.history.numpy(),
            split.calendar.numpy(),
            split.target.numpy(),
            split.actual_mw,
        )

    def tensors(self) -> Tensors:
        return Tensors(
            self.origins,
            torch.from_numpy(self.history),
            torch.from_numpy(self.calendar),
            torch.from_numpy(self.target),
            self.actual_mw,
        )


def run_seed(
    seed: int,
    training: ArraySplit,
    evaluation: ArraySplit,
    scales: Array,
    plan: dict[str, Any],
    output: Path,
) -> int:
    """Fit every named model at one paired seed and write a complete seed receipt."""
    train, test = training.tensors(), evaluation.tensors()
    losses: dict[str, Array] = {}
    records: dict[str, object] = {}
    hashes: dict[str, str] = {}
    for label in METHODS:
        config, mode, settings = settings_for(plan, label)
        record, prediction = fit_forecast(train, test, scales, config, mode, seed, settings, label)
        daily, detail = diagnostics(prediction, test, scales)
        losses[label] = daily
        record["diagnostics"] = detail
        hashes[label] = str(record["prediction_sha256"])
        records[label] = record
        # Do not expose partial test scores: no configuration changes after the freeze.
        print(f"Completed seed {seed}: {label}", flush=True)
    if hashes["independent"] != hashes["alternating-zero"]:
        raise RuntimeError(f"zero-transfer prediction mismatch: seed {seed}")
    write_losses(output / f"seed-{seed:02d}.csv", test.origins, losses)
    write_json(
        output / f"seed-{seed:02d}.json",
        {
            "seed": seed,
            "runs": records,
            "process_peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        },
    )
    return seed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    if not 1 <= args.workers <= len(read_freeze()["seeds"]):
        raise ValueError("invalid worker count")
    plan = read_freeze()
    # Workers run one BLAS/torch thread. Pin BLAS before subprocess imports.
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[name] = "1"
    configure_runtime(plan)
    args.output.mkdir(parents=True, exist_ok=False)
    panel, _ = load_materialised_panel(STUDY / "raw-contract.json", args.workspace)
    replay = check_validation_replay(panel, plan)
    data = prepare_confirmation(panel, plan)
    reference = json.loads((STUDY / "validation-results.json").read_bytes())
    if (
        dict(zip(COUNTRIES, data.scales.tolist(), strict=True)) != reference["training_scales_mw"]
        or len(data.train) != reference["training"]["complete_days"]
    ):
        raise RuntimeError("training split diverged from validation")
    del panel
    baseline_losses: dict[str, Array] = {}
    baseline_details: dict[str, object] = {}
    for label in BASELINES:
        baseline_losses[label], baseline_details[label] = diagnostics(
            data.baseline_predictions[label], data.test, data.scales
        )
    write_losses(args.output / "baselines.csv", data.test.origins, baseline_losses)
    write_json(
        args.output / "metadata.json",
        {
            "schema_version": 1,
            "confirmation_plan_sha256": sha256(STUDY / "confirmation-plan.json"),
            "runner_sha256": sha256(Path(__file__)),
            "validation_prediction_replay": replay,
            "training": {"complete_days": len(data.train), "rejected_days": data.rejected_train},
            "test": {"complete_days": len(data.test), "rejected_days": data.rejected_test},
            "training_scales_mw": dict(zip(COUNTRIES, data.scales.tolist(), strict=True)),
            "runtime": {
                "python": platform.python_version(),
                "torch": torch.__version__,
                "numpy": np.__version__,
                "platform": platform.platform(),
                "processor": platform.processor(),
                "logical_cpus": os.cpu_count(),
                "workers": args.workers,
                "torch_threads_per_worker": torch.get_num_threads(),
                "deterministic": torch.are_deterministic_algorithms_enabled(),
                "time_note": "Per-run elapsed times include contention when workers > 1.",
            },
            "baseline_diagnostics": baseline_details,
        },
    )
    print(
        f"Frozen test windows: {len(data.test)} eligible; {data.rejected_test} rejected", flush=True
    )
    train_arrays, test_arrays = (
        ArraySplit.from_tensors(data.train),
        ArraySplit.from_tensors(data.test),
    )
    if args.workers == 1:
        for seed in plan["seeds"]:
            run_seed(seed, train_arrays, test_arrays, data.scales, plan, args.output)
    else:
        with ProcessPoolExecutor(
            max_workers=args.workers,
            mp_context=multiprocessing.get_context("spawn"),
            initializer=configure_runtime,
            initargs=(plan,),
        ) as pool:
            # Configure each worker once; its peak RSS is cumulative across its seeds.
            futures = {
                pool.submit(
                    run_seed, seed, train_arrays, test_arrays, data.scales, plan, args.output
                ): seed
                for seed in plan["seeds"]
            }
            for future in as_completed(futures):
                print(f"Completed seed receipt {future.result()}", flush=True)


if __name__ == "__main__":
    main()
