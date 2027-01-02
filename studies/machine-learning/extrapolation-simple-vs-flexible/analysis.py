"""Simple and flexible models inside and outside the training range; no downloads.

Reads the three registry files pinned in inputs.json, checks every digest first, runs the four
parts of the design (README.md) and writes ``results.json`` and the case tables behind the figures.

    python analysis.py --registry /path/to/data-checkout --output /path/to/new-dir

``--reps`` lowers the number of simulation repetitions for a quick check (the design uses 100).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections.abc import Callable, Mapping
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

STUDY = Path(__file__).resolve().parent
sys.path.insert(0, str(STUDY))

import models  # noqa: E402
from models import SEED, Array, LeastSquares  # noqa: E402

REPS = 100
COUNTRIES = ("FR", "ES", "IT", "DE")
COUNTRY_NAMES = {"FR": "France", "ES": "Spain", "IT": "Italy", "DE": "Germany"}
AMPLITUDES = (0.0, 0.05, 0.1, 0.2, 0.3, 0.4)
OFFSETS = (0.0, 0.1, 0.2, 0.3, 0.4)
SLOPES = (1.0, 0.5, 0.0, -0.5, -1.0)
HEATING_GRID = np.arange(8.0, 20.01, 0.5)
COOLING_GRID = np.arange(14.0, 26.01, 0.5)
CATEGORICAL = ("smoking", "sex", "race_ethnicity", "education", "income_poverty", "prior_disease")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verified(root: Path, entry: Mapping[str, str]) -> Path:
    """Path of a pinned registry file, refused if its bytes differ from the pin."""
    path = root / entry["path"]
    if not path.is_file():
        raise FileNotFoundError(f"Missing pinned input: {entry['path']}")
    if sha256(path) != entry["sha256"]:
        raise ValueError(f"Digest mismatch: {entry['path']}")
    return path


def rounded(value: Any, digits: int = 4) -> Any:
    """Round floats in nested structures to a fixed number of significant digits."""
    if isinstance(value, dict):
        return {str(k): rounded(v, digits) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [rounded(v, digits) for v in value]
    if isinstance(value, float | np.floating):
        if not np.isfinite(value):
            return None
        return float(f"{float(value):.{digits}g}")
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    return value


# ---------------------------------------------------------------- Part A: simulation


def truth_a1(x: Array, amplitude: float) -> Array:
    return np.asarray(x + amplitude * np.sin(2 * np.pi * x), dtype=np.float64)


def fit_one_dimensional(x: Array, y: Array, seed: int) -> dict[str, Callable[[Array], Array]]:
    """Fit the model family on one input; return prediction functions of new inputs."""
    design = np.column_stack([np.ones_like(x), x])
    ols = LeastSquares.fit(design, y)
    features = x[:, None]
    gbm = models.boosting(seed).fit(features, y)
    rf = models.forest(seed).fit(features, y)
    net = models.network(seed).fit(features, y)
    residual = models.boosting(seed).fit(features, y - ols.predict(design))
    h_train, _ = models.leverage(design, design[:1])

    def simple(z: Array) -> Array:
        return ols.predict(np.column_stack([np.ones_like(z), z]))

    def gated(z: Array) -> Array:
        d = np.column_stack([np.ones_like(z), z])
        _, h_test = models.leverage(design, d)
        out, _ = models.gate(gbm.predict(z[:, None]), simple(z), h_test, h_train)
        return np.asarray(out, dtype=np.float64)

    return {
        "simple": simple,
        "boosting": lambda z: gbm.predict(z[:, None]),
        "forest": lambda z: rf.predict(z[:, None]),
        "network": lambda z: net.predict(z[:, None]),
        "hybrid": lambda z: simple(z) + residual.predict(z[:, None]),
        "gate": gated,
    }


def part_a(reps: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """Crossover map (A1), bend (A2) and hidden extrapolation (A3)."""
    bands = [("inside", 0.0, 1.0)] + [(f"{d:.1f}", 1.0 + d, 1.1 + d) for d in OFFSETS]
    names = ("simple", "boosting", "forest", "network", "hybrid", "gate")
    rmse: dict[tuple[float, str, str], list[float]] = {}
    illustration: dict[str, Any] = {}
    bend: dict[tuple[float, str], list[float]] = {}
    for amplitude in AMPLITUDES:
        for rep in range(reps):
            rng = np.random.default_rng([SEED, rep, round(amplitude * 100)])
            x = rng.uniform(0.0, 1.0, 400)
            y = truth_a1(x, amplitude) + rng.normal(0.0, 0.1, 400)
            fitted = fit_one_dimensional(x, y, SEED + rep)
            for band, low, high in bands:
                z = rng.uniform(low, high, 500)
                target = truth_a1(z, amplitude)
                for name in names:
                    error = models.squared_error_deviance(target, fitted[name](z))
                    rmse.setdefault((amplitude, band, name), []).append(error)
            if amplitude == 0.2 and rep == 0:
                grid = np.linspace(0.0, 1.5, 151)
                illustration = {
                    "amplitude": amplitude,
                    "x_train": x[:200].tolist(),
                    "y_train": y[:200].tolist(),
                    "grid": grid.tolist(),
                    "truth": truth_a1(grid, amplitude).tolist(),
                    **{name: fitted[name](grid).tolist() for name in names},
                }
            if amplitude == 0.0:
                z = rng.uniform(1.0, 1.5, 500)
                for slope in SLOPES:
                    target = 1.0 + slope * (z - 1.0)
                    for name in names:
                        error = models.squared_error_deviance(target, fitted[name](z))
                        bend.setdefault((slope, name), []).append(error)
    crossover = []
    for amplitude in AMPLITUDES:
        for band, _, _ in bands:
            row: dict[str, Any] = {"amplitude": amplitude, "band": band}
            for name in names:
                row[f"rmse_{name}"] = float(np.mean(rmse[(amplitude, band, name)]))
            simple = np.array(rmse[(amplitude, band, "simple")])
            boost = np.array(rmse[(amplitude, band, "boosting")])
            row["share_simple_beats_boosting"] = float(np.mean(simple < boost))
            row["log2_ratio_boosting_to_simple"] = float(
                np.log2(row["rmse_boosting"] / row["rmse_simple"])
            )
            crossover.append(row)
    bend_rows = [
        {"slope_beyond": slope, **{f"rmse_{n}": float(np.mean(bend[(slope, n)])) for n in names}}
        for slope in SLOPES
    ]
    hidden = part_a3(reps)
    results = {
        "reps": reps,
        "noise_sd": 0.1,
        "n_train": 400,
        "crossover": crossover,
        "bend": bend_rows,
        "hidden_extrapolation": hidden,
    }
    return results, illustration


def part_a3(reps: int) -> dict[str, Any]:
    """Two correlated inputs; test points inside both marginal ranges but off the joint cloud."""
    cov = np.array([[1.0, 0.9], [0.9, 1.0]])
    names = ("simple", "boosting", "forest", "network", "hybrid", "gate")
    errors: dict[tuple[str, str], list[float]] = {}
    range_flag, leverage_flag = [], []
    for rep in range(reps):
        rng = np.random.default_rng([SEED, rep, 303])
        x = rng.multivariate_normal([0.0, 0.0], cov, 400)
        y = x.sum(axis=1) + rng.normal(0.0, 0.1, 400)
        design = np.column_stack([np.ones(400), x])
        ols = LeastSquares.fit(design, y)
        gbm = models.boosting(SEED + rep).fit(x, y)
        rf = models.forest(SEED + rep).fit(x, y)
        net = models.network(SEED + rep).fit(x, y)
        residual = models.boosting(SEED + rep).fit(x, y - ols.predict(design))
        off = np.vstack(
            [
                rng.normal([1.5, -1.5], 0.05, (250, 2)),
                rng.normal([-1.5, 1.5], 0.05, (250, 2)),
            ]
        )
        on = rng.multivariate_normal([0.0, 0.0], cov, 500)
        for label, z in (("off_cloud", off), ("inside", on)):
            dz = np.column_stack([np.ones(len(z)), z])
            h_train, h_test = models.leverage(design, dz)
            simple = ols.predict(dz)
            boost = gbm.predict(z)
            gated, outside = models.gate(boost, simple, h_test, h_train)
            preds = {
                "simple": simple,
                "boosting": boost,
                "forest": rf.predict(z),
                "network": net.predict(z),
                "hybrid": simple + residual.predict(z),
                "gate": gated,
            }
            target = z.sum(axis=1)
            for name in names:
                errors.setdefault((label, name), []).append(
                    models.squared_error_deviance(target, preds[name])
                )
            if label == "off_cloud":
                within = np.all((z >= x.min(axis=0)) & (z <= x.max(axis=0)), axis=1)
                range_flag.append(float(np.mean(~within)))
                leverage_flag.append(float(np.mean(outside)))
    return {
        "correlation": 0.9,
        "share_flagged_by_range_check": float(np.mean(range_flag)),
        "share_flagged_by_leverage": float(np.mean(leverage_flag)),
        "rmse": {
            label: {n: float(np.mean(errors[(label, n)])) for n in names}
            for label in ("off_cloud", "inside")
        },
    }


# ---------------------------------------------------------------- Part B: electricity


def load_daily(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, parse_dates=["date"])
    frame = frame[(frame.load_coverage >= 0.9) & (frame.temp_hours >= 20)].copy()
    frame = frame.sort_values(["country", "date"]).reset_index(drop=True)
    previous = frame.groupby("country")["date"].shift(1)
    frame["temp_lag"] = frame.groupby("country")["temp_mean_c"].shift(1)
    frame = frame[(frame.date - previous).dt.days == 1].copy()
    frame["load_gw"] = frame.load_mean_mw / 1000.0
    return frame.reset_index(drop=True)


def calendar(frame: pd.DataFrame, country: str) -> pd.DataFrame:
    """Calendar features of the design."""
    days = frame.date.dt
    holidays = models.national_holidays(country, range(2015, 2027))
    out = pd.DataFrame(index=frame.index)
    for k in range(1, 7):
        out[f"weekday_{k}"] = (days.weekday == k).astype(float)
    out["holiday"] = frame.date.dt.date.map(lambda d: d in holidays).astype(float)
    month_day = days.month * 100 + days.day
    out["christmas_week"] = ((month_day >= 1224) | (month_day <= 101)).astype(float)
    out["august"] = (days.month == 8).astype(float)
    out["trend"] = (frame.date - pd.Timestamp("2020-01-01")).dt.days / 365.25
    angle = 2 * np.pi * (days.dayofyear - 1) / 365.25
    for k in (1, 2):
        out[f"sin_{k}"] = np.sin(k * angle)
        out[f"cos_{k}"] = np.cos(k * angle)
    return out


def degree_day_design(
    frame: pd.DataFrame, cal: pd.DataFrame, heating: float, cooling: float
) -> Array:
    t, lag = frame.temp_mean_c.to_numpy(), frame.temp_lag.to_numpy()
    cols = [
        np.ones(len(frame)),
        np.maximum(heating - t, 0.0),
        np.maximum(t - cooling, 0.0),
        np.maximum(heating - lag, 0.0),
        np.maximum(lag - cooling, 0.0),
    ]
    return np.column_stack([*cols, cal.to_numpy()])


def linear_design(frame: pd.DataFrame, cal: pd.DataFrame) -> Array:
    return np.column_stack(
        [
            np.ones(len(frame)),
            frame.temp_mean_c.to_numpy(),
            frame.temp_lag.to_numpy(),
            cal.to_numpy(),
        ]
    )


def tree_features(frame: pd.DataFrame, cal: pd.DataFrame) -> Array:
    weekday = frame.date.dt.weekday.to_numpy(dtype=float)
    keep = ["holiday", "christmas_week", "august", "trend", "sin_1", "cos_1", "sin_2", "cos_2"]
    return np.column_stack(
        [
            frame.temp_mean_c.to_numpy(),
            frame.temp_lag.to_numpy(),
            weekday,
            cal[keep].to_numpy(),
        ]
    )


def choose_breakpoints(frame: pd.DataFrame, cal: pd.DataFrame) -> tuple[float, float]:
    """Heating and cooling breakpoints minimising the training sum of squares (first on ties)."""
    y = frame.load_gw.to_numpy()
    best = (np.inf, 0.0, 0.0)
    for heating in HEATING_GRID:
        for cooling in COOLING_GRID:
            if heating > cooling:
                continue
            design = degree_day_design(frame, cal, heating, cooling)
            residual = y - LeastSquares.fit(design, y).predict(design)
            sse = float(residual @ residual)
            if sse < best[0] - 1e-9:
                best = (sse, float(heating), float(cooling))
    return best[1], best[2]


def electricity_fit(
    train: pd.DataFrame, test: pd.DataFrame, country: str
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Fit the family on training days and predict the test days (GW)."""
    cal_tr, cal_te = calendar(train, country), calendar(test, country)
    y = train.load_gw.to_numpy()
    heating, cooling = choose_breakpoints(train, cal_tr)
    d_tr = degree_day_design(train, cal_tr, heating, cooling)
    d_te = degree_day_design(test, cal_te, heating, cooling)
    dd = LeastSquares.fit(d_tr, y)
    lin_tr, lin_te = linear_design(train, cal_tr), linear_design(test, cal_te)
    lin = LeastSquares.fit(lin_tr, y)
    f_tr, f_te = tree_features(train, cal_tr), tree_features(test, cal_te)
    gbm = models.boosting(SEED).fit(f_tr, y)
    rf = models.forest(SEED).fit(f_tr, y)
    net = models.network(SEED).fit(f_tr, y)
    residual = models.boosting(SEED).fit(f_tr, y - dd.predict(d_tr))
    h_train, h_test = models.leverage(d_tr, d_te)
    simple = dd.predict(d_te)
    boost = gbm.predict(f_te)
    gated, outside = models.gate(boost, simple, h_test, h_train)
    out = pd.DataFrame(
        {
            "country": country,
            "date": test.date.dt.date.astype(str).to_numpy(),
            "temp": test.temp_mean_c.to_numpy(),
            "load": test.load_gw.to_numpy(),
            "degree_days": simple,
            "linear_temp": lin.predict(lin_te),
            "boosting": boost,
            "forest": rf.predict(f_te),
            "network": net.predict(f_te),
            "hybrid": simple + residual.predict(f_te),
            "gate": gated,
            "gated_to_simple": outside,
        }
    )
    info = {
        "heating_breakpoint": heating,
        "cooling_breakpoint": cooling,
        "n_train": len(train),
        "train_temp_min": float(train.temp_mean_c.min()),
        "train_temp_max": float(train.temp_mean_c.max()),
    }
    return out, info


