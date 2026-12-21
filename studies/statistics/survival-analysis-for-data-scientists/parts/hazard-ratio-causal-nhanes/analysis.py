"""Part 11: why a hazard ratio is not a causal effect, on smoking and mortality in NHANES.

python analysis.py --registry /path/to/data --output /path/to/new-dir

Reads the registry dataset nhanes-smoking-mortality-cells-2026-12-21, pinned in
inputs.json: person-year cells of US adults aged 20 and over in the National
Health and Nutrition Examination Survey 1999-2018, by smoking status at the
interview (never, former, current), five-year age band, sex, race and Hispanic
origin, education, income-to-poverty ratio and prior disease, followed to death
or 31 December 2019, with counts and sums of the pooled interview weight.

Every estimate uses the survey weights, rescaled to sum to the number of
persons. The analysis fits:

- piecewise-exponential proportional hazards models with one baseline hazard
  per year of follow-up (the grouped-time form of the Cox model), crude, adjusted
  for age and sex, for all confounders, and for all confounders plus prior
  disease, a possible mediator;
- the same model with a hazard ratio for each period of follow-up (years 0-4,
  5-9 and 10-20);
- standardised survival curves (the parametric g-formula): the period model
  predicts every confounder cell's survival under each smoking status, averaged
  over the confounder distribution of all adults, with risks, restricted mean
  survival times to 15 years, marginal hazards and the make-up of survivors;
- inverse probability weighting: a multinomial logistic model of smoking status
  on the confounders, stabilised weights, weighted life tables and a marginal
  structural hazard ratio.

Uncertainty comes from 200 bootstrap samples of persons reconstructed from the
cells (cell, year of leaving follow-up, death or censoring). The cells keep no
survey strata or primary sampling units, so the intervals ignore the survey
design. Every number goes to results.json.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
from scipy import sparse

Array = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]

HERE = Path(__file__).resolve().parent
SMOKING = ("never", "former", "current")
AGE_BANDS = (
    "20-24",
    "25-29",
    "30-34",
    "35-39",
    "40-44",
    "45-49",
    "50-54",
    "55-59",
    "60-64",
    "65-69",
    "70-74",
    "75-79",
    "80+",
)
AGE_MIDPOINTS = dict(
    zip(
        AGE_BANDS,
        (22.0, 27.0, 32.0, 37.0, 42.0, 47.0, 52.0, 57.0, 62.0, 67.0, 72.0, 77.0, 84.0),
        strict=True,
    )
)
# first level is the reference
LEVELS: dict[str, tuple[str, ...]] = {
    "age_band": ("40-44", *(band for band in AGE_BANDS if band != "40-44")),
    "sex": ("male", "female"),
    "race_ethnicity": ("non-hispanic-white", "non-hispanic-black", "hispanic", "other"),
    "education": (
        "college-graduate",
        "some-college",
        "high-school",
        "less-than-high-school",
        "unknown",
    ),
    "income_poverty": ("3.5-plus", "1.3-3.5", "below-1.3", "unknown"),
    "prior_disease": ("no", "yes", "unknown"),
}
CONFOUNDERS = ("age_band", "sex", "race_ethnicity", "education", "income_poverty")
YEARS = 21
HORIZON = 15
PERIODS = ((0, 5), (5, 10), (10, YEARS))
PERIOD_LABELS = ("0-4", "5-9", "10-20")
BOOTSTRAP = 200
SEED = 20261221


# Inputs -----------------------------------------------------------------------------------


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


@dataclass
class Cells:
    """Baseline cells and their yearly counts (cells x years)."""

    keys: list[dict[str, str]]
    persons: Array
    deaths: Array
    deaths_heart: Array
    deaths_cancer: Array
    deaths_respiratory: Array
    person_years: Array
    w_persons: Array
    w_deaths: Array
    w_person_years: Array

    @property
    def smoking(self) -> list[str]:
        return [key["smoking"] for key in self.keys]


def read_cells(path: Path) -> Cells:
    text = gzip.decompress(path.read_bytes()).decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(text)))
    names = ("smoking", *LEVELS)
    index: dict[tuple[str, ...], int] = {}
    keys: list[dict[str, str]] = []
    for row in rows:
        key = tuple(row[name] for name in names)
        if key not in index:
            index[key] = len(keys)
            keys.append(dict(zip(names, key, strict=True)))
    shape = (len(keys), YEARS)
    arrays = {name: np.zeros(shape) for name in Cells.__dataclass_fields__ if name != "keys"}
    for row in rows:
        c = index[tuple(row[name] for name in names)]
        k = int(row["year"])
        arrays["persons"][c, k] = float(row["persons"])
        arrays["deaths"][c, k] = float(row["deaths"])
        arrays["deaths_heart"][c, k] = float(row["deaths_heart"])
        arrays["deaths_cancer"][c, k] = float(row["deaths_cancer"])
        arrays["deaths_respiratory"][c, k] = float(row["deaths_respiratory"])
        arrays["person_years"][c, k] = float(row["person_months"]) / 12.0
        arrays["w_persons"][c, k] = float(row["weighted_persons"])
        arrays["w_deaths"][c, k] = float(row["weighted_deaths"])
        arrays["w_person_years"][c, k] = float(row["weighted_person_months"]) / 12.0
    return Cells(keys=keys, **arrays)


# Bootstrap of persons reconstructed from the cells -----------------------------------------


@dataclass
class PersonTypes:
    """Groups of persons with the same cell, year of leaving and status, and maps to cell-years."""

    counts: Array
    to_persons: sparse.csr_matrix
    to_deaths: sparse.csr_matrix
    to_person_years: sparse.csr_matrix
    to_w_persons: sparse.csr_matrix
    to_w_deaths: sparse.csr_matrix
    to_w_person_years: sparse.csr_matrix


def person_types(cells: Cells) -> PersonTypes:
    n_cells = len(cells.keys)
    following = np.zeros_like(cells.persons)
    following[:, :-1] = cells.persons[:, 1:]
    w_following = np.zeros_like(cells.w_persons)
    w_following[:, :-1] = cells.w_persons[:, 1:]
    exits = cells.persons - following
    w_exits = cells.w_persons - w_following
    exit_years = cells.person_years - following
    w_exit_years = cells.w_person_years - w_following
    rows: dict[str, list[int]] = {name: [] for name in ("p", "d", "py", "wp", "wd", "wpy")}
    cols: dict[str, list[int]] = {name: [] for name in rows}
    vals: dict[str, list[float]] = {name: [] for name in rows}
    counts: list[float] = []

    def put(name: str, row: int, col: int, value: float) -> None:
        rows[name].append(row)
        cols[name].append(col)
        vals[name].append(value)

    for c in range(n_cells):
        for k in range(YEARS):
            leaving = exits[c, k]
            if leaving <= 0:
                continue
            last_years = exit_years[c, k] / leaving
            w_last_years = w_exit_years[c, k] / w_exits[c, k] if w_exits[c, k] > 0 else 0.0
            died = cells.deaths[c, k]
            for status, number in ((1, died), (0, leaving - died)):
                if number <= 0:
                    continue
                if status == 1:
                    weight = cells.w_deaths[c, k] / died
                else:
                    weight = (w_exits[c, k] - cells.w_deaths[c, k]) / number
                t = len(counts)
                counts.append(number)
                for year in range(k + 1):
                    cell_year = c * YEARS + year
                    put("p", cell_year, t, 1.0)
                    put("wp", cell_year, t, weight)
                    if year < k:
                        put("py", cell_year, t, 1.0)
                        put("wpy", cell_year, t, weight)
                    else:
                        put("py", cell_year, t, last_years)
                        put("wpy", cell_year, t, weight * w_last_years)
                if status == 1:
                    put("d", c * YEARS + k, t, 1.0)
                    put("wd", c * YEARS + k, t, weight)
    shape = (n_cells * YEARS, len(counts))

    def matrix(name: str) -> sparse.csr_matrix:
        return sparse.csr_matrix((vals[name], (rows[name], cols[name])), shape=shape)

    return PersonTypes(
        counts=np.asarray(counts),
        to_persons=matrix("p"),
        to_deaths=matrix("d"),
        to_person_years=matrix("py"),
        to_w_persons=matrix("wp"),
        to_w_deaths=matrix("wd"),
        to_w_person_years=matrix("wpy"),
    )


def resampled(cells: Cells, types: PersonTypes, draw: Array) -> Cells:
    n_cells = len(cells.keys)

    def shaped(m: sparse.csr_matrix) -> Array:
        return np.asarray(m @ draw).reshape(n_cells, YEARS)

    zero = np.zeros((n_cells, YEARS))
    return Cells(
        keys=cells.keys,
        persons=shaped(types.to_persons),
        deaths=shaped(types.to_deaths),
        deaths_heart=zero,
        deaths_cancer=zero,
        deaths_respiratory=zero,
        person_years=shaped(types.to_person_years),
        w_persons=shaped(types.to_w_persons),
        w_deaths=shaped(types.to_w_deaths),
        w_person_years=shaped(types.to_w_person_years),
    )


# Grouped-time proportional hazards ----------------------------------------------------------


def dummies(keys: Sequence[Mapping[str, str]], variables: Sequence[str]) -> tuple[Array, list[str]]:
    columns: list[Array] = []
    names: list[str] = []
    for variable in variables:
        for level in LEVELS[variable][1:]:
            columns.append(np.array([1.0 if key[variable] == level else 0.0 for key in keys]))
            names.append(f"{variable}={level}")
    if not columns:
        return np.zeros((len(keys), 0)), names
    return np.column_stack(columns), names


def smoking_terms(keys: Sequence[Mapping[str, str]], by_period: bool) -> tuple[Array, list[str]]:
    """Smoking columns for each year: years x cells x terms."""
    status = np.array([key["smoking"] for key in keys])
    terms: list[Array] = []
    names: list[str] = []
    for level in SMOKING[1:]:
        indicator = (status == level).astype(float)
        if not by_period:
            terms.append(np.tile(indicator, (YEARS, 1)))
            names.append(f"smoking={level}")
            continue
        for (low, high), label in zip(PERIODS, PERIOD_LABELS, strict=True):
            mask = np.array([1.0 if low <= k < high else 0.0 for k in range(YEARS)])
            terms.append(mask[:, None] * indicator[None, :])
            names.append(f"smoking={level}:years {label}")
    return np.stack(terms, axis=2), names


def design(
    keys: Sequence[Mapping[str, str]],
    covariates: Sequence[str],
    by_period: bool = False,
    smoking: bool = True,
) -> tuple[Array, list[str]]:
    """Design array, years x cells x columns."""
    fixed, fixed_names = dummies(keys, covariates)
    blocks = [np.broadcast_to(fixed[None, :, :], (YEARS, *fixed.shape))]
    names = list(fixed_names)
    if smoking:
        varying, varying_names = smoking_terms(keys, by_period)
        blocks.insert(0, varying)
        names = varying_names + names
    return np.concatenate(blocks, axis=2), names


@dataclass
class Fit:
    coefficients: Array
    covariance: Array
    baseline: Array  # hazard per person-year in each year at zero covariates
    names: list[str]
    loglik: float
    iterations: int


def fit_grouped(x: Array, deaths: Array, person_years: Array, start: Array | None = None) -> Fit:
    """Maximum likelihood for hazard = baseline[year] x exp(x beta), constant within each year.

    x: years x cells x p; deaths and person_years: cells x years. The baseline is
    profiled out, which gives the grouped-time partial likelihood.
    """
    _, _, p = x.shape
    d_k = deaths.sum(axis=0)
    u = np.einsum("ck,kcp->p", deaths, x)
    beta = np.zeros(p) if start is None else start.copy()

    def pieces(b: Array) -> tuple[float, Array, Array, Array]:
        eta = x @ b  # years x cells
        w = person_years.T * np.exp(eta)
        s0 = w.sum(axis=1)
        s1 = np.einsum("kc,kcp->kp", w, x)
        active = d_k > 0
        loglik = float(np.einsum("ck,kc->", deaths, eta) - np.sum(d_k[active] * np.log(s0[active])))
        return loglik, w, s0, s1

    loglik, w, s0, s1 = pieces(beta)
    iterations = 0
    for _ in range(1, 100):
        iterations += 1
        active = d_k > 0
        gradient = u - np.sum(d_k[active, None] * s1[active] / s0[active, None], axis=0)
        s2 = np.matmul((x * w[:, :, None]).transpose(0, 2, 1), x)
        mean = s1[active] / s0[active, None]
        hessian = np.sum(
            d_k[active, None, None]
            * (s2[active] / s0[active, None, None] - mean[:, :, None] * mean[:, None, :]),
            axis=0,
        )
        step = np.linalg.solve(hessian, gradient)
        scale = 1.0
        while True:
            trial = beta + scale * step
            new = pieces(trial)
            if new[0] >= loglik - 1e-9 or scale < 1e-4:
                break
            scale /= 2
        beta = trial
        loglik, w, s0, s1 = new
        if np.max(np.abs(scale * step)) < 1e-10:
            break
    active = d_k > 0
    mean = s1[active] / s0[active, None]
    s2 = np.matmul((x * w[:, :, None]).transpose(0, 2, 1), x)
    hessian = np.sum(
        d_k[active, None, None]
        * (s2[active] / s0[active, None, None] - mean[:, :, None] * mean[:, None, :]),
        axis=0,
    )
    with np.errstate(divide="ignore"):
        baseline = np.where(s0 > 0, d_k / np.where(s0 > 0, s0, 1.0), 0.0)
    return Fit(beta, np.linalg.inv(hessian), baseline, [], loglik, iterations)


def weighted(cells: Cells) -> tuple[Array, Array]:
    """Weighted deaths and person-years, rescaled so the weights sum to the number of persons."""
    scale = cells.persons[:, 0].sum() / cells.w_persons[:, 0].sum()
    return cells.w_deaths * scale, cells.w_person_years * scale


MODELS: dict[str, tuple[tuple[str, ...], bool]] = {
    "crude": ((), False),
    "age_sex": (("age_band", "sex"), False),
    "adjusted": (CONFOUNDERS, False),
    "adjusted_with_prior_disease": ((*CONFOUNDERS, "prior_disease"), False),
    "adjusted_by_period": (CONFOUNDERS, True),
}


def fit_model(cells: Cells, name: str, start: Array | None = None, use_weights: bool = True) -> Fit:
    covariates, by_period = MODELS[name]
    x, names = design(cells.keys, covariates, by_period)
    if use_weights:
        deaths, person_years = weighted(cells)
    else:
        deaths, person_years = cells.deaths, cells.person_years
    fit = fit_grouped(x, deaths, person_years, start)
    fit.names = names
    return fit


def hazard_ratios(fit: Fit) -> dict[str, dict[str, float]]:
    out = {}
    for i, name in enumerate(fit.names):
        if name.startswith("smoking="):
            se = float(np.sqrt(fit.covariance[i, i]))
            out[name] = {
                "hazard_ratio": float(np.exp(fit.coefficients[i])),
                "model_low": float(np.exp(fit.coefficients[i] - 1.96 * se)),
                "model_high": float(np.exp(fit.coefficients[i] + 1.96 * se)),
            }
    return out


def fit_subset(cells: Cells, keep: Sequence[bool], name: str) -> Fit:
    mask = np.asarray(keep)
    subset = Cells(
        keys=[key for key, k in zip(cells.keys, mask, strict=True) if k],
        **{
            field: getattr(cells, field)[mask]
            for field in Cells.__dataclass_fields__
            if field != "keys"
        },
    )
    return fit_model(subset, name)


# Standardisation (parametric g-formula) ------------------------------------------------------


def confounder_cells(cells: Cells) -> tuple[list[dict[str, str]], Array, IntArray]:
    """Distinct confounder combinations, their weighted population shares, each cell's index."""
    index: dict[tuple[str, ...], int] = {}
    keys: list[dict[str, str]] = []
    member = np.zeros(len(cells.keys), dtype=np.int64)
    for c, key in enumerate(cells.keys):
        combo = tuple(key[name] for name in CONFOUNDERS)
        if combo not in index:
            index[combo] = len(keys)
            keys.append(dict(zip(CONFOUNDERS, combo, strict=True)))
        member[c] = index[combo]
    share = np.zeros(len(keys))
    np.add.at(share, member, cells.w_persons[:, 0])
    return keys, share / share.sum(), member


