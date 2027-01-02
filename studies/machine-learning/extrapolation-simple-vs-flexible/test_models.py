"""Deterministic checks of the study's building blocks, on synthetic fixtures only.

python -m pytest studies/machine-learning/extrapolation-simple-vs-flexible/test_models.py
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import analysis
import models


def test_easter_dates() -> None:
    assert models.easter(2024) == date(2024, 3, 31)
    assert models.easter(2025) == date(2025, 4, 20)
    assert date(2025, 4, 18) in models.national_holidays("DE", range(2025, 2026))  # Good Friday
    assert date(2025, 7, 14) in models.national_holidays("FR", range(2025, 2026))


def test_leverage_flags_point_off_the_joint_cloud() -> None:
    rng = np.random.default_rng(0)
    x = rng.multivariate_normal([0, 0], [[1, 0.9], [0.9, 1]], 400)
    design = np.column_stack([np.ones(400), x])
    point = np.array([[1.0, 1.5, -1.5]])
    assert np.all((point[0, 1:] > x.min(axis=0)) & (point[0, 1:] < x.max(axis=0)))
    h_train, h_test = models.leverage(design, point)
    assert h_test[0] > h_train.max()


def test_leverage_ignores_columns_constant_in_training() -> None:
    train = np.column_stack([np.ones(50), np.linspace(0, 1, 50), np.zeros(50)])
    test = np.array([[1.0, 0.5, 3.0]])
    h_train, h_test = models.leverage(train, test)
    assert np.isfinite(h_test).all()
    assert h_test[0] <= h_train.max()


def test_boosting_is_constant_beyond_the_training_range() -> None:
    x = np.linspace(0, 1, 300)
    model = models.boosting(1).fit(x[:, None], 2 * x)
    beyond = model.predict(np.array([[1.5], [3.0], [100.0]]))
    assert np.ptp(beyond) == 0.0


def test_degree_day_breakpoints_recovered() -> None:
    days = pd.date_range("2019-01-01", periods=730, freq="D")
    rng = np.random.default_rng(2)
    temp = (
        15 + 10 * np.sin(2 * np.pi * (days.dayofyear - 100) / 365.25) + rng.normal(0, 2, len(days))
    )
    lag = np.r_[temp[0], temp[:-1]]
    load = (
        40
        + 1.5 * np.maximum(15 - temp, 0)
        + 0.8 * np.maximum(temp - 21, 0)
        + rng.normal(0, 0.3, len(days))
    )
    frame = pd.DataFrame({"date": days, "temp_mean_c": temp, "temp_lag": lag, "load_gw": load})
    cal = analysis.calendar(frame, "FR")
    heating, cooling = analysis.choose_breakpoints(frame, cal)
    assert abs(heating - 15) <= 0.5
    assert abs(cooling - 21) <= 0.5


def test_poisson_deviance_zero_at_the_observed_counts() -> None:
    deaths = np.array([0.0, 2.0, 5.0])
    assert models.poisson_deviance(deaths, deaths + np.array([0.0, 0, 0])) == 0.0
    assert abs(models.poisson_deviance(deaths, np.array([1.0, 2.0, 5.0])) - 2.0) < 1e-12