def lagged_cooling_diagnostic(
    train: pd.DataFrame, test: pd.DataFrame, country: str
) -> dict[str, float]:
    """Coefficient of yesterday's cooling degree days in the one-branch fit (added after design).

    Reports the days in training whose previous day was above the cooling breakpoint, the
    fitted coefficient in GW per degree, and the mean of the same term on the test days.
    """
    cal = calendar(train, country)
    heating, cooling = choose_breakpoints(train, cal)
    fit = LeastSquares.fit(
        degree_day_design(train, cal, heating, cooling), train.load_gw.to_numpy()
    )
    return {
        "training_days_with_previous_day_above_cooling_breakpoint": int(
            (train.temp_lag > cooling).sum()
        ),
        "lagged_cooling_coefficient_gw_per_degree": float(fit.coef[4]),
        "mean_lagged_cooling_degree_days_on_test_days": float(
            np.maximum(test.temp_lag - cooling, 0.0).mean()
        ),
    }


def b3_without_season(
    train: pd.DataFrame, test: pd.DataFrame, country: str, heating: float, cooling: float
) -> dict[str, float]:
    """Degree-day model of B3 without the day-of-year harmonics and trend (added after design)."""
    drop = ["trend", "sin_1", "cos_1", "sin_2", "cos_2"]
    cal_tr = calendar(train, country).drop(columns=drop)
    cal_te = calendar(test, country).drop(columns=drop)
    d_tr = degree_day_design(train, cal_tr, heating, cooling)
    fit = LeastSquares.fit(d_tr, train.load_gw.to_numpy())
    pred = fit.predict(degree_day_design(test, cal_te, heating, cooling))
    mae = float(np.mean(np.abs(pred - test.load_gw.to_numpy())))
    return {
        "mae_gw": mae,
        "mae_pct": 100 * mae / float(test.load_gw.mean()),
        "bias_gw": float(np.mean(pred - test.load_gw.to_numpy())),
    }