@dataclass
class Curves:
    survival: dict[str, Array]  # years 0..YEARS, marginal
    rmst: dict[str, float]
    by_cell: dict[str, Array]  # confounder cells x years+1
    hazards: dict[str, Array]  # confounder cells x years


def standardised(cells: Cells, fit: Fit) -> Curves:
    keys, share, _ = confounder_cells(cells)
    fixed, fixed_names = dummies(keys, CONFOUNDERS)
    n_terms = len(fit.names) - len(fixed_names)
    gamma = fit.coefficients[:n_terms]
    beta = fit.coefficients[n_terms:]
    base_lp = fixed @ beta
    survival: dict[str, Array] = {}
    rmst: dict[str, float] = {}
    by_cell: dict[str, Array] = {}
    hazards: dict[str, Array] = {}
    for level in SMOKING:
        probe = [{**key, "smoking": level} for key in keys]
        terms, _ = smoking_terms(probe, by_period=n_terms > 2)
        lp = base_lp[None, :] + terms @ gamma  # years x cells
        h = fit.baseline[:, None] * np.exp(lp)  # per person-year
        s = np.ones((len(keys), YEARS + 1))
        s[:, 1:] = np.exp(-np.cumsum(h.T, axis=1))
        by_cell[level] = s
        hazards[level] = h.T
        survival[level] = share @ s
        within = np.where(h.T > 0, (1 - np.exp(-h.T)) / np.where(h.T > 0, h.T, 1.0), 1.0)
        rmst[level] = float(share @ np.sum(s[:, :HORIZON] * within[:, :HORIZON], axis=1))
    return Curves(survival, rmst, by_cell, hazards)


