"""Part 8: frailty models, on the survival of young enterprises in the EU and the US.

python analysis.py --registry /path/to/data --output /path/to/new-dir

Reads four registry datasets pinned in inputs.json:

- eurostat-bd-9bd-sz-cl-r2-2026-12-17 and eurostat-bd-9fh-sz-cl-r2-2026-12-17:
  Eurostat business demography (all enterprises and employer enterprises),
  births by country, NACE section and year, and how many of each birth cohort
  are still active one to five years later, 2004 to 2020.
- census-bds-2023-firm-age-2026-12-17: the Census Bureau's Business Dynamics
  Statistics, firms and firm deaths by firm age, nationally, by sector and by
  state, 1978 to 2023.

The analysis estimates exit hazards by age, shows that one survival curve is
reproduced exactly by many pairs of individual hazard and gamma frailty
variance, fits frailty and mixture models to the US hazards up to age 25 and
checks them on firms aged 26 and over, fits shared gamma frailty models to
clusters of enterprises (country and section in the EU, state and sector in
the US) by the EM algorithm, and checks whether cluster frailty acts on all
ages in the same proportion. Standard library only. Every number goes to
results.json.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, NamedTuple

HERE = Path(__file__).resolve().parent
EU_AGGREGATES = ("EU_V", "EU27_2020", "EU28", "EU27_2007", "EA19")
EU_SECTIONS = ("B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M", "N")
EU_INTERVALS = (0.5, 1.0, 1.0, 1.0, 1.0)
US_YEARS = (2004, 2023)
US_CLASSES = (
    ("b) 1", 1, 1),
    ("c) 2", 2, 2),
    ("d) 3", 3, 3),
    ("e) 4", 4, 4),
    ("f) 5", 5, 5),
    ("g) 6 to 10", 6, 10),
    ("h) 11 to 15", 11, 15),
    ("i) 16 to 20", 16, 20),
    ("j) 21 to 25", 21, 25),
    ("k) 26+", 26, None),
)
FIRST_BIRTH_YEAR = 1977
FRAILTY_VARIANCES = (0.0, 0.25, 0.5, 1.0, 2.0)
EM_TOLERANCE = 1e-7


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


# ---------------------------------------------------------------- reading


class Cohort(NamedTuple):
    geo: str
    section: str
    year: int
    counts: tuple[float, ...]  # births, then survivors after 1 to 5 years


def read_eurostat(path: Path) -> tuple[list[Cohort], dict[str, int]]:
    """Complete five-year cohorts by country and section from a bd_9*_sz_cl_r2 JSON-stat "
    "response."""
    document = json.loads(path.read_text(encoding="utf-8"))
    ids, size = document["id"], document["size"]
    labels = {k: list(document["dimension"][k]["category"]["index"]) for k in ids}
    values: dict[tuple[str, str, str, int], float] = {}
    for position, value in document["value"].items():
        p = int(position)
        key: dict[str, str] = {}
        for name, extent in reversed(list(zip(ids, size, strict=True))):
            key[name] = labels[name][p % extent]
            p //= extent
        values[(key["geo"], key["nace_r2"], key["indic_sb"], int(key["time"]))] = float(value)
    complete: list[Cohort] = []
    counts = {"incomplete": 0, "not_monotone": 0}
    for (geo, section, indicator, year), births in values.items():
        if indicator != "V11920" or geo in EU_AGGREGATES or section not in EU_SECTIONS:
            continue
        survivors = [values.get((geo, section, f"V1194{k}", year + k)) for k in range(1, 6)]
        if any(s is None for s in survivors) or births <= 0:
            counts["incomplete"] += 1
            continue
        series = (births, *(float(s) for s in survivors if s is not None))
        if any(series[k + 1] > series[k] for k in range(5)):
            counts["not_monotone"] += 1
            continue
        complete.append(Cohort(geo, section, year, series))
    complete.sort()
    counts["complete"] = len(complete)
    return complete, counts