ELECTRICITY_MODELS = (
    "degree_days",
    "linear_temp",
    "boosting",
    "forest",
    "network",
    "hybrid",
    "gate",
)


def electricity_scores(pred: pd.DataFrame) -> dict[str, Any]:
    mean_load = float(pred.load.mean())
    scores: dict[str, Any] = {"n": len(pred), "mean_load_gw": mean_load}
    for name in ELECTRICITY_MODELS:
        mae = float(np.mean(np.abs(pred[name] - pred.load)))
        scores[name] = {
            "mae_gw": mae,
            "mae_pct": 100 * mae / mean_load,
            "bias_gw": float(np.mean(pred[name] - pred.load)),
        }
    scores["share_gated_to_simple"] = float(pred.gated_to_simple.mean())
    return scores


def part_b(path: Path) -> tuple[dict[str, Any], pd.DataFrame, pd.DataFrame]:
    daily = load_daily(path)
    results: dict[str, Any] = {"days": {c: int((daily.country == c).sum()) for c in COUNTRIES}}
    tails_all, branch_all = [], []
    for country in COUNTRIES:
        frame = daily[daily.country == country].reset_index(drop=True)
        rng = np.random.default_rng([SEED, COUNTRIES.index(country), 1])
        entry: dict[str, Any] = {}
        # B1: whole weeks at random.
        iso = frame.date.dt.isocalendar()
        week = (iso.year * 100 + iso.week).to_numpy()
        weeks = np.unique(week)
        chosen = set(rng.choice(weeks, size=round(0.8 * len(weeks)), replace=False).tolist())
        is_train = np.isin(week, list(chosen))
        pred, info = electricity_fit(frame[is_train], frame[~is_train], country)
        entry["b1_inside"] = {**info, **electricity_scores(pred)}
        # B2: tails.
        q05, q95 = frame.temp_mean_c.quantile([0.05, 0.95])
        middle = frame.temp_mean_c.between(q05, q95)
        tails = frame[~middle]
        pred, info = electricity_fit(frame[middle], tails, country)
        hot = pred.temp > info["train_temp_max"]
        pred["side"] = np.where(hot, "hot", "cold")
        pred["distance"] = np.where(
            hot, pred.temp - info["train_temp_max"], info["train_temp_min"] - pred.temp
        )
        pred["distance_bin"] = pd.cut(
            pred.distance, [0, 1, 2, 3, np.inf], labels=["0-1", "1-2", "2-3", ">3"]
        )
        b2: dict[str, Any] = {**info, "q05": float(q05), "q95": float(q95)}
        for side in ("hot", "cold"):
            part = pred[pred.side == side]
            b2[side] = electricity_scores(part)
            b2[side]["by_distance"] = {
                str(b): electricity_scores(part[part.distance_bin == b])
                for b in ("0-1", "1-2", "2-3", ">3")
                if (part.distance_bin == b).any()
            }
        entry["b2_tails"] = b2
        tails_all.append(pred)
        # B3: one branch.
        cold_days = frame[frame.temp_mean_c <= 14.0]
        hot_days = frame[frame.temp_mean_c >= 22.0]
        pred, info = electricity_fit(cold_days, hot_days, country)
        entry["b3_one_branch"] = {**info, **electricity_scores(pred)}
        entry["added_after_design_b3_lagged_cooling"] = lagged_cooling_diagnostic(
            cold_days, hot_days, country
        )
        entry["added_after_design_b3_degree_days_without_season_and_trend"] = b3_without_season(
            cold_days, hot_days, country, info["heating_breakpoint"], info["cooling_breakpoint"]
        )
        branch_all.append(pred)
        # B4: time.
        early = frame[frame.date.dt.year <= 2021]
        late = frame[frame.date.dt.year >= 2022]
        pred, info = electricity_fit(early, late, country)
        beyond = (pred.temp > info["train_temp_max"]) | (pred.temp < info["train_temp_min"])
        entry["b4_time"] = {
            **info,
            **electricity_scores(pred),
            "beyond_training_range": electricity_scores(pred[beyond]) if beyond.any() else None,
            "by_year": {
                str(y): electricity_scores(pred[pred.date.str[:4] == str(y)])
                for y in range(2022, 2026)
            },
        }
        results[country] = entry
    tails = pd.concat(tails_all, ignore_index=True)
    branch = pd.concat(branch_all, ignore_index=True)
    pooled: dict[str, Any] = {}
    for side in ("hot", "cold"):
        part = tails[tails.side == side]
        pooled[side] = {}
        for b in ("0-1", "1-2", "2-3", ">3"):
            sub = part[part.distance_bin == b]
            if len(sub) == 0:
                continue
            row: dict[str, Any] = {"n": len(sub)}
            for name in ELECTRICITY_MODELS:
                # Mean over days of absolute error as a share of the country's test mean load.
                share = []
                for country in COUNTRIES:
                    c = sub[sub.country == country]
                    if len(c):
                        ref = part[part.country == country].load.mean()
                        share.extend((np.abs(c[name] - c.load) / ref * 100).tolist())
                row[name] = float(np.mean(share))
            pooled[side][b] = row
    results["b2_pooled_pct_by_distance"] = pooled
    return results, tails, branch