def survivor_mix(cells: Cells, curves: Curves, years: Sequence[int]) -> dict[str, Any]:
    keys, share, _ = confounder_cells(cells)
    age = np.array([AGE_MIDPOINTS[key["age_band"]] for key in keys])
    older = np.array([1.0 if AGE_MIDPOINTS[key["age_band"]] >= 62 else 0.0 for key in keys])
    female = np.array([1.0 if key["sex"] == "female" else 0.0 for key in keys])
    low_education = np.array(
        [1.0 if key["education"] == "less-than-high-school" else 0.0 for key in keys]
    )
    poor = np.array([1.0 if key["income_poverty"] == "below-1.3" else 0.0 for key in keys])
    out: dict[str, Any] = {}
    for level in SMOKING:
        rows = {}
        for t in years:
            mix = share * curves.by_cell[level][:, t]
            mix = mix / mix.sum()
            rows[str(t)] = {
                "mean_age_at_interview": float(mix @ age),
                "share_aged_60_plus": float(mix @ older),
                "share_female": float(mix @ female),
                "share_less_than_high_school": float(mix @ low_education),
                "share_income_below_1_3": float(mix @ poor),
            }
        out[level] = rows
    return out


# Inverse probability weighting -------------------------------------------------------------


def fit_propensity(cells: Cells) -> tuple[Array, list[dict[str, str]], IntArray, Array]:
    """Multinomial logistic model of smoking status on the confounders (weighted).

    Returns P(status | confounder cell) for each confounder cell (cells x 3), the
    confounder cells, each baseline cell's confounder index, and the marginal shares.
    """
    keys, _, member = confounder_cells(cells)
    counts = np.zeros((len(keys), len(SMOKING)))
    scale = cells.persons[:, 0].sum() / cells.w_persons[:, 0].sum()
    for c, key in enumerate(cells.keys):
        counts[member[c], SMOKING.index(key["smoking"])] += cells.w_persons[c, 0] * scale
    fixed, _ = dummies(keys, CONFOUNDERS)
    x = np.column_stack([np.ones(len(keys)), fixed])
    n = counts.sum(axis=1)
    p_dim = x.shape[1]
    theta = np.zeros((len(SMOKING) - 1, p_dim))

    def probabilities(t: Array) -> Array:
        eta = np.column_stack([np.zeros(len(keys)), x @ t.T])
        eta -= eta.max(axis=1, keepdims=True)
        e = np.exp(eta)
        return e / e.sum(axis=1, keepdims=True)

    for _ in range(100):
        prob = probabilities(theta)
        gradient = ((counts[:, 1:] - n[:, None] * prob[:, 1:]).T @ x).ravel()
        blocks = []
        for a in range(1, len(SMOKING)):
            row = []
            for b in range(1, len(SMOKING)):
                factor = n * prob[:, a] * ((1.0 if a == b else 0.0) - prob[:, b])
                row.append((x * factor[:, None]).T @ x)
            blocks.append(row)
        hessian = np.block(blocks)
        step = np.linalg.solve(hessian, gradient).reshape(theta.shape)
        theta = theta + step
        if np.max(np.abs(step)) < 1e-10:
            break
    marginal = counts.sum(axis=0) / counts.sum()
    return probabilities(theta), keys, member, marginal


