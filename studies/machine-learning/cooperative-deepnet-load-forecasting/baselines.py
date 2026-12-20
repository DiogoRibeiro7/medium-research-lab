"""Fit seasonal and ridge benchmarks without scoring the final test period."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from source_data import load_materialised_panel
from windows import (
    COUNTRIES,
    ForecastDay,
    Panel,
    RejectedDay,
    iter_forecast_days,
)

Array = NDArray[np.float64]
ALPHAS = (0.1, 1.0, 10.0, 100.0)
STUDY = Path(__file__).resolve().parent


def timestamp(year: int) -> int:
    """Return midnight UTC at the start of the named year."""
    return int(datetime(year, 1, 1, tzinfo=UTC).timestamp())


def calendar(origin: int) -> Array:
    """Known calendar features at the daily origin, independent of targets."""
    date = datetime.fromtimestamp(origin, UTC)
    weekday_angle = 2 * np.pi * date.weekday() / 7
    year_angle = 2 * np.pi * (date.timetuple().tm_yday - 1) / 365.2425
    return np.asarray(
        [np.sin(weekday_angle), np.cos(weekday_angle), np.sin(year_angle), np.cos(year_angle)],
        dtype=np.float64,
    )


def split_days(
    panel: Panel, start_year: int, stop_year: int
) -> tuple[list[ForecastDay], int]:
    """Use only the requested chronological split; retain rejection counts."""
    days: list[ForecastDay] = []
    rejected = 0
    for day in iter_forecast_days(panel, timestamp(start_year), timestamp(stop_year)):
        if isinstance(day, RejectedDay):
            rejected += 1
        else:
            days.append(day)
    return days, rejected


def arrays(days: list[ForecastDay]) -> tuple[Array, Array]:
    """Build raw arrays in hour-by-country order."""
    if not days:
        raise ValueError("empty complete-day split")
    return (
        np.asarray([day.history for day in days], dtype=np.float64),
        np.asarray([day.target for day in days], dtype=np.float64),
    )


def features(days: list[ForecastDay], history: Array, scales: Array) -> Array:
    """Ridge input: normalized lagged load and four deterministic calendar values."""
    return np.column_stack(
        ((history / scales).reshape(len(days), -1), np.stack([calendar(d.origin) for d in days]))
    )


def metrics(prediction: Array, actual: Array, scales: Array) -> dict[str, object]:
    """Report equal-country normalized MAE plus country MW error diagnostics."""
    residual = prediction - actual
    mae = np.mean(np.abs(residual), axis=(0, 1))
    rmse = np.sqrt(np.mean(np.square(residual), axis=(0, 1)))
    return {
        "normalized_mae": round(float(np.mean(mae / scales)), 10),
        "country_mae_mw": dict(zip(COUNTRIES, [round(float(x), 6) for x in mae], strict=True)),
        "country_rmse_mw": dict(zip(COUNTRIES, [round(float(x), 6) for x in rmse], strict=True)),
    }


def ridge_predictions(
    x_train: Array, y_train: Array, x_validation: Array, alpha: float
) -> Array:
    """Penalize slopes only; estimate the intercept on training data."""
    x_mean = x_train.mean(axis=0)
    y_mean = y_train.mean(axis=0)
    centered = x_train - x_mean
    gram = centered.T @ centered
    gram.flat[:: gram.shape[0] + 1] += alpha
    coefficients = np.linalg.solve(gram, centered.T @ (y_train - y_mean))
    return np.asarray((x_validation - x_mean) @ coefficients + y_mean, dtype=np.float64)


def evaluate_panel(panel: Panel) -> dict[str, object]:
    """Fit on 2016-2021, score 2022-2023; do not score 2024-2025."""
    train, rejected_train = split_days(panel, 2016, 2022)
    validation, rejected_val = split_days(panel, 2022, 2024)
    h_train, y_train = arrays(train)
    h_val, y_val = arrays(validation)
    scales = np.mean(np.abs(y_train), axis=(0, 1))
    if np.any(~np.isfinite(scales)) or np.any(scales <= 0):
        raise ValueError("invalid training-only country scales")
    x_train = features(train, h_train, scales)
    x_val = features(validation, h_val, scales)
    y_scaled = (y_train / scales).reshape(len(train), -1)

    candidates: list[dict[str, object]] = []
    ranked: list[tuple[float, float]] = []
    for alpha in ALPHAS:
        estimate = ridge_predictions(x_train, y_scaled, x_val, alpha)
        prediction = estimate.reshape(y_val.shape) * scales
        score = metrics(prediction, y_val, scales)
        candidates.append({"alpha": alpha, **score})
        # Select on the full-precision loss, not rounded published metrics.
        ranked.append((float(np.mean(np.abs(prediction - y_val) / scales)), alpha))
    selected = min(ranked)[1]

    # Seasonal forecasts only access rows in the historical matrix.
    return {
        "schema_version": 1,
        "training": {"complete_days": len(train), "rejected_days": rejected_train},
        "validation": {"complete_days": len(validation), "rejected_days": rejected_val},
        "test": {"scored": False, "reason": "holdout reserved until model settings are frozen"},
        "training_scales_mw": dict(
            zip(COUNTRIES, [round(float(x), 10) for x in scales], strict=True)
        ),
        "validation_results": {
            "daily_naive": metrics(h_val[:, -24:, :], y_val, scales),
            "weekly_naive": metrics(h_val[:, :24, :], y_val, scales),
            "ridge_candidates": candidates,
            "ridge_selected_alpha": selected,
        },
    }


def main() -> None:
    """Run on already materialised platform files and emit a JSON evidence report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    panel, audit = load_materialised_panel(STUDY / "raw-contract.json", args.workspace)
    report = {"source_files": audit, **evaluate_panel(panel)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation protects existing evidence from accidental replacement.
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