def number(text: str) -> int | None:
    text = text.strip()
    return int(text) if text.lstrip("-").isdigit() else None


def read_bds(path: Path, key: str | None) -> list[dict[str, Any]]:
    """Firm counts and deaths by firm age class, years US_YEARS, with the cluster column `key`."""
    out = []
    labels = {label: i for i, (label, _, _) in enumerate(US_CLASSES)}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            year = int(row["year"])
            if not US_YEARS[0] <= year <= US_YEARS[1] or row["fage"] not in labels:
                continue
            firms, deaths = number(row["firms"]), number(row["firmdeath_firms"])
            if firms is None or deaths is None:
                continue
            out.append(
                {
                    "cluster": row[key] if key else "US",
                    "year": year,
                    "age": labels[row["fage"]],
                    "deaths": deaths,
                    "at_risk": firms + deaths,
                }
            )
    return out


# ---------------------------------------------------------------- hazards


def eu_hazards(cohorts: Sequence[Cohort]) -> dict[str, Any]:
    deaths = [0.0] * 5
    risk = [0.0] * 5
    for cohort in cohorts:
        for k in range(5):
            deaths[k] += cohort.counts[k] - cohort.counts[k + 1]
            risk[k] += cohort.counts[k]
    hazard = [d / r for d, r in zip(deaths, risk, strict=True)]
    survival = [1.0]
    for h in hazard:
        survival.append(survival[-1] * (1 - h))
    rates = [-math.log(1 - h) / length for h, length in zip(hazard, EU_INTERVALS, strict=True)]
    return {
        "cohorts": len(cohorts),
        "clusters": len({(c.geo, c.section) for c in cohorts}),
        "countries": sorted({c.geo for c in cohorts}),
        "first_cohort": min(c.year for c in cohorts),
        "last_cohort": max(c.year for c in cohorts),
        "births": risk[0],
        "hazard": hazard,
        "annual_rate": rates,
        "survival": survival[1:],
    }


def eu_country_survival(cohorts: Sequence[Cohort]) -> dict[str, float]:
    births: dict[str, float] = defaultdict(float)
    alive: dict[str, float] = defaultdict(float)
    for cohort in cohorts:
        births[cohort.geo] += cohort.counts[0]
        alive[cohort.geo] += cohort.counts[5]
    return {geo: alive[geo] / births[geo] for geo in sorted(births)}