@dataclass
class Weighting:
    stabilised: Array  # per baseline cell
    survival: dict[str, Array]
    rmst: dict[str, float]
    diagnostics: dict[str, Any]
    msm: Fit
    msm_by_period: Fit


def life_table(deaths: Array, person_years: Array) -> tuple[Array, float]:
    """Survival at the start of each year (0..YEARS) and the restricted mean to HORIZON."""
    d = deaths.sum(axis=0)
    t = person_years.sum(axis=0)
    h = np.where(t > 0, d / np.where(t > 0, t, 1.0), 0.0)
    s = np.ones(YEARS + 1)
    s[1:] = np.exp(-np.cumsum(h))
    within = np.where(h > 0, (1 - np.exp(-h)) / np.where(h > 0, h, 1.0), 1.0)
    return s, float(np.sum(s[:HORIZON] * within[:HORIZON]))


def inverse_probability(cells: Cells) -> Weighting:
    prob, _, member, marginal = fit_propensity(cells)
    status = np.array([SMOKING.index(level) for level in cells.smoking])
    sw = marginal[status] / prob[member, status]
    deaths, person_years = weighted(cells)
    survival = {}
    rmst = {}
    for a, level in enumerate(SMOKING):
        mask = status == a
        s, r = life_table(deaths[mask] * sw[mask, None], person_years[mask] * sw[mask, None])
        survival[level] = s
        rmst[level] = r
    persons = cells.w_persons[:, 0] / cells.w_persons[:, 0].sum()
    order = np.argsort(sw)
    cumulative = np.cumsum(persons[order])
    diagnostics = {
        "marginal_shares": {level: float(marginal[a]) for a, level in enumerate(SMOKING)},
        "mean_weight": {
            level: float(
                np.sum(persons[status == a] * sw[status == a]) / np.sum(persons[status == a])
            )
            for a, level in enumerate(SMOKING)
        },
        "weight_percentiles": {
            q: float(sw[order][np.searchsorted(cumulative, float(q) / 100)])
            for q in ("1", "50", "99")
        },
        "max_weight": float(sw.max()),
        "share_weight_above_5": float(persons[sw > 5].sum()),
    }
    keys = cells.keys
    x_msm, names = design(keys, (), by_period=False)
    msm = fit_grouped(x_msm, deaths * sw[:, None], person_years * sw[:, None])
    msm.names = names
    x_period, period_names = design(keys, (), by_period=True)
    msm_by_period = fit_grouped(x_period, deaths * sw[:, None], person_years * sw[:, None])
    msm_by_period.names = period_names
    return Weighting(sw, survival, rmst, diagnostics, msm, msm_by_period)