# ---------------------------------------------------------------- Part C: mortality


def load_cells(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    frame = frame[frame.age_band != "80+"].copy()
    lower = frame.age_band.str.split("-").str[0].astype(int)
    frame["age"] = lower + 2.5 + frame.year + 0.5
    frame["exposure"] = frame.person_months / 12.0
    frame = frame[frame.exposure > 0].reset_index(drop=True)
    frame["cell"] = frame[[*CATEGORICAL, "age_band"]].astype(str).agg("|".join, axis=1)
    return frame


class MortalityDesign:
    """One-hot coding fixed on the full table, so training subsets share the same columns."""

    def __init__(self, frame: pd.DataFrame) -> None:
        self.levels = {c: sorted(frame[c].astype(str).unique()) for c in CATEGORICAL}

    def dummies(self, frame: pd.DataFrame) -> Array:
        cols = []
        for c in CATEGORICAL:
            for level in self.levels[c][1:]:
                cols.append((frame[c].astype(str) == level).to_numpy(dtype=float))
        return np.column_stack(cols)

    def glm(self, frame: pd.DataFrame) -> Array:
        return np.column_stack([frame.age.to_numpy(), self.dummies(frame)])

    def codes(self, frame: pd.DataFrame) -> Array:
        cols = [frame.age.to_numpy()]
        for c in CATEGORICAL:
            mapping = {v: i for i, v in enumerate(self.levels[c])}
            cols.append(frame[c].astype(str).map(mapping).to_numpy(dtype=float))
        return np.column_stack(cols)


MORTALITY_MODELS = ("gompertz", "boosting", "forest", "hybrid", "gate")


def mortality_fit(
    design: MortalityDesign, train: pd.DataFrame, test: pd.DataFrame
) -> tuple[pd.DataFrame, Any]:
    """Expected deaths of the test cells under each model."""
    e_tr, e_te = train.exposure.to_numpy(), test.exposure.to_numpy()
    y_tr = train.deaths.to_numpy(dtype=float)
    g_tr, g_te = design.glm(train), design.glm(test)
    glm = models.poisson_glm(g_tr, y_tr, e_tr)
    rate_glm_tr, rate_glm_te = glm.predict(g_tr), glm.predict(g_te)
    c_tr, c_te = design.codes(train), design.codes(test)
    categorical = [False] + [True] * len(CATEGORICAL)
    gbm = models.boosting(SEED, loss="poisson").set_params(categorical_features=categorical)
    gbm.fit(c_tr, y_tr / e_tr, sample_weight=e_tr)
    rf = models.forest(SEED, criterion="poisson").fit(g_tr, y_tr / e_tr, sample_weight=e_tr)
    expected_tr = e_tr * rate_glm_tr
    hyb = models.boosting(SEED, loss="poisson").set_params(categorical_features=categorical)
    hyb.fit(c_tr, y_tr / expected_tr, sample_weight=expected_tr)
    lev_tr = np.column_stack([np.ones(len(train)), g_tr])
    lev_te = np.column_stack([np.ones(len(test)), g_te])
    h_train, h_test = models.leverage(lev_tr, lev_te)
    simple = e_te * rate_glm_te
    boost = e_te * gbm.predict(c_te)
    gated, outside = models.gate(boost, simple, h_test, h_train)
    return pd.DataFrame(
        {
            "age": test.age.to_numpy(),
            "deaths": test.deaths.to_numpy(dtype=float),
            "exposure": e_te,
            "gompertz": simple,
            "boosting": boost,
            "forest": e_te * rf.predict(g_te),
            "hybrid": e_te * rate_glm_te * hyb.predict(c_te),
            "gate": gated,
            "gated_to_simple": outside,
        }
    ), glm


def mortality_scores(pred: pd.DataFrame) -> dict[str, Any]:
    deaths = pred.deaths.to_numpy()
    out: dict[str, Any] = {
        "cells": len(pred),
        "deaths": int(deaths.sum()),
        "person_years": float(pred.exposure.sum()),
    }
    for name in MORTALITY_MODELS:
        expected = pred[name].to_numpy()
        out[name] = {
            "deviance_per_death": models.poisson_deviance(deaths, expected)
            / max(deaths.sum(), 1.0),
            "predicted_over_observed": float(expected.sum() / max(deaths.sum(), 1e-12)),
        }
    out["share_gated_to_simple"] = float(pred.gated_to_simple.mean())
    return out


def part_c(path: Path) -> tuple[dict[str, Any], pd.DataFrame, dict[str, Any]]:
    cells = load_cells(path)
    design = MortalityDesign(cells)
    results: dict[str, Any] = {
        "cells": len(cells),
        "deaths": int(cells.deaths.sum()),
        "person_years": float(cells.exposure.sum()),
        "age_min": float(cells.age.min()),
        "age_max": float(cells.age.max()),
    }
    rng = np.random.default_rng([SEED, 3])
    ids = np.unique(cells.cell)
    chosen = set(rng.choice(ids, size=round(0.8 * len(ids)), replace=False).tolist())
    is_train = cells.cell.isin(chosen).to_numpy()
    pred, _ = mortality_fit(design, cells[is_train], cells[~is_train])
    results["c1_inside"] = mortality_scores(pred)
    young = cells[cells.age < 65]
    old = cells[cells.age >= 65]
    pred, glm = mortality_fit(design, young, old)
    results["c2_upward"] = mortality_scores(pred)
    results["c2_upward"]["gompertz_age_coefficient"] = float(glm.coef_[0])
    pred["bin"] = (np.floor(pred.age / 5) * 5).astype(int)
    results["c2_upward"]["by_age"] = {
        f"{b}-{b + 5}": mortality_scores(pred[pred.bin == b]) for b in sorted(pred.bin.unique())
    }
    # Fitted rates on an age grid for one reference profile, and crude observed rates.
    reference = {
        "smoking": "never",
        "sex": "male",
        "race_ethnicity": "non-hispanic-white",
        "education": "some-college",
        "income_poverty": "1.3-3.5",
        "prior_disease": "no",
    }
    grid = pd.DataFrame({"age": np.arange(23.0, 98.01, 1.0)})
    for k, v in reference.items():
        grid[k] = v
    grid["exposure"] = 1.0
    grid["deaths"] = 0.0
    curve, _ = mortality_fit(design, young, grid)
    cells["bin"] = np.floor(cells.age).astype(int)
    crude = cells.groupby("bin").agg(deaths=("deaths", "sum"), exposure=("exposure", "sum"))
    crude = crude[crude.exposure >= 500]
    figure_curve = {
        "reference": reference,
        "age": grid.age.tolist(),
        **{m: (curve[m] * 1000).tolist() for m in ("gompertz", "boosting", "forest", "hybrid")},
        "crude_age": crude.index.astype(float).tolist(),
        "crude_rate_per_1000": (crude.deaths / crude.exposure * 1000).tolist(),
    }
    window = {}
    for upper in range(35, 71, 5):
        train = cells[cells.age < upper]
        test = cells[(cells.age >= upper) & (cells.age < upper + 10)]
        p, g = mortality_fit(design, train, test)
        window[str(upper)] = {**mortality_scores(p), "gompertz_age_coefficient": float(g.coef_[0])}
    results["c3_training_window"] = window
    everything, g_all = mortality_fit(design, cells, cells)
    everything["bin"] = (np.floor(everything.age / 5) * 5).astype(int)
    results["added_after_design_gompertz_all_ages_in_sample"] = {
        "gompertz_age_coefficient": float(g_all.coef_[0]),
        "by_age": {
            f"{b}-{b + 5}": float(
                everything[everything.bin == b].gompertz.sum()
                / max(everything[everything.bin == b].deaths.sum(), 1e-12)
            )
            for b in sorted(everything.bin.unique())
            if b >= 60
        },
    }
    return results, pred, figure_curve


# ---------------------------------------------------------------- Part D: house prices


def load_hpi(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, header=None, names=["state", "year", "quarter", "index"])
    frame["t"] = frame.year * 4 + frame.quarter - 1
    frame["log"] = np.log(frame["index"])
    return frame.sort_values(["state", "t"]).reset_index(drop=True)


def hpi_panel(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for state, g in frame.groupby("state"):
        level = dict(zip(g.t, g.log, strict=True))
        for t in g.t:
            need = (t - 8, t - 4, t, t + 4)
            if all(k in level for k in need):
                rows.append(
                    {
                        "state": state,
                        "t": t,
                        "quarter": t % 4 + 1,
                        "l0": level[t],
                        "l4": level[t - 4],
                        "l8": level[t - 8],
                        "target": level[t + 4],
                    }
                )
    panel = pd.DataFrame(rows)
    panel["g0"] = panel.l0 - panel.l4
    panel["g4"] = panel.l4 - panel.l8
    panel["growth_target"] = panel.target - panel.l0
    return panel


def part_d(path: Path) -> tuple[dict[str, Any], pd.DataFrame]:
    panel = hpi_panel(load_hpi(path))
    states = sorted(panel.state.unique())
    target_t = panel.t + 4
    train = panel[target_t <= 2019 * 4 + 3].reset_index(drop=True)
    test = panel[(panel.t >= 2020 * 4) & (target_t <= 2024 * 4 + 3)].reset_index(drop=True)

    def fixed(frame: pd.DataFrame) -> Array:
        q = [(frame.quarter == k).to_numpy(dtype=float) for k in (2, 3, 4)]
        s = [(frame.state == st).to_numpy(dtype=float) for st in states[1:]]
        return np.column_stack([*q, *s])

    lev_tr = np.column_stack(
        [np.ones(len(train)), train[["l0", "l4", "l8"]].to_numpy(), fixed(train)]
    )
    lev_te = np.column_stack([np.ones(len(test)), test[["l0", "l4", "l8"]].to_numpy(), fixed(test)])
    gro_tr = np.column_stack([np.ones(len(train)), train[["g0", "g4"]].to_numpy(), fixed(train)])
    gro_te = np.column_stack([np.ones(len(test)), test[["g0", "g4"]].to_numpy(), fixed(test)])
    y_lev, y_gro = train.target.to_numpy(), train.growth_target.to_numpy()
    preds: dict[str, Array] = {"no_change": test.l0.to_numpy()}
    ols = LeastSquares.fit(lev_tr, y_lev)
    preds["level_simple"] = ols.predict(lev_te)
    for name, factory in (
        ("boosting", models.boosting),
        ("forest", models.forest),
        ("network", models.network),
    ):
        preds[f"level_{name}"] = factory(SEED).fit(lev_tr[:, 1:], y_lev).predict(lev_te[:, 1:])
    residual = models.boosting(SEED).fit(lev_tr[:, 1:], y_lev - ols.predict(lev_tr))
    preds["level_hybrid"] = preds["level_simple"] + residual.predict(lev_te[:, 1:])
    h_train, h_test = models.leverage(lev_tr, lev_te)
    preds["level_gate"], outside = models.gate(
        preds["level_boosting"], preds["level_simple"], h_test, h_train
    )
    base = test.l0.to_numpy()
    preds["growth_simple"] = base + LeastSquares.fit(gro_tr, y_gro).predict(gro_te)
    for name, factory in (
        ("boosting", models.boosting),
        ("forest", models.forest),
        ("network", models.network),
    ):
        preds[f"growth_{name}"] = base + factory(SEED).fit(gro_tr[:, 1:], y_gro).predict(
            gro_te[:, 1:]
        )
    truth = test.target.to_numpy()
    train_max = (
        pd.concat(
            [
                train[["state", "target"]].rename(columns={"target": "v"}),
                train[["state", "l0"]].rename(columns={"l0": "v"}),
            ]
        )
        .groupby("state")
        .v.max()
    )
    above = truth > test.state.map(train_max).to_numpy()
    pooled_max = float(max(train.target.max(), train.l0.max()))
    results: dict[str, Any] = {
        "rows_train": len(train),
        "rows_test": len(test),
        "states": len(states),
        "share_test_targets_above_state_training_max": float(np.mean(above)),
        "share_gated_to_simple": float(np.mean(outside)),
        "added_after_design_share_test_targets_above_pooled_training_max": float(
            np.mean(truth > pooled_max)
        ),
        "added_after_design_test_leverage_over_training_max": {
            "median": float(np.median(h_test) / h_train.max()),
            "max": float(h_test.max() / h_train.max()),
        },
        "mae_log_points": {k: float(np.mean(np.abs(v - truth)) * 100) for k, v in preds.items()},
        "mae_log_points_above_max": {
            k: float(np.mean(np.abs(v[above] - truth[above])) * 100) for k, v in preds.items()
        },
        "mae_log_points_not_above_max": {
            k: float(np.mean(np.abs(v[~above] - truth[~above])) * 100) for k, v in preds.items()
        },
        "bias_log_points": {k: float(np.mean(v - truth) * 100) for k, v in preds.items()},
    }
    by_year = {}
    target_year = (test.t + 4) // 4
    for year in range(2021, 2025):
        m = (target_year == year).to_numpy()
        by_year[str(year)] = {
            k: float(np.mean(np.abs(v[m] - truth[m])) * 100) for k, v in preds.items()
        }
    results["mae_by_target_year"] = by_year
    table = test[["state", "t"]].copy()
    table["target_t"] = table.t + 4
    table["truth"] = truth
    for k, v in preds.items():
        table[k] = v
    table["above_training_max"] = above
    return results, table


# ---------------------------------------------------------------- summary


def summary(
    a: dict[str, Any], b: dict[str, Any], c: dict[str, Any], d: dict[str, Any]
) -> list[dict[str, Any]]:
    """Simple model, boosting, hybrid and gate in each design, and ratios to the better pure one."""
    rows: list[dict[str, Any]] = []

    def add(
        design: str, metric: str, simple: float, boost: float, hybrid: float, gate: float
    ) -> None:
        best = min(simple, boost)
        rows.append(
            {
                "design": design,
                "metric": metric,
                "simple": simple,
                "boosting": boost,
                "hybrid": hybrid,
                "gate": gate,
                "hybrid_over_best_pure": hybrid / best,
                "gate_over_best_pure": gate / best,
            }
        )

    for row in a["crossover"]:
        if row["amplitude"] == 0.2 and row["band"] in ("inside", "0.2"):
            label = "A1 inside" if row["band"] == "inside" else "A1 outside, d = 0.2"
            add(
                label,
                "RMSE",
                row["rmse_simple"],
                row["rmse_boosting"],
                row["rmse_hybrid"],
                row["rmse_gate"],
            )
    for key, label in (
        ("b1_inside", "B1 inside"),
        ("b3_one_branch", "B3 one branch"),
        ("b4_time", "B4 time"),
    ):
        vals = {
            m: np.mean([b[c_][key][m]["mae_pct"] for c_ in COUNTRIES])
            for m in ("degree_days", "boosting", "hybrid", "gate")
        }
        add(
            label,
            "MAE % of load, mean of 4 countries",
            vals["degree_days"],
            vals["boosting"],
            vals["hybrid"],
            vals["gate"],
        )
    for side in ("hot", "cold"):
        vals = {
            m: np.mean([b[c_]["b2_tails"][side][m]["mae_pct"] for c_ in COUNTRIES])
            for m in ("degree_days", "boosting", "hybrid", "gate")
        }
        add(
            f"B2 {side} tail",
            "MAE % of load, mean of 4 countries",
            vals["degree_days"],
            vals["boosting"],
            vals["hybrid"],
            vals["gate"],
        )
    for key, label in (("c1_inside", "C1 inside"), ("c2_upward", "C2 ages 65+")):
        s = c[key]
        add(
            label,
            "Poisson deviance per death",
            s["gompertz"]["deviance_per_death"],
            s["boosting"]["deviance_per_death"],
            s["hybrid"]["deviance_per_death"],
            s["gate"]["deviance_per_death"],
        )
    m = d["mae_log_points"]
    add(
        "D levels",
        "MAE, log points",
        m["level_simple"],
        m["level_boosting"],
        m["level_hybrid"],
        m["level_gate"],
    )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reps", type=int, default=REPS)
    args = parser.parse_args()
    pins = json.loads((STUDY / "inputs.json").read_text(encoding="utf-8"))
    paths = {k: verified(args.registry, v) for k, v in pins["files"].items()}
    args.output.mkdir(parents=True, exist_ok=True)
    started = time.time()
    a, illustration = part_a(args.reps)
    print(f"Part A done ({time.time() - started:.0f} s)", flush=True)
    b, tails, branch = part_b(paths["daily_load_temperature"])
    print(f"Part B done ({time.time() - started:.0f} s)", flush=True)
    c, ages, curve = part_c(paths["nhanes_person_years"])
    print(f"Part C done ({time.time() - started:.0f} s)", flush=True)
    d, hpi = part_d(paths["fhfa_state_hpi"])
    print(f"Part D done ({time.time() - started:.0f} s)", flush=True)
    results = {
        "study": "extrapolation-simple-vs-flexible",
        "seed": SEED,
        "registry_commit": pins["registry_commit"],
        "inputs": {k: v["sha256"] for k, v in pins["files"].items()},
        "run_date": date.today().isoformat(),
        "part_a_simulation": a,
        "part_b_electricity": b,
        "part_c_mortality": c,
        "part_d_house_prices": d,
        "summary": summary(a, b, c, d),
    }
    (args.output / "results.json").write_text(
        json.dumps(rounded(results), indent=1) + "\n", encoding="utf-8"
    )
    (args.output / "illustration.json").write_text(
        json.dumps(rounded(illustration, 6)) + "\n", encoding="utf-8"
    )
    (args.output / "mortality_curve.json").write_text(
        json.dumps(rounded(curve, 6)) + "\n", encoding="utf-8"
    )
    tails.round(4).to_csv(args.output / "electricity_tails.csv", index=False)
    branch.round(4).to_csv(args.output / "electricity_one_branch.csv", index=False)
    ages.round(6).to_csv(args.output / "mortality_upward.csv", index=False)
    hpi.round(6).to_csv(args.output / "house_prices_test.csv", index=False)
    print(f"Wrote {args.output} ({time.time() - started:.0f} s)")


if __name__ == "__main__":
    main()
