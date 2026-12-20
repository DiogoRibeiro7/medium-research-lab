"""Recompute the frozen confirmation summary from paired origin-loss receipts.

No raw loads, model training or network access are needed for this analysis.
Intervals use noncircular moving blocks on the complete UTC calendar; rejected
dates remain missing instead of artificially joining distant observed days.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from datetime import date, timedelta
from pathlib import Path
from statistics import mean, stdev
from typing import Any

import numpy as np
from confirmation import BASELINES, METHODS, STUDY, read_freeze, sha256, write_json
from numpy.typing import NDArray

Array = NDArray[np.float64]
CONTRASTS = ("independent", "compute-matched-independent", "joint-fusion", "ridge")


def calendar_losses(
    path: Path, columns: tuple[str, ...], start: date, stop: date
) -> tuple[Array, NDArray[np.bool_]]:
    """Read paired losses into calendar rows, rejecting duplicates/order violations."""
    dates = (stop - start).days
    values = np.full((dates, len(columns)), np.nan, dtype=np.float64)
    eligible = np.zeros(dates, dtype=np.bool_)
    previous = start - timedelta(days=1)
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != ["origin_utc", *columns]:
            raise ValueError(f"unexpected loss schema: {path}")
        for row in reader:
            day = date.fromisoformat(row["origin_utc"])
            if not start <= day < stop or day <= previous:
                raise ValueError(f"invalid or unordered origin: {path}: {day}")
            if set(row) != {"origin_utc", *columns}:
                raise ValueError(f"invalid row schema: {path}")
            losses = np.asarray([float(row[name]) for name in columns], dtype=np.float64)
            if np.any(~np.isfinite(losses)) or np.any(losses < 0):
                raise ValueError(f"invalid loss: {path}: {day}")
            index = (day - start).days
            values[index] = losses
            eligible[index] = True
            previous = day
    if not eligible.any():
        raise ValueError(f"empty eligible calendar: {path}")
    return values, eligible


def block_bootstrap(
    contrasts: Array,
    eligible: NDArray[np.bool_],
    block_days: int,
    replicates: int,
    seed: int,
    percentiles: tuple[float, float],
) -> dict[str, object]:
    """Resample all paired contrasts together over contiguous calendar blocks.

    Draw ceil(N/L) block starts uniformly from 0..N-L, concatenate their
    indices, truncate to N calendar days, and omit rejected dates only when
    taking the mean. This maintains the original missing-date structure.
    """
    days = len(eligible)
    if (
        contrasts.ndim != 2
        or contrasts.shape[0] != days
        or not 1 <= block_days <= days
        or replicates < 1
        or not eligible.any()
        or not np.isfinite(contrasts[eligible]).all()
    ):
        raise ValueError("invalid bootstrap input")
    blocks = math.ceil(days / block_days)
    rng = np.random.default_rng(seed)
    offsets = np.arange(block_days)
    estimates: list[Array] = []
    sampled_counts: list[int] = []
    # Redraw entirely empty samples, rather than inventing losses for missing days.
    empty = 0
    while len(estimates) < replicates:
        starts = rng.integers(0, days - block_days + 1, size=blocks)
        indices = (starts[:, None] + offsets).reshape(-1)[:days]
        sampled = indices[eligible[indices]]
        if not len(sampled):
            empty += 1
            if empty > replicates:
                raise ValueError("too many empty bootstrap samples")
            continue
        estimates.append(np.mean(contrasts[sampled], axis=0))
        sampled_counts.append(len(sampled))
    samples = np.stack(estimates)
    lower, upper = np.percentile(samples, percentiles, axis=0)
    return {
        "block_days": block_days,
        "replicates": replicates,
        "empty_draws_rejected": empty,
        "eligible_draw_count_min": min(sampled_counts),
        "eligible_draw_count_max": max(sampled_counts),
        "intervals": [
            {"lower": float(lo), "upper": float(hi)} for lo, hi in zip(lower, upper, strict=True)
        ],
    }


def analyze(directory: Path, plan: dict[str, Any]) -> dict[str, object]:
    """Verify all 70 receipts, reconstruct paired means and calculate intervals."""
    metadata = json.loads((directory / "metadata.json").read_bytes())
    if metadata["confirmation_plan_sha256"] != sha256(STUDY / "confirmation-plan.json") or metadata[
        "runner_sha256"
    ] != sha256(STUDY / "confirmation.py"):
        raise ValueError("confirmation metadata hash mismatch")
    start = date(plan["test_years"][0], 1, 1)
    stop = date(plan["test_years"][1] + 1, 1, 1)
    baseline, eligible = calendar_losses(directory / "baselines.csv", BASELINES, start, stop)
    count = int(eligible.sum())
    if metadata["test"] != {"complete_days": count, "rejected_days": len(eligible) - count}:
        raise ValueError("confirmation origin count mismatch")
    for j, label in enumerate(BASELINES):
        expected = metadata["baseline_diagnostics"][label]["normalized_mae"]
        if not math.isclose(float(baseline[eligible, j].mean()), expected, abs_tol=5.1e-11):
            raise ValueError(f"baseline receipt mismatch: {label}")

    per_seed: list[Array] = []
    receipts: dict[int, dict[str, Any]] = {}
    evidence_paths = [directory / "metadata.json", directory / "baselines.csv"]
    for seed in plan["seeds"]:
        loss_path = directory / f"seed-{seed:02d}.csv"
        run_path = directory / f"seed-{seed:02d}.json"
        evidence_paths.extend((loss_path, run_path))
        loss, mask = calendar_losses(loss_path, METHODS, start, stop)
        if not np.array_equal(mask, eligible):
            raise ValueError(f"nonidentical eligible origins: seed {seed}")
        receipt = json.loads(run_path.read_bytes())
        runs = receipt["runs"]
        if receipt["seed"] != seed or list(runs) != list(METHODS):
            raise ValueError(f"invalid run receipt: seed {seed}")
        for j, label in enumerate(METHODS):
            run = runs[label]
            if run["seed"] != seed or run["label"] != label:
                raise ValueError("run receipt identity mismatch")
            expected_epochs = (
                plan["config"]["compute_matched_independent_epochs"]
                if label == "compute-matched-independent"
                else plan["config"]["epochs_per_member"]
            )
            expected_width = (
                plan["config"]["wide_single_width"]
                if label == "wide-single"
                else plan["config"]["width"]
            )
            members = 1 if label in ("single", "wide-single") else 2
            updates = math.ceil(
                metadata["training"]["complete_days"] / plan["config"]["batch_size"]
            )
            if (
                run["epochs"] != expected_epochs
                or run["width"] != expected_width
                or run["member_updates"] != [updates * expected_epochs] * members
                or run["training_examples_per_member"]
                != [metadata["training"]["complete_days"] * expected_epochs] * members
            ):
                raise ValueError(f"frozen budget mismatch: {label}, seed {seed}")
            if not math.isclose(float(loss[eligible, j].mean()), run["nmae"], abs_tol=1e-13):
                raise ValueError(f"daily loss mismatch: {label}, seed {seed}")
        if runs["independent"]["prediction_sha256"] != runs["alternating-zero"][
            "prediction_sha256"
        ] or not np.array_equal(loss[eligible, 1], loss[eligible, 2]):
            raise ValueError(f"zero-transfer receipt mismatch: seed {seed}")
        receipts[seed] = receipt
        per_seed.append(loss)

    neural = np.stack(per_seed)  # seed, calendar day, method
    scores: dict[str, Any] = {}
    for j, label in enumerate(METHODS):
        seed_values = neural[:, eligible, j].mean(axis=1)
        runs = [receipts[seed]["runs"][label] for seed in plan["seeds"]]
        details = [run["diagnostics"] for run in runs]
        scores[label] = {
            "mean_nmae": float(seed_values.mean()),
            "seed_nmae": seed_values.tolist(),
            "seed_sd": float(seed_values.std(ddof=1)),
            "parameters": runs[0]["parameters"],
            "member_updates": runs[0]["member_updates"],
            "approx_training_macs": runs[0]["approx_training_macs"],
            "approx_inference_macs": runs[0]["approx_inference_macs"],
            "mean_training_seconds": mean(run["training_seconds"] for run in runs),
            "mean_inference_seconds": mean(run["inference_seconds"] for run in runs),
            "country_mae_mw": {
                country: mean(d["country_mae_mw"][country] for d in details)
                for country in details[0]["country_mae_mw"]
            },
            "country_rmse_mw": {
                country: mean(d["country_rmse_mw"][country] for d in details)
                for country in details[0]["country_rmse_mw"]
            },
            "country_nmae": {
                country: mean(d["country_nmae"][country] for d in details)
                for country in details[0]["country_nmae"]
            },
            "horizon_nmae": np.asarray([d["horizon_nmae"] for d in details]).mean(axis=0).tolist(),
            "season_nmae": {
                season: {
                    "days": details[0]["season_nmae"][season]["days"],
                    "nmae": mean(d["season_nmae"][season]["nmae"] for d in details),
                }
                for season in details[0]["season_nmae"]
            },
        }
    for j, label in enumerate(BASELINES):
        scores[label] = {
            **metadata["baseline_diagnostics"][label],
            "mean_nmae": float(baseline[eligible, j].mean()),
            "seed_sd": None,
        }
    for score in scores.values():
        score["weekly_naive_skill"] = 1 - score["mean_nmae"] / scores["weekly_naive"]["mean_nmae"]

    # Every contrast shares the same calendar draws and mean over fixed seeds.
    coop = neural[:, :, METHODS.index("cooperative")]
    differences = [
        coop
        - (
            baseline[None, :, BASELINES.index(label)]
            if label in BASELINES
            else neural[:, :, METHODS.index(label)]
        )
        for label in CONTRASTS
    ]
    paired = np.stack(differences, axis=-1)
    daily = np.full((len(eligible), len(CONTRASTS)), np.nan)
    daily[eligible] = paired[:, eligible, :].mean(axis=0)
    seed_means = paired[:, eligible, :].mean(axis=1)
    contrasts: dict[str, Any] = {}
    for j, label in enumerate(CONTRASTS):
        seeds = seed_means[:, j].tolist()
        contrasts[label] = {
            "mean_difference": mean(seeds),
            "seed_differences": seeds,
            "seed_sd": stdev(seeds),
            "cooperative_better_seeds": sum(x < 0 for x in seeds),
            "intervals": {},
        }
    bootstrap = plan["block_bootstrap"]
    diagnostics = []
    for length in (bootstrap["calendar_days"], *bootstrap["sensitivity_calendar_days"]):
        result = block_bootstrap(
            daily,
            eligible,
            length,
            bootstrap["replicates"],
            bootstrap["seed"],
            tuple(bootstrap["interval_percentiles"]),
        )
        intervals = result.pop("intervals")
        if not isinstance(intervals, list):
            raise AssertionError("unexpected interval format")
        diagnostics.append(result)
        for label, interval in zip(CONTRASTS, intervals, strict=True):
            contrasts[label]["intervals"][str(length)] = interval

    return {
        "schema_version": 1,
        "confirmation_plan_sha256": metadata["confirmation_plan_sha256"],
        "analysis_sha256": sha256(Path(__file__)),
        "holdout_scored": True,
        "metadata": metadata,
        "evidence_sha256": {path.name: sha256(path) for path in evidence_paths},
        "model_runs": len(receipts) * len(METHODS),
        "score_units": "normalized MAE fraction; differences are cooperative minus comparator",
        "scores": scores,
        "primary_contrast": CONTRASTS[0],
        "contrasts": contrasts,
        "bootstrap_diagnostics": diagnostics,
        "uncertainty_note": (
            "Noncircular moving calendar blocks, percentile intervals conditional on the "
            "fixed fitted seed ensemble and eligible origins. Seed SD is descriptive and "
            "not included in temporal intervals. Secondary intervals are unadjusted."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    write_json(args.output, analyze(args.evidence, read_freeze()))


if __name__ == "__main__":
    main()