# Summaries ---------------------------------------------------------------------------------


def contrasts(survival: Mapping[str, Array], rmst: Mapping[str, float]) -> dict[str, float]:
    out: dict[str, float] = {}
    for level in SMOKING:
        for t in (5, 10, HORIZON):
            out[f"risk_{t}_{level}"] = float(1 - survival[level][t])
        out[f"rmst_{HORIZON}_{level}"] = float(rmst[level])
    for level in SMOKING[1:]:
        for t in (5, 10, HORIZON):
            out[f"risk_difference_{t}_{level}"] = out[f"risk_{t}_{level}"] - out[f"risk_{t}_never"]
            out[f"risk_ratio_{t}_{level}"] = out[f"risk_{t}_{level}"] / out[f"risk_{t}_never"]
        out[f"rmst_difference_{HORIZON}_{level}"] = (
            out[f"rmst_{HORIZON}_{level}"] - out[f"rmst_{HORIZON}_never"]
        )
    return out


def marginal_hazard_ratios(survival: Mapping[str, Array]) -> dict[str, Any]:
    """Ratios of the marginal (population-averaged) hazards, by year and by period."""
    out: dict[str, Any] = {}
    cum = {level: -np.log(survival[level]) for level in SMOKING}
    for level in SMOKING[1:]:
        yearly = (cum[level][1:] - cum[level][:-1]) / (cum["never"][1:] - cum["never"][:-1])
        periods = {}
        for (low, high), label in zip(PERIODS, PERIOD_LABELS, strict=True):
            top = min(high, HORIZON)
            periods[label] = float(
                (cum[level][top] - cum[level][low]) / (cum["never"][top] - cum["never"][low])
            )
        out[level] = {
            "by_year": [float(v) for v in yearly[:HORIZON]],
            "by_period_to_horizon": periods,
            f"cumulative_{HORIZON}": float(cum[level][HORIZON] / cum["never"][HORIZON]),
        }
    return out


