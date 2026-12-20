"""Leakage-safe UTC forecast windows and simple baselines for hourly load.

Inputs are existing, verified, hourly load series with Unix timestamp keys.
The data platform owns ingestion, time aggregation and provenance checks.
"""

from collections.abc import Iterator, Mapping
from math import isfinite
from typing import NamedTuple

COUNTRIES = ("FR", "ES", "IT", "DE")
HOUR = 3600
DAY = 24 * HOUR
HISTORY_HOURS = 168
HORIZON_HOURS = 24

Row = tuple[float, ...]
Matrix = tuple[Row, ...]
Panel = Mapping[str, Mapping[int, float | None]]


class ForecastDay(NamedTuple):
    """The history and target for one midnight UTC forecast origin."""

    origin: int
    history: Matrix
    target: Matrix


class RejectedDay(NamedTuple):
    """Count incomplete hourly rows rather than silently dropping a day."""

    origin: int
    missing_history_hours: int
    missing_target_hours: int


def _window(
    panel: Panel, start: int, length: int
) -> tuple[Matrix, int]:
    """Read consecutive complete rows; do not impute absent load values."""
    rows: list[Row] = []
    missing = 0
    for timestamp in range(start, start + length * HOUR, HOUR):
        row: list[float] = []
        for country in COUNTRIES:
            value = panel[country].get(timestamp)
            if value is None or not isfinite(value) or value < 0:
                break
            row.append(value)
        if len(row) == len(COUNTRIES):
            rows.append(tuple(row))
        else:
            missing += 1
    return tuple(rows), missing


def iter_forecast_days(
    panel: Panel, start: int, stop: int
) -> Iterator[ForecastDay | RejectedDay]:
    """Yield every daily origin in a half-open UTC-midnight interval.

    Histories end strictly before the origin; targets begin at the origin and
    end before stop. Incomplete history or targets yield a rejection record.
    """
    if start >= stop or start % DAY or stop % DAY:
        raise ValueError("require a nonempty interval of UTC midnights")
    if set(panel) != set(COUNTRIES):
        raise ValueError("panel must contain exactly FR, ES, IT and DE")
    for origin in range(start, stop, DAY):
        history, missing_history = _window(
            panel, origin - HISTORY_HOURS * HOUR, HISTORY_HOURS
        )
        target, missing_target = _window(panel, origin, HORIZON_HOURS)
        if missing_history or missing_target:
            yield RejectedDay(origin, missing_history, missing_target)
        else:
            yield ForecastDay(origin, history, target)


def seasonal_prediction(history: Matrix, lag_hours: int) -> Matrix:
    """Predict 24 hours using corresponding historical hours at a given lag."""
    if len(history) != HISTORY_HOURS:
        raise ValueError("history must contain exactly 168 hours")
    if lag_hours not in (24, 168):
        raise ValueError("only daily and weekly seasonal lags are supported")
    start = HISTORY_HOURS - lag_hours
    return history[start : start + HORIZON_HOURS]


def normalized_day_mae(
    prediction: Matrix, target: Matrix, training_scales: Row
) -> float:
    """Return equal-country, equal-hour MAE using fixed training-only scales.

    The caller must compute these positive scales on training data alone and
    retain them unchanged for validation and test.
    """
    if len(training_scales) != len(COUNTRIES) or any(
        not isfinite(scale) or scale <= 0 for scale in training_scales
    ):
        raise ValueError("require a finite positive training scale per country")
    if len(prediction) != HORIZON_HOURS or len(target) != HORIZON_HOURS:
        raise ValueError("prediction and target must contain 24 hours")
    error = 0.0
    for predicted, actual in zip(prediction, target, strict=True):
        if len(predicted) != len(COUNTRIES) or len(actual) != len(COUNTRIES):
            raise ValueError("every hourly row must contain four countries")
        for p, a, scale in zip(predicted, actual, training_scales, strict=True):
            if not isfinite(p) or not isfinite(a):
                raise ValueError("prediction and target must be finite")
            error += abs(p - a) / scale
    return error / (HORIZON_HOURS * len(COUNTRIES))