def us_hazards(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    deaths = [0] * len(US_CLASSES)
    risk = [0] * len(US_CLASSES)
    for row in rows:
        deaths[row["age"]] += row["deaths"]
        risk[row["age"]] += row["at_risk"]
    return {
        "classes": [label for label, _, _ in US_CLASSES],
        "deaths": deaths,
        "at_risk": risk,
        "hazard": [d / r for d, r in zip(deaths, risk, strict=True)],
        "survival_5": math.prod(1 - d / r for d, r in zip(deaths[:5], risk[:5], strict=True)),
    }


# ---------------------------------------------------------------- identification


def implied_individual_rates(survival: Sequence[float], variance: float) -> list[float]:
    """Constant-within-interval individual hazards that reproduce `survival` under gamma frailty.

    With gamma frailty of mean 1 and variance s2, the population cumulative hazard is
    log(1 + s2 H0) / s2, so H0 = (exp(s2 H) - 1) / s2 with H = -log S.
    """
    previous = 0.0
    rates = []
    for s, length in zip(survival, EU_INTERVALS, strict=True):
        population = -math.log(s)
        baseline = population if variance == 0 else math.expm1(variance * population) / variance
        rates.append((baseline - previous) / length)
        previous = baseline
    return rates


# ---------------------------------------------------------------- frailty and mixture models

Survival = Callable[[float], float]


def weibull(params: Sequence[float]) -> Survival:
    rate, shape = math.exp(params[0]), math.exp(params[1])
    return lambda t: math.exp(-((rate * t) ** shape))


def gamma_constant(params: Sequence[float]) -> Survival:
    rate, variance = math.exp(params[0]), math.exp(params[1])
    return lambda t: (1 + variance * rate * t) ** (-1 / variance)


def gamma_weibull(params: Sequence[float]) -> Survival:
    rate, shape, variance = (math.exp(p) for p in params)
    return lambda t: (1 + variance * (rate * t) ** shape) ** (-1 / variance)


def two_point(params: Sequence[float]) -> Survival:
    share = 1 / (1 + math.exp(-params[0]))
    fast, slow = math.exp(params[1]), math.exp(params[2])
    return lambda t: share * math.exp(-fast * t) + (1 - share) * math.exp(-slow * t)


MODELS: dict[str, tuple[Callable[[Sequence[float]], Survival], tuple[float, ...]]] = {
    "Weibull, no frailty": (weibull, (math.log(0.08), math.log(0.7))),
    "Gamma frailty, constant hazard": (gamma_constant, (math.log(0.2), math.log(1.0))),
    "Gamma frailty, Weibull hazard": (
        gamma_weibull,
        (math.log(0.15), math.log(1.0), math.log(1.0)),
    ),
    "Two types, constant hazards": (two_point, (0.0, math.log(0.3), math.log(0.05))),
}


def class_hazard(survival: Survival, first: int, last: int) -> float:
    """Hazard of a band of ages under a constant flow of births: deaths over firms at risk."""
    at_risk = sum(survival(a - 1) for a in range(first, last + 1))
    return (survival(first - 1) - survival(last)) / at_risk


def open_class_hazard(survival: Survival, rows: Sequence[dict[str, Any]]) -> float:
    """Model hazard of the 26+ class, year by year with the ages present in that year, weighted "
    "by firms at risk."""
    total = weighted = 0.0
    for row in rows:
        oldest = row["year"] - FIRST_BIRTH_YEAR
        weighted += row["at_risk"] * class_hazard(survival, 26, oldest)
        total += row["at_risk"]
    return weighted / total


def binomial_loglik(
    deaths: Sequence[float], risk: Sequence[float], hazards: Sequence[float]
) -> float:
    total = 0.0
    for d, r, h in zip(deaths, risk, hazards, strict=True):
        if not 0 < h < 1:
            return -math.inf
        total += d * math.log(h) + (r - d) * math.log(1 - h)
    return total


def nelder_mead(
    f: Callable[[Sequence[float]], float], start: Sequence[float], iterations: int = 20_000
) -> list[float]:
    """Minimise f by the Nelder-Mead simplex method."""
    n = len(start)
    simplex = [list(start)]
    for i in range(n):
        point = list(start)
        point[i] += 0.5
        simplex.append(point)
    values = [f(p) for p in simplex]
    for _ in range(iterations):
        order = sorted(range(n + 1), key=lambda i: values[i])
        simplex = [simplex[i] for i in order]
        values = [values[i] for i in order]
        if abs(values[-1] - values[0]) < 1e-12 * (1 + abs(values[0])):
            break
        centroid = [sum(p[j] for p in simplex[:-1]) / n for j in range(n)]
        worst = simplex[-1]
        reflected = [centroid[j] + (centroid[j] - worst[j]) for j in range(n)]
        fr = f(reflected)
        if values[0] <= fr < values[-2]:
            simplex[-1], values[-1] = reflected, fr
            continue
        if fr < values[0]:
            expanded = [centroid[j] + 2 * (centroid[j] - worst[j]) for j in range(n)]
            fe = f(expanded)
            simplex[-1], values[-1] = (expanded, fe) if fe < fr else (reflected, fr)
            continue
        contracted = [centroid[j] + 0.5 * (worst[j] - centroid[j]) for j in range(n)]
        fc = f(contracted)
        if fc < values[-1]:
            simplex[-1], values[-1] = contracted, fc
            continue
        best = simplex[0]
        simplex = [best] + [
            [best[j] + 0.5 * (p[j] - best[j]) for j in range(n)] for p in simplex[1:]
        ]
        values = [values[0]] + [f(p) for p in simplex[1:]]
    return simplex[min(range(n + 1), key=lambda i: values[i])]


def describe(name: str, params: Sequence[float]) -> dict[str, float]:
    if name == "Weibull, no frailty":
        return {"rate": math.exp(params[0]), "shape": math.exp(params[1])}
    if name == "Gamma frailty, constant hazard":
        return {"rate": math.exp(params[0]), "frailty_variance": math.exp(params[1])}
    if name == "Gamma frailty, Weibull hazard":
        return {
            "rate": math.exp(params[0]),
            "shape": math.exp(params[1]),
            "frailty_variance": math.exp(params[2]),
        }
    return {
        "fast_share": 1 / (1 + math.exp(-params[0])),
        "fast_rate": math.exp(params[1]),
        "slow_rate": math.exp(params[2]),
    }


def fit_us_models(national: dict[str, Any], rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    deaths, risk = national["deaths"], national["at_risk"]
    fit_classes = range(len(US_CLASSES) - 1)
    open_rows = [r for r in rows if r["age"] == len(US_CLASSES) - 1]
    out = {}
    for name, (family, start) in MODELS.items():

        def predicted(
            params: Sequence[float], family: Callable[[Sequence[float]], Survival] = family
        ) -> list[float]:
            survival = family(params)
            return [
                class_hazard(survival, US_CLASSES[i][1], US_CLASSES[i][2] or 0) for i in fit_classes
            ]

        def loss(
            params: Sequence[float], predicted: Callable[[Sequence[float]], list[float]] = predicted
        ) -> float:
            try:
                value = binomial_loglik(
                    [deaths[i] for i in fit_classes],
                    [risk[i] for i in fit_classes],
                    predicted(params),
                )
            except (OverflowError, ValueError, ZeroDivisionError):
                return math.inf
            return -value if math.isfinite(value) else math.inf

        best = nelder_mead(loss, start)
        best = nelder_mead(loss, best)
        survival = family(best)
        hazards = predicted(best)
        loglik = -loss(best)
        out[name] = {
            "parameters": describe(name, best),
            "n_parameters": len(best),
            "loglik": loglik,
            "aic": -2 * loglik + 2 * len(best),
            "fitted": hazards,
            "open_class_predicted": open_class_hazard(survival, open_rows),
            "curve": [1 - survival(a) / survival(a - 1) for a in range(1, 47)],
            "survival_10": survival(10),
            "survival_25": survival(25),
        }
    return out


def fit_eu_models(hazard: Sequence[float], cohorts: Sequence[Cohort]) -> dict[str, Any]:
    deaths = [0.0] * 5
    risk = [0.0] * 5
    for cohort in cohorts:
        for k in range(5):
            deaths[k] += cohort.counts[k] - cohort.counts[k + 1]
            risk[k] += cohort.counts[k]
    ends = [0.5, 1.5, 2.5, 3.5, 4.5]
    out = {}
    for name in ("Weibull, no frailty", "Gamma frailty, constant hazard"):
        family, start = MODELS[name]

        def predicted(
            params: Sequence[float], family: Callable[[Sequence[float]], Survival] = family
        ) -> list[float]:
            s = family(params)
            values = [s(t) for t in ends]
            previous = [1.0, *values[:-1]]
            return [1 - v / p for v, p in zip(values, previous, strict=True)]

        def loss(
            params: Sequence[float], predicted: Callable[[Sequence[float]], list[float]] = predicted
        ) -> float:
            try:
                value = binomial_loglik(deaths, risk, predicted(params))
            except (OverflowError, ValueError, ZeroDivisionError):
                return math.inf
            return -value if math.isfinite(value) else math.inf

        best = nelder_mead(loss, nelder_mead(loss, start))
        out[name] = {
            "parameters": describe(name, best),
            "loglik": -loss(best),
            "fitted": predicted(best),
            "observed": list(hazard),
        }
    return out


# ---------------------------------------------------------------- shared gamma frailty by EM


class Cell(NamedTuple):
    cluster: str
    levels: tuple[int, ...]
    deaths: float
    exposure: float


def marginal_loglik(theta: float, totals: Mapping[str, tuple[float, float]]) -> float:
    a = 1 / theta
    return sum(
        math.lgamma(a + d) - math.lgamma(a) + a * math.log(a) - (a + d) * math.log(a + m)
        for d, m in totals.values()
    )


def golden(f: Callable[[float], float], low: float, high: float, steps: int = 200) -> float:
    ratio = (math.sqrt(5) - 1) / 2
    a, b = low, high
    c, d = b - ratio * (b - a), a + ratio * (b - a)
    fc, fd = f(c), f(d)
    for _ in range(steps):
        if fc > fd:
            b, d, fd = d, c, fc
            c = b - ratio * (b - a)
            fc = f(c)
        else:
            a, c, fc = c, d, fd
            d = a + ratio * (b - a)
            fd = f(d)
    return (a + b) / 2


def solve(matrix: list[list[float]], vector: list[float]) -> list[float]:
    """Solve a small dense linear system by Gaussian elimination with partial pivoting."""
    n = len(vector)
    a = [[*row, vector[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        a[col], a[pivot] = a[pivot], a[col]
        for r in range(col + 1, n):
            factor = a[r][col] / a[col][col]
            if factor:
                for c in range(col, n + 1):
                    a[r][c] -= factor * a[col][c]
    out = [0.0] * n
    for r in range(n - 1, -1, -1):
        out[r] = (a[r][n] - sum(a[r][c] * out[c] for c in range(r + 1, n))) / a[r][r]
    return out


def fit_shared_frailty(
    cells: Sequence[Cell], n_levels: Sequence[int], theta_fixed: float | None = None
) -> dict[str, Any]:
    """Poisson model with multiplicative factor effects and a gamma frailty shared by each cluster.

    The cluster frailties are integrated out, which gives a negative binomial likelihood per
    cluster. The log effects are fitted by Newton-Raphson for a given frailty variance, and the
    variance by maximising the same likelihood over it, alternately until the likelihood stops
    changing. The first factor carries the scale; the first level of every other factor is 1.
    `theta_fixed` = 0 fits the model without frailty.
    """
    offsets = [0]
    for j, n in enumerate(n_levels):
        offsets.append(offsets[-1] + (n if j == 0 else n - 1))
    size = offsets[-1]

    def columns(levels: tuple[int, ...]) -> list[int]:
        cols = [levels[0]]
        for j in range(1, len(levels)):
            if levels[j] > 0:
                cols.append(offsets[j] + levels[j] - 1)
        return cols

    design = [columns(c.levels) for c in cells]
    log_exposure = [math.log(c.exposure) for c in cells]
    clusters = sorted({c.cluster for c in cells})
    index = {k: i for i, k in enumerate(clusters)}
    member = [index[c.cluster] for c in cells]
    deaths_by_cluster = [0.0] * len(clusters)
    for c, k in zip(cells, member, strict=True):
        deaths_by_cluster[k] += c.deaths
    total_deaths = sum(deaths_by_cluster)
    total_exposure = sum(c.exposure for c in cells)
    beta = [math.log(total_deaths / total_exposure)] * n_levels[0] + [0.0] * (size - n_levels[0])
    constant = sum(math.lgamma(c.deaths + 1) for c in cells)
    theta = 0.1 if theta_fixed is None else theta_fixed

    def means(b: Sequence[float]) -> list[float]:
        return [
            math.exp(le + sum(b[p] for p in cols))
            for le, cols in zip(log_exposure, design, strict=True)
        ]

    def cluster_means(mu: Sequence[float]) -> list[float]:
        m = [0.0] * len(clusters)
        for value, k in zip(mu, member, strict=True):
            m[k] += value
        return m

    def objective(b: Sequence[float], th: float) -> float:
        mu = means(b)
        cell_part = (
            sum(c.deaths * math.log(v) for c, v in zip(cells, mu, strict=True) if c.deaths > 0)
            - constant
        )
        m = cluster_means(mu)
        if th <= 0:
            return cell_part - sum(m)
        return cell_part + marginal_loglik(
            th, dict(zip(clusters, zip(deaths_by_cluster, m, strict=True), strict=True))
        )

    def newton(b: list[float], th: float) -> list[float]:
        a = math.inf if th <= 0 else 1 / th
        current = objective(b, th)
        for _ in range(100):
            mu = means(b)
            m = cluster_means(mu)
            w = [
                1.0 if th <= 0 else (a + d) / (a + mm)
                for d, mm in zip(deaths_by_cluster, m, strict=True)
            ]
            grad = [0.0] * size
            hess = [[0.0] * size for _ in range(size)]
            sums = [[0.0] * size for _ in clusters] if th > 0 else []
            for c, v, cols, k in zip(cells, mu, design, member, strict=True):
                for p in cols:
                    grad[p] += c.deaths - w[k] * v
                    for q in cols:
                        hess[p][q] -= w[k] * v
                    if th > 0:
                        sums[k][p] += v
            if th > 0:
                for k in range(len(clusters)):
                    scale = w[k] / (a + m[k])
                    row = sums[k]
                    nonzero = [p for p in range(size) if row[p]]
                    for p in nonzero:
                        for q in nonzero:
                            hess[p][q] += scale * row[p] * row[q]
            for p in range(size):
                if hess[p][p] == 0:  # a level with no cells: keep its effect fixed
                    hess[p][p] = -1.0
            step = solve([[-v for v in r] for r in hess], grad)
            length = 1.0
            while True:
                trial = [x + length * s for x, s in zip(b, step, strict=True)]
                value = objective(trial, th)
                if value >= current - 1e-9 or length < 1e-6:
                    break
                length /= 2
            b, gain, current = trial, value - current, value
            if abs(gain) < 1e-8:
                break
        return b

    previous = -math.inf
    iterations = 0
    while iterations < 200:
        iterations += 1
        beta = newton(beta, theta)
        if theta_fixed is None:
            m = cluster_means(means(beta))
            totals = dict(zip(clusters, zip(deaths_by_cluster, m, strict=True), strict=True))

            def profile(x: float, totals: Mapping[str, tuple[float, float]] = totals) -> float:
                return marginal_loglik(math.exp(x), totals)

            theta = math.exp(golden(profile, -14.0, 3.0))
        value = objective(beta, theta)
        if abs(value - previous) < EM_TOLERANCE:
            previous = value
            break
        previous = value
    effects = [[math.exp(beta[i]) for i in range(n_levels[0])]]
    for j in range(1, len(n_levels)):
        effects.append([1.0] + [math.exp(beta[offsets[j] + i]) for i in range(n_levels[j] - 1)])
    m = cluster_means(means(beta))
    if theta <= 0:
        frailty = dict.fromkeys(clusters, 1.0)
    else:
        frailty = {
            k: (1 / theta + deaths_by_cluster[i]) / (1 / theta + m[i])
            for i, k in enumerate(clusters)
        }
    ordered = sorted(frailty.values())

    def quantile(q: float) -> float:
        position = q * (len(ordered) - 1)
        low = math.floor(position)
        high = min(low + 1, len(ordered) - 1)
        return ordered[low] + (ordered[high] - ordered[low]) * (position - low)

    return {
        "clusters": len(clusters),
        "cells": len(cells),
        "deaths": total_deaths,
        "theta": theta,
        "frailty_sd": math.sqrt(theta),
        "loglik": previous,
        "iterations": iterations,
        "converged": iterations < 200,
        "effects": effects,
        "frailty": frailty,
        "frailty_p10": quantile(0.1),
        "frailty_p90": quantile(0.9),
    }


def proportionality(
    cells: Sequence[Cell], fit: Mapping[str, Any], early: set[int], late: set[int]
) -> dict[str, Any]:
    """Observed over expected deaths per cluster, early and late ages, under the fitted effects "
    "without frailty."""
    effects = fit["effects"]
    sums: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
    for cell in cells:
        expected = cell.exposure
        for factor, level in enumerate(cell.levels):
            expected *= effects[factor][level]
        age = cell.levels[0]
        if age in early:
            sums[cell.cluster][0] += cell.deaths
            sums[cell.cluster][1] += expected
        elif age in late:
            sums[cell.cluster][2] += cell.deaths
            sums[cell.cluster][3] += expected
    points: list[dict[str, Any]] = []
    early_logs: list[float] = []
    late_logs: list[float] = []
    noise = []
    for cluster, (oe, ee, ol, el) in sorted(sums.items()):
        if oe >= 50 and ol >= 50:
            early_logs.append(math.log(oe / ee))
            late_logs.append(math.log(ol / el))
            points.append({"cluster": cluster, "early": early_logs[-1], "late": late_logs[-1]})
            noise.append(1 / oe)
    n = len(points)
    mx = sum(early_logs) / n
    my = sum(late_logs) / n
    sxx = sum((x - mx) ** 2 for x in early_logs)
    syy = sum((y - my) ** 2 for y in late_logs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(early_logs, late_logs, strict=True))
    reliability = 1 - (sum(noise) / n) / (sxx / (n - 1))
    return {
        "clusters": n,
        "correlation": sxy / math.sqrt(sxx * syy),
        "slope_late_on_early": sxy / sxx,
        "reliability_early": reliability,
        "slope_corrected_for_noise": sxy / sxx / reliability,
        "sd_early": math.sqrt(sxx / (n - 1)),
        "sd_late": math.sqrt(syy / (n - 1)),
        "points": points,
    }


def eu_cells(
    cohorts: Sequence[Cohort], cluster: Callable[[Cohort], str], with_section: bool
) -> tuple[list[Cell], list[int]]:
    years = sorted({c.year for c in cohorts})
    year_index = {y: i for i, y in enumerate(years)}
    cells = []
    for cohort in cohorts:
        for k in range(5):
            deaths = cohort.counts[k] - cohort.counts[k + 1]
            exposure = EU_INTERVALS[k] * (cohort.counts[k] - deaths / 2)
            if exposure <= 0:
                continue
            levels: tuple[int, ...] = (k, year_index[cohort.year])
            if with_section:
                levels = (*levels, EU_SECTIONS.index(cohort.section))
            cells.append(Cell(cluster(cohort), levels, deaths, exposure))
    n_levels = [5, len(years)] + ([len(EU_SECTIONS)] if with_section else [])
    return cells, n_levels


def us_cells(rows: Sequence[dict[str, Any]]) -> tuple[list[Cell], list[int]]:
    cells = [
        Cell(
            r["cluster"],
            (r["age"], r["year"] - US_YEARS[0]),
            float(r["deaths"]),
            r["at_risk"] - r["deaths"] / 2,
        )
        for r in rows
        if r["at_risk"] > 0
    ]
    return cells, [len(US_CLASSES), US_YEARS[1] - US_YEARS[0] + 1]


def summarise_frailty(
    fit: Mapping[str, Any],
    without: Mapping[str, Any],
    crude: Sequence[float],
    labels: Sequence[str],
) -> dict[str, Any]:
    ages = fit["effects"][0]
    plain = without["effects"][0]
    return {
        key: fit[key]
        for key in (
            "clusters",
            "cells",
            "deaths",
            "theta",
            "frailty_sd",
            "loglik",
            "iterations",
            "converged",
            "frailty_p10",
            "frailty_p90",
        )
    } | {
        "age_effects": dict(zip(labels, ages, strict=True)),
        "age_ratio_last_to_first": ages[-1] / ages[0],
        "age_effects_without_frailty": dict(zip(labels, plain, strict=True)),
        "age_ratio_without_frailty": plain[-1] / plain[0],
        "loglik_without_frailty": without["loglik"],
        "crude_ratio_last_to_first": crude[-1] / crude[0],
        "frailty": {k: round(v, 6) for k, v in sorted(fit["frailty"].items())},
    }


def analyse(
    eu_all: Sequence[Cohort],
    eu_employer: Sequence[Cohort],
    eu_counts: Mapping[str, Any],
    national: Sequence[dict[str, Any]],
    sectors: Sequence[dict[str, Any]],
    states: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    eu = {"all": eu_hazards(eu_all), "employer": eu_hazards(eu_employer)}
    eu_labels = ["1", "2", "3", "4", "5"]
    identification = {}
    for name in ("all", "employer"):
        survival = eu[name]["survival"]
        identification[name] = {
            str(v): implied_individual_rates(survival, v) for v in FRAILTY_VARIANCES
        }
    us = us_hazards(national)
    us_models = fit_us_models(us, national)

    results: dict[str, Any] = {
        "eu": eu
        | {
            "filter": eu_counts,
            "country_survival_5y": {
                "all": eu_country_survival(eu_all),
                "employer": eu_country_survival(eu_employer),
            },
        },
        "identification": identification,
        "eu_models": {
            name: fit_eu_models(eu[name]["hazard"], cohorts)
            for name, cohorts in (("all", eu_all), ("employer", eu_employer))
        },
        "us": us,
        "us_models": us_models,
        "shared_frailty": {},
        "proportionality": {},
    }
    crude_eu = {name: eu[name]["annual_rate"] for name in eu}
    for name, cohorts in (("all", eu_all), ("employer", eu_employer)):
        cells, levels = eu_cells(cohorts, lambda c: f"{c.geo}:{c.section}", with_section=False)
        fit = fit_shared_frailty(cells, levels)
        without = fit_shared_frailty(cells, levels, theta_fixed=0.0)
        results["shared_frailty"][f"eu_{name}_country_section"] = summarise_frailty(
            fit, without, crude_eu[name], eu_labels
        )
        results["proportionality"][f"eu_{name}_country_section"] = proportionality(
            cells, fit, {0, 1}, {3, 4}
        )
        cells, levels = eu_cells(cohorts, lambda c: c.geo, with_section=True)
        fit = fit_shared_frailty(cells, levels)
        without = fit_shared_frailty(cells, levels, theta_fixed=0.0)
        summary = summarise_frailty(fit, without, crude_eu[name], eu_labels)
        summary["section_effects"] = dict(zip(EU_SECTIONS, fit["effects"][2], strict=True))
        results["shared_frailty"][f"eu_{name}_country_given_section"] = summary
    us_labels = [label for label, _, _ in US_CLASSES]
    crude_us = us["hazard"]
    for name, rows in (("us_states", states), ("us_sectors", sectors)):
        cells, levels = us_cells(rows)
        fit = fit_shared_frailty(cells, levels)
        without = fit_shared_frailty(cells, levels, theta_fixed=0.0)
        results["shared_frailty"][name] = summarise_frailty(fit, without, crude_us, us_labels)
        results["proportionality"][name] = proportionality(cells, fit, {0, 1}, {6, 7, 8, 9})
    return results


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    inputs = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
    files = inputs["files"]

    def path(name: str) -> Path:
        return verified(args.registry, files[name])

    eu_all, all_counts = read_eurostat(path("eurostat_all"))
    eu_employer, employer_counts = read_eurostat(path("eurostat_employer"))
    results = analyse(
        eu_all,
        eu_employer,
        {"all": all_counts, "employer": employer_counts},
        read_bds(path("bds_national"), None),
        read_bds(path("bds_sectors"), "sector"),
        read_bds(path("bds_states"), "st"),
    )
    results["inputs"] = {
        "registry_commit": inputs["registry_commit"],
        "datasets": inputs["datasets"],
        "files": [entry["path"] for entry in files.values()],
    }
    args.output.mkdir(parents=False, exist_ok=False)
    (args.output / "results.json").write_text(
        json.dumps(results, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