def key_quantities(
    cells: Cells, starts: Mapping[str, Array] | None = None
) -> tuple[dict[str, float], dict[str, Any]]:
    """The quantities reported with bootstrap intervals, and the fitted objects."""
    fits = {
        name: fit_model(cells, name, None if starts is None else starts[name]) for name in MODELS
    }
    q: dict[str, float] = {}
    for name, fit in fits.items():
        for term, value in hazard_ratios(fit).items():
            q[f"hr[{name}][{term}]"] = value["hazard_ratio"]
    curves = standardised(cells, fits["adjusted_by_period"])
    for key, value in contrasts(curves.survival, curves.rmst).items():
        q[f"gformula[{key}]"] = value
    marginal = marginal_hazard_ratios(curves.survival)
    for level in SMOKING[1:]:
        for label, value in marginal[level]["by_period_to_horizon"].items():
            q[f"gformula_marginal_hr[{level}][years {label}]"] = value
        q[f"gformula_marginal_hr[{level}][cumulative {HORIZON}]"] = marginal[level][
            f"cumulative_{HORIZON}"
        ]
    weighting = inverse_probability(cells)
    for key, value in contrasts(weighting.survival, weighting.rmst).items():
        q[f"ipw[{key}]"] = value
    for term, value in hazard_ratios(weighting.msm).items():
        q[f"msm_hr[{term}]"] = value["hazard_ratio"]
    for term, value in hazard_ratios(weighting.msm_by_period).items():
        q[f"msm_hr[{term}]"] = value["hazard_ratio"]
    return q, {"fits": fits, "curves": curves, "weighting": weighting}


