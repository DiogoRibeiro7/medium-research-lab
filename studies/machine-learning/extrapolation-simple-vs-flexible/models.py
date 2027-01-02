"""Model family shared by every part: simple fits, tree ensembles, a ReLU network, hybrid and gate.

All settings are fixed in the study design (README.md) and are not tuned on any test set.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
from numpy.typing import NDArray
from sklearn.compose import TransformedTargetRegressor
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import PoissonRegressor
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

Array = NDArray[np.float64]
SEED = 20270102


def boosting(seed: int, loss: str = "squared_error") -> HistGradientBoostingRegressor:
    """Gradient boosting with the design's settings."""
    return HistGradientBoostingRegressor(
        loss=loss,
        max_iter=500,
        learning_rate=0.05,
        max_leaf_nodes=31,
        min_samples_leaf=20,
        early_stopping=False,
        random_state=seed,
    )


def forest(seed: int, criterion: str = "squared_error") -> RandomForestRegressor:
    """Random forest with the design's settings."""
    return RandomForestRegressor(
        n_estimators=300,
        min_samples_leaf=5,
        max_features=1.0,
        criterion=criterion,
        n_jobs=-1,
        random_state=seed,
    )


def network(seed: int) -> TransformedTargetRegressor:
    """Two ReLU layers of 64 units on standardised inputs and target, early stopping."""
    inner = make_pipeline(
        StandardScaler(),
        MLPRegressor(
            hidden_layer_sizes=(64, 64),
            activation="relu",
            solver="adam",
            early_stopping=True,
            validation_fraction=0.1,
            max_iter=2000,
            random_state=seed,
        ),
    )
    return TransformedTargetRegressor(regressor=inner, transformer=StandardScaler())


@dataclass(frozen=True)
class LeastSquares:
    """Ordinary least squares by SVD, minimum norm when the design is rank deficient."""

    coef: Array

    @classmethod
    def fit(cls, design: Array, target: Array) -> LeastSquares:
        coef, *_ = np.linalg.lstsq(design, target, rcond=None)
        return cls(coef)

    def predict(self, design: Array) -> Array:
        return np.asarray(design @ self.coef, dtype=np.float64)


def poisson_glm(design: Array, deaths: Array, exposure: Array) -> PoissonRegressor:
    """Poisson GLM with log link and log exposure as offset (rate target, exposure weights).

    The design must not contain an intercept column; the regressor fits its own.
    """
    model = PoissonRegressor(alpha=0.0, solver="newton-cholesky", max_iter=1000, tol=1e-10)
    model.fit(design, deaths / exposure, sample_weight=exposure)
    return model


def leverage(train: Array, test: Array, tolerance: float = 1e-10) -> tuple[Array, Array]:
    """Leverage x'(X'X)^+ x of training and test rows in the training design X.

    Directions with a singular value below tolerance times the largest are dropped, so a
    column that is constant zero in training (a regime never seen) does not blow up.
    """
    _, singular, vt = np.linalg.svd(train, full_matrices=False)
    keep = singular > tolerance * singular[0]
    basis = vt[keep].T / singular[keep]
    h_train = np.sum((train @ basis) ** 2, axis=1)
    h_test = np.sum((test @ basis) ** 2, axis=1)
    return h_train, h_test


def gate(flexible: Array, simple: Array, h_test: Array, h_train: Array) -> tuple[Array, Array]:
    """Flexible prediction where the case's leverage is within the training maximum."""
    outside = h_test > h_train.max()
    return np.where(outside, simple, flexible), outside


def squared_error_deviance(observed: Array, predicted: Array) -> float:
    return float(np.sqrt(np.mean((observed - predicted) ** 2)))


def poisson_deviance(deaths: Array, expected: Array) -> float:
    """Total Poisson deviance; cells with zero deaths contribute 2 times the expected count."""
    expected = np.maximum(expected, 1e-300)
    with np.errstate(divide="ignore", invalid="ignore"):
        term = np.where(deaths > 0, deaths * np.log(deaths / expected), 0.0)
    return float(2.0 * np.sum(term - (deaths - expected)))


def easter(year: int) -> date:
    """Gregorian Easter Sunday (anonymous algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    el = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * el) // 451
    month = (h + el - 7 * m + 114) // 31
    day = (h + el - 7 * m + 114) % 31 + 1
    return date(year, month, day)


FIXED: dict[str, Sequence[tuple[int, int]]] = {
    "FR": ((1, 1), (5, 1), (5, 8), (7, 14), (8, 15), (11, 1), (11, 11), (12, 25)),
    "DE": ((1, 1), (5, 1), (10, 3), (12, 25), (12, 26)),
    "IT": ((1, 1), (1, 6), (4, 25), (5, 1), (6, 2), (8, 15), (11, 1), (12, 8), (12, 25), (12, 26)),
    "ES": ((1, 1), (1, 6), (5, 1), (8, 15), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
}
# Days after Easter Sunday: -2 Good Friday, 1 Easter Monday, 39 Ascension, 50 Whit Monday.
MOVABLE: dict[str, Sequence[int]] = {
    "FR": (1, 39, 50),
    "DE": (-2, 1, 39, 50),
    "IT": (1,),
    "ES": (-2,),
}


def national_holidays(country: str, years: range) -> set[date]:
    """National public holidays of the country (regional holidays are left out)."""
    out: set[date] = set()
    for year in years:
        out.update(date(year, m, d) for m, d in FIXED[country])
        sunday = easter(year)
        out.update(sunday + timedelta(days=k) for k in MOVABLE[country])
    return out