def descriptive(cells: Cells) -> dict[str, Any]:
    status = np.array(cells.smoking)
    out: dict[str, Any] = {}
    total_w = cells.w_persons[:, 0].sum()
    for level in SMOKING:
        m = status == level
        s, r = life_table(cells.w_deaths[m], cells.w_person_years[m])
        keys = [key for key, keep in zip(cells.keys, m, strict=True) if keep]
        w0 = cells.w_persons[m, 0]
        age = np.array([AGE_MIDPOINTS[key["age_band"]] for key in keys])
        prior = np.array([1.0 if key["prior_disease"] == "yes" else 0.0 for key in keys])
        out[level] = {
            "persons": int(cells.persons[m, 0].sum()),
            "deaths": int(cells.deaths[m].sum()),
            "deaths_heart": int(cells.deaths_heart[m].sum()),
            "deaths_cancer": int(cells.deaths_cancer[m].sum()),
            "deaths_respiratory": int(cells.deaths_respiratory[m].sum()),
            "person_years": float(cells.person_years[m].sum()),
            "weighted_share": float(w0.sum() / total_w),
            "weighted_death_rate_per_1000": float(
                1000 * cells.w_deaths[m].sum() / cells.w_person_years[m].sum()
            ),
            "weighted_mean_age_at_interview": float(w0 @ age / w0.sum()),
            "weighted_share_prior_disease": float(w0 @ prior / w0.sum()),
            "crude_survival": [float(v) for v in s[: HORIZON + 1]],
            f"crude_rmst_{HORIZON}": r,
        }
    out["persons_followed_by_year"] = [int(v) for v in cells.persons.sum(axis=0)]
    out["deaths_by_year"] = [int(v) for v in cells.deaths.sum(axis=0)]
    return out


def positivity(cells: Cells) -> dict[str, Any]:
    keys, share, member = confounder_cells(cells)
    present = np.zeros((len(keys), len(SMOKING)), dtype=bool)
    for c, key in enumerate(cells.keys):
        present[member[c], SMOKING.index(key["smoking"])] = True
    missing_any = ~present.all(axis=1)
    return {
        "confounder_cells": len(keys),
        "cells_without_all_three_statuses": int(missing_any.sum()),
        "weighted_share_in_those_cells": float(share[missing_any].sum()),
    }


def interval(values: Sequence[float]) -> dict[str, float]:
    a = np.asarray(values)
    return {"low": float(np.percentile(a, 2.5)), "high": float(np.percentile(a, 97.5))}


def analyse(cells: Cells, bootstrap: int = BOOTSTRAP) -> dict[str, Any]:
    point, objects = key_quantities(cells)
    fits = objects["fits"]
    curves: Curves = objects["curves"]
    weighting: Weighting = objects["weighting"]
    starts = {name: fit.coefficients for name, fit in fits.items()}
    unweighted = fit_model(cells, "adjusted", use_weights=False)
    prior = np.array([key["prior_disease"] for key in cells.keys])
    within = {
        level: hazard_ratios(fit_subset(cells, prior == level, "adjusted"))
        for level in ("no", "yes")
    }
    types = person_types(cells)
    rng = np.random.default_rng(SEED)
    total = int(types.counts.sum())
    draws: dict[str, list[float]] = {key: [] for key in point}
    for _ in range(bootstrap):
        sample = rng.multinomial(total, types.counts / types.counts.sum()).astype(float)
        q, _ = key_quantities(resampled(cells, types, sample), starts)
        for key, value in q.items():
            draws[key].append(value)
    return {
        "horizon_years": HORIZON,
        "periods": list(PERIOD_LABELS),
        "bootstrap_samples": bootstrap,
        "descriptive": descriptive(cells),
        "positivity": positivity(cells),
        "models": {
            name: {
                "hazard_ratios": hazard_ratios(fit),
                "loglik": fit.loglik,
                "parameters": len(fit.names),
                "iterations": fit.iterations,
            }
            for name, fit in fits.items()
        },
        "adjusted_unweighted": hazard_ratios(unweighted),
        "adjusted_within_prior_disease": within,
        "gformula": {
            "survival": {
                level: [float(v) for v in curves.survival[level][: HORIZON + 1]]
                for level in SMOKING
            },
            "contrasts": contrasts(curves.survival, curves.rmst),
            "marginal_hazard_ratios": marginal_hazard_ratios(curves.survival),
            "survivor_mix": survivor_mix(cells, curves, (0, 5, 10, HORIZON)),
        },
        "ipw": {
            "survival": {
                level: [float(v) for v in weighting.survival[level][: HORIZON + 1]]
                for level in SMOKING
            },
            "contrasts": contrasts(weighting.survival, weighting.rmst),
            "diagnostics": weighting.diagnostics,
            "msm": hazard_ratios(weighting.msm),
            "msm_by_period": hazard_ratios(weighting.msm_by_period),
        },
        "point": point,
        "bootstrap": {key: interval(values) for key, values in draws.items()},
        "person_types": {"groups": len(types.counts), "persons": total},
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bootstrap", type=int, default=BOOTSTRAP)
    args = parser.parse_args(argv)
    inputs = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
    cells = read_cells(verified(args.registry, inputs["files"]["person_years"]))
    verified(args.registry, inputs["files"]["profile"])
    results = analyse(cells, args.bootstrap)
    results["inputs"] = {
        "registry_commit": inputs["registry_commit"],
        "files": {name: entry["sha256"] for name, entry in inputs["files"].items()},
    }
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "results.json").write_text(
        json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
