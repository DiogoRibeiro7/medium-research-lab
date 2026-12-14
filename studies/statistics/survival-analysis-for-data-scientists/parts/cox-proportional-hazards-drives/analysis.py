"""Part 3: the Cox model and checking proportional hazards on six 12 TB drive models.

python analysis.py --registry /path/to/data --output /path/to/new-dir

Reads the per-drive Backblaze Drive Stats reduction pinned in inputs.json (one
row per drive, April 2013 to June 2026), keeps the six 12 TB models, puts each
drive on the age scale from its power-on hours with delayed entry, and fits
Cox proportional hazards models by maximum partial likelihood (Breslow ties).
It then checks the proportional hazards assumption four ways: log-minus-log
survival curves, scaled Schoenfeld residuals by age, a model with a hazard
ratio that changes with log age (likelihood-ratio test), and Cox models fitted
within age bands and with follow-up cut at several ages. Restricted mean
survival up to five years is reported as a summary that does not need the
assumption. Standard library only. Every number goes to results.json.
"""

from __future__ import annotations

import argparse
import bisect
import csv
import hashlib
import json
import math
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
YEAR = 365.25
MODELS = (
    "HGST HUH721212ALN604",
    "HGST HUH721212ALE604",
    "HGST HUH721212ALE600",
    "ST12000NM0007",
    "ST12000NM0008",
    "ST12000NM001G",
)
REFERENCE = MODELS[0]
BANDS = ((0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (6, 9))
CUTS = (1, 2, 3, 4, 5, 6, 7, 9)
RMST_HORIZON = 5.0
MIN_BAND_EVENTS = 5
POWER_ON_TOLERANCE_DAYS = 30
GRID_STEP = 0.05
MIN_AT_RISK_FOR_CURVE = 100
WORKED_AGE_DAYS = 1003  # a failure age with failures in four models, for the article
Z = 1.959964


# ---------------------------------------------------------------- inputs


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


@dataclass(frozen=True)
class Drive:
    model: str
    cohort: int
    entry: int  # age in days on the first day seen
    exit: int  # age in days at the end of the last day at risk
    event: bool
    retired: bool  # left before the end of the data without a failure


def build_drives(
    rows: Iterable[Mapping[str, str]], data_end: date, models: Sequence[str] = MODELS
) -> tuple[list[Drive], Counter[str]]:
    """Drives of the chosen models on the power-on age scale, and counts of the others.

    Age is power-on time: the SMART 9 hours on the first and last observation that
    reported them, moved to the first day seen and to the exit day at one day per
    day. A drive that was switched off for a while ages less than the calendar.
    Drives whose power-on hours grow faster than the calendar are dropped.
    """
    drives: list[Drive] = []
    dropped: Counter[str] = Counter()
    for row in rows:
        if row["model"] not in models:
            continue
        if not row["poh_first"] or not row["poh_last"]:
            dropped["no_power_on_hours"] += 1
            continue
        first = date.fromisoformat(row["first_date"])
        poh_first_date = date.fromisoformat(row["poh_first_date"])
        poh_last_date = date.fromisoformat(row["poh_last_date"])
        power_on_days = (int(row["poh_last"]) - int(row["poh_first"])) / 24
        calendar_days = (poh_last_date - poh_first_date).days
        if power_on_days > calendar_days + POWER_ON_TOLERANCE_DAYS:
            dropped["power_on_hours_exceed_calendar"] += 1
            continue
        if power_on_days < calendar_days - POWER_ON_TOLERANCE_DAYS:
            dropped["kept_switched_off_for_a_while"] += 1
        entry_days = int(row["poh_first"]) / 24 - (poh_first_date - first).days
        if entry_days < -1:
            dropped["negative_entry_age"] += 1
            continue
        event = bool(row["failure_date"])
        end = date.fromisoformat(row["failure_date"] if event else row["last_date"])
        entry = max(0, round(entry_days))
        exit_ = round(int(row["poh_last"]) / 24 + (end - poh_last_date).days) + 1
        if exit_ <= entry:
            dropped["exit_not_after_entry"] += 1
            continue
        drives.append(
            Drive(
                model=row["model"],
                cohort=first.year,
                entry=entry,
                exit=exit_,
                event=event,
                retired=not event and end < data_end,
            )
        )
    return drives, dropped


# ------------------------------------------------------ Kaplan-Meier, RMST


@dataclass(frozen=True)
class Step:
    t: int
    at_risk: int
    events: int
    survival: float
    greenwood: float


def product_limit(drives: Sequence[Drive]) -> list[Step]:
    """Kaplan-Meier with delayed entry, at risk at t when entry < t <= exit (days)."""
    starts = sorted(d.entry for d in drives)
    ends = sorted(d.exit for d in drives)
    counts = Counter(d.exit for d in drives if d.event)
    survival, greenwood = 1.0, 0.0
    steps = [Step(0, len(drives), 0, 1.0, 0.0)]
    for t in sorted(counts):
        n = bisect.bisect_left(starts, t) - bisect.bisect_left(ends, t)
        d = counts[t]
        if n <= 0:
            continue
        survival *= 1 - d / n
        if n > d:
            greenwood += d / (n * (n - d))
        steps.append(Step(t, n, d, survival, greenwood))
    return steps


def at_risk(drives: Sequence[Drive], t: float) -> int:
    return sum(1 for d in drives if d.entry < t <= d.exit)


def survival_at(curve: Sequence[Step], t: float) -> Step:
    found = curve[0]
    for step in curve:
        if step.t > t:
            break
        found = step
    return found


def log_log_interval(step: Step) -> tuple[float, float]:
    if step.survival <= 0 or step.survival >= 1 or step.greenwood == 0:
        return step.survival, step.survival
    spread = Z * math.sqrt(step.greenwood) / abs(math.log(step.survival))
    return step.survival ** math.exp(spread), step.survival ** math.exp(-spread)


def rmst(curve: Sequence[Step], horizon: float) -> tuple[float, float]:
    """Restricted mean survival up to horizon (days) and its variance (Klein-Moeschberger)."""
    knots = [s for s in curve if 0 < s.t <= horizon]
    times = [0, *(s.t for s in knots), horizon]
    levels = [1.0, *(s.survival for s in knots)]
    area = sum(level * (b - a) for level, a, b in zip(levels, times, times[1:], strict=False))
    variance = 0.0
    for i, step in enumerate(knots):
        tail = sum(levels[j + 1] * (times[j + 2] - times[j + 1]) for j in range(i, len(knots)))
        if step.at_risk > step.events:
            variance += tail**2 * step.events / (step.at_risk * (step.at_risk - step.events))
    return area, variance


# ------------------------------------------------------------- Cox model


@dataclass(frozen=True)
class EventTime:
    t: int
    deaths: tuple[int, ...]  # per group
    at_risk: tuple[int, ...]  # per group


def event_table(
    drives: Sequence[Drive], groups: Sequence[str], strata: Callable[[Drive], Any] | None = None
) -> list[EventTime]:
    """Distinct failure ages with deaths and risk sets per group, within strata."""
    by_stratum: dict[Any, list[Drive]] = {}
    for d in drives:
        by_stratum.setdefault(strata(d) if strata else 0, []).append(d)
    index = {g: i for i, g in enumerate(groups)}
    table: list[EventTime] = []
    for key in sorted(by_stratum):
        members = by_stratum[key]
        starts = [sorted(d.entry for d in members if d.model == g) for g in groups]
        ends = [sorted(d.exit for d in members if d.model == g) for g in groups]
        deaths: dict[int, list[int]] = {}
        for d in members:
            if d.event:
                deaths.setdefault(d.exit, [0] * len(groups))[index[d.model]] += 1
        for t in sorted(deaths):
            n = tuple(
                bisect.bisect_left(s, t) - bisect.bisect_left(e, t)
                for s, e in zip(starts, ends, strict=True)
            )
            table.append(EventTime(t, tuple(deaths[t]), n))
    return table


def solve(matrix: list[list[float]], vector: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting."""
    n = len(vector)
    a = [[*row, vector[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-300:
            raise ValueError("Singular information matrix")
        a[col], a[pivot] = a[pivot], a[col]
        for r in range(col + 1, n):
            f = a[r][col] / a[col][col]
            for c in range(col, n + 1):
                a[r][c] -= f * a[col][c]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (a[r][n] - sum(a[r][c] * x[c] for c in range(r + 1, n))) / a[r][r]
    return x


def inverse(matrix: list[list[float]]) -> list[list[float]]:
    n = len(matrix)
    columns = [solve(matrix, [1.0 if i == j else 0.0 for i in range(n)]) for j in range(n)]
    return [[columns[j][i] for j in range(n)] for i in range(n)]


Design = Callable[[int, int], list[float]]  # (group index, age in days) -> covariates


def partial_likelihood(
    table: Sequence[EventTime], design: Design, beta: Sequence[float]
) -> tuple[float, list[float], list[list[float]]]:
    """Breslow log partial likelihood, score and observed information."""
    p = len(beta)
    loglik = 0.0
    score = [0.0] * p
    info = [[0.0] * p for _ in range(p)]
    for row in table:
        total = sum(row.deaths)
        s0 = 0.0
        s1 = [0.0] * p
        s2 = [[0.0] * p for _ in range(p)]
        for g, n in enumerate(row.at_risk):
            x = design(g, row.t)
            eta = sum(b * v for b, v in zip(beta, x, strict=True))
            if row.deaths[g]:
                loglik += row.deaths[g] * eta
                for k in range(p):
                    score[k] += row.deaths[g] * x[k]
            if n == 0:
                continue
            w = n * math.exp(eta)
            s0 += w
            for k in range(p):
                s1[k] += w * x[k]
                for j in range(k + 1):
                    s2[k][j] += w * x[k] * x[j]
        loglik -= total * math.log(s0)
        mean = [v / s0 for v in s1]
        for k in range(p):
            score[k] -= total * mean[k]
            for j in range(k + 1):
                value = total * (s2[k][j] / s0 - mean[k] * mean[j])
                info[k][j] += value
                if j != k:
                    info[j][k] += value
    return loglik, score, info


@dataclass
class CoxFit:
    beta: list[float]
    covariance: list[list[float]]
    loglik: float
    loglik_null: float
    events: int
    iterations: int


def fit_cox(table: Sequence[EventTime], design: Design, p: int, max_iter: int = 60) -> CoxFit:
    """Newton-Raphson with step halving."""
    beta = [0.0] * p
    loglik, score, info = partial_likelihood(table, design, beta)
    null = loglik
    iterations = 0
    while iterations < max_iter:
        iterations += 1
        step = solve(info, score)
        scale = 1.0
        while True:
            trial = [b + scale * s for b, s in zip(beta, step, strict=True)]
            new, new_score, new_info = partial_likelihood(table, design, trial)
            if new >= loglik - 1e-12 or scale < 1e-6:
                break
            scale /= 2
        converged = abs(new - loglik) < 1e-10
        beta, loglik, score, info = trial, new, new_score, new_info
        if converged:
            break
    return CoxFit(
        beta=beta,
        covariance=inverse(info),
        loglik=loglik,
        loglik_null=null,
        events=sum(sum(r.deaths) for r in table),
        iterations=iterations,
    )


def indicator_design(groups: Sequence[str]) -> tuple[Design, list[str]]:
    """One indicator per group other than the first (the reference)."""
    names = list(groups[1:])

    def design(g: int, t: int) -> list[float]:
        return [1.0 if g == k + 1 else 0.0 for k in range(len(names))]

    return design, names


def log_age_design(groups: Sequence[str]) -> tuple[Design, list[str]]:
    """Indicators plus indicator times log(age in years), centred at one year."""
    base, names = indicator_design(groups)

    def design(g: int, t: int) -> list[float]:
        x = base(g, t)
        return x + [v * math.log(t / YEAR) for v in x]

    return design, names + [f"{n} x log age" for n in names]


def summarise(fit: CoxFit, names: Sequence[str]) -> list[dict[str, Any]]:
    out = []
    for k, name in enumerate(names):
        b = fit.beta[k]
        se = math.sqrt(fit.covariance[k][k])
        out.append(
            {
                "term": name,
                "coef": b,
                "se": se,
                "hr": math.exp(b),
                "hr_low": math.exp(b - Z * se),
                "hr_high": math.exp(b + Z * se),
                "z": b / se,
                "p": math.erfc(abs(b / se) / math.sqrt(2)),
            }
        )
    return out


def chi2_sf(x: float, df: int) -> float:
    """Upper tail of the chi-squared distribution (series for the regularised gamma)."""
    if x <= 0:
        return 1.0
    a, half = df / 2, x / 2
    if half < a + 1:
        term = total = 1.0 / a
        n = a
        while term > total * 1e-15:
            n += 1
            term *= half / n
            total += term
        lower = total * math.exp(-half + a * math.log(half) - math.lgamma(a))
        return max(0.0, 1.0 - lower)
    # Continued fraction (Lentz) for the upper tail.
    b = half + 1 - a
    c = 1 / 1e-300
    d = 1 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1e-300 if abs(d) < 1e-300 else d
        c = b + an / c
        c = 1e-300 if abs(c) < 1e-300 else c
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-15:
            break
    return math.exp(-half + a * math.log(half) - math.lgamma(a)) * h


# ------------------------------------------------- checks of the assumption


def schoenfeld(
    table: Sequence[EventTime], fit: CoxFit, design: Design, p: int
) -> list[dict[str, Any]]:
    """Scaled Schoenfeld residuals, one record per failure age and group with deaths."""
    records = []
    events = fit.events
    for row in table:
        s0 = 0.0
        s1 = [0.0] * p
        for g, n in enumerate(row.at_risk):
            if n == 0:
                continue
            x = design(g, row.t)
            w = n * math.exp(sum(b * v for b, v in zip(fit.beta, x, strict=True)))
            s0 += w
            for k in range(p):
                s1[k] += w * x[k]
        mean = [v / s0 for v in s1]
        for g, d in enumerate(row.deaths):
            if not d:
                continue
            x = design(g, row.t)
            residual = [x[k] - mean[k] for k in range(p)]
            scaled = [
                fit.beta[k] + events * sum(fit.covariance[k][j] * residual[j] for j in range(p))
                for k in range(p)
            ]
            records.append({"t": row.t, "deaths": d, "residual": residual, "scaled": scaled})
    return records


def zph_test(records: Sequence[Mapping[str, Any]], fit: CoxFit, p: int) -> dict[str, Any]:
    """Grambsch-Therneau test of the scaled residuals against log age (the classic form)."""
    weights = [r["deaths"] for r in records]
    g = [math.log(r["t"] / YEAR) for r in records]
    total = sum(weights)
    g_mean = sum(w * v for w, v in zip(weights, g, strict=True)) / total
    centred = [v - g_mean for v in g]
    sxx = sum(w * c * c for w, c in zip(weights, centred, strict=True))
    u = [
        sum(c * r["residual"][k] * r["deaths"] for c, r in zip(centred, records, strict=True))
        for k in range(p)
    ]
    per_term = []
    for k in range(p):
        statistic = u[k] ** 2 * fit.events * fit.covariance[k][k] / sxx
        per_term.append({"chi2": statistic, "p": chi2_sf(statistic, 1)})
    vu = [sum(fit.covariance[k][j] * u[j] for j in range(p)) for k in range(p)]
    global_stat = fit.events * sum(u[k] * vu[k] for k in range(p)) / sxx
    return {
        "terms": per_term,
        "global_chi2": global_stat,
        "global_df": p,
        "global_p": chi2_sf(global_stat, p),
    }


def binned_scaled(
    records: Sequence[Mapping[str, Any]], p: int, bands: Sequence[tuple[float, float]] = BANDS
) -> list[dict[str, Any]]:
    """Mean scaled Schoenfeld residual per age band: a rough log hazard ratio at that age."""
    out = []
    for lo, hi in bands:
        chosen = [r for r in records if lo * YEAR < r["t"] <= hi * YEAR]
        weight = sum(r["deaths"] for r in chosen)
        if not weight:
            out.append({"band": [lo, hi], "events": 0, "mean": [None] * p})
            continue
        out.append(
            {
                "band": [lo, hi],
                "events": weight,
                "mean": [
                    sum(r["scaled"][k] * r["deaths"] for r in chosen) / weight for k in range(p)
                ],
            }
        )
    return out


def band_fits(drives: Sequence[Drive]) -> list[dict[str, Any]]:
    """A separate Cox model within each age band, for models with enough failures there."""
    out: list[dict[str, Any]] = []
    for lo, hi in BANDS:
        events = Counter(d.model for d in drives if d.event and lo * YEAR < d.exit <= hi * YEAR)
        groups = [m for m in MODELS if events[m] >= MIN_BAND_EVENTS]
        if REFERENCE not in groups or len(groups) < 2:
            out.append({"band": [lo, hi], "terms": []})
            continue
        table = [
            r
            for r in event_table([d for d in drives if d.model in groups], groups)
            if lo * YEAR < r.t <= hi * YEAR
        ]
        design, names = indicator_design(groups)
        fit = fit_cox(table, design, len(names))
        out.append(
            {
                "band": [lo, hi],
                "events": {m: events[m] for m in MODELS},
                "terms": summarise(fit, names),
            }
        )
    return out


def cut_fits(drives: Sequence[Drive]) -> list[dict[str, Any]]:
    """The proportional hazards model with follow-up stopped at several ages."""
    full = event_table(drives, MODELS)
    design, names = indicator_design(MODELS)
    out = []
    for cut in CUTS:
        table = [r for r in full if r.t <= cut * YEAR]
        fit = fit_cox(table, design, len(names))
        out.append({"cut_years": cut, "events": fit.events, "terms": summarise(fit, names)})
    return out


# ------------------------------------------------------------------ results


def band_rates(drives: Sequence[Drive], model: str) -> list[dict[str, Any]]:
    """Failures per 1,000 drive-years by age band."""
    out = []
    chosen = [d for d in drives if d.model == model]
    for lo, hi in BANDS:
        a, b = lo * YEAR, hi * YEAR
        exposure = sum(max(0.0, min(d.exit, b) - max(d.entry, a)) for d in chosen) / YEAR
        events = sum(1 for d in chosen if d.event and a < d.exit <= b)
        rate = low = high = None
        if exposure:
            rate = 1000 * events / exposure
            if events:
                se = 1 / math.sqrt(events)
                low, high = rate * math.exp(-Z * se), rate * math.exp(Z * se)
        out.append(
            {
                "band": [lo, hi],
                "drive_years": exposure,
                "events": events,
                "rate": rate,
                "low": low,
                "high": high,
            }
        )
    return out


def curve_grid(curve: Sequence[Step], drives: Sequence[Drive]) -> list[list[float]]:
    """The curve every GRID_STEP years while at least MIN_AT_RISK_FOR_CURVE drives are at risk."""
    starts = sorted(d.entry for d in drives)
    ends = sorted(d.exit for d in drives)
    out = []
    i = 0
    while True:
        age = i * GRID_STEP
        t = age * YEAR
        n = bisect.bisect_left(starts, t) - bisect.bisect_left(ends, t)
        if i > 0 and n < MIN_AT_RISK_FOR_CURVE:
            break
        out.append([round(age, 4), survival_at(curve, t).survival])
        i += 1
    return out


def describe(drives: Sequence[Drive], model: str, curve: Sequence[Step]) -> dict[str, Any]:
    chosen = [d for d in drives if d.model == model]
    entries = sorted(d.entry for d in chosen)
    last_age = max(d.exit for d in chosen) / YEAR
    summary: dict[str, Any] = {
        "drives": len(chosen),
        "failures": sum(d.event for d in chosen),
        "retired": sum(d.retired for d in chosen),
        "open_at_end": sum(1 for d in chosen if not d.event and not d.retired),
        "entered_after_six_months": sum(1 for d in chosen if d.entry > YEAR / 2),
        "median_entry_days": entries[len(entries) // 2],
        "drive_years": sum(d.exit - d.entry for d in chosen) / YEAR,
        "cohorts": dict(sorted(Counter(d.cohort for d in chosen).items())),
        "max_age_years": last_age,
        "at_risk_by_year": [at_risk(chosen, y * YEAR) for y in range(0, 10)],
        "survival": {},
    }
    for years in (1, 2, 3, 4, 5, 6):
        if years <= last_age:
            step = survival_at(curve, years * YEAR)
            low, high = log_log_interval(step)
            summary["survival"][str(years)] = {
                "s": step.survival,
                "low": low,
                "high": high,
                "at_risk": at_risk(chosen, years * YEAR),
            }
    area, variance = rmst(curve, RMST_HORIZON * YEAR)
    summary["rmst_5y_years"] = {"value": area / YEAR, "se": math.sqrt(variance) / YEAR}
    summary["grid"] = curve_grid(curve, chosen)
    return summary


def analyse(rows: Iterable[Mapping[str, str]], data_end: date) -> dict[str, Any]:
    drives, dropped = build_drives(rows, data_end)
    curves = {m: product_limit([d for d in drives if d.model == m]) for m in MODELS}

    table = event_table(drives, MODELS)
    design, names = indicator_design(MODELS)
    ph = fit_cox(table, design, len(names))
    stratified = fit_cox(event_table(drives, MODELS, strata=lambda d: d.cohort), design, len(names))
    log_design, log_names = log_age_design(MODELS)
    varying = fit_cox(table, log_design, len(log_names))
    lr = 2 * (varying.loglik - ph.loglik)

    residuals = schoenfeld(table, ph, design, len(names))
    reference_rmst = describe(drives, REFERENCE, curves[REFERENCE])["rmst_5y_years"]

    models = {m: describe(drives, m, curves[m]) for m in MODELS}
    for m in MODELS:
        own = models[m]["rmst_5y_years"]
        diff = own["value"] - reference_rmst["value"]
        se = math.sqrt(own["se"] ** 2 + reference_rmst["se"] ** 2)
        own["difference_from_reference"] = {
            "value": diff,
            "low": diff - Z * se,
            "high": diff + Z * se,
        }
        models[m]["rates"] = band_rates(drives, m)

    return {
        "models": list(MODELS),
        "reference": REFERENCE,
        "bands": [list(b) for b in BANDS],
        "data": {
            "drives": len(drives),
            "failures": sum(d.event for d in drives),
            "dropped": {k: v for k, v in sorted(dropped.items()) if not k.startswith("kept_")},
            "kept_switched_off_for_a_while": dropped["kept_switched_off_for_a_while"],
            "failure_days": len(table),
            "drive_years": sum(d.exit - d.entry for d in drives) / YEAR,
        },
        "by_model": models,
        "cox": {
            "terms": summarise(ph, names),
            "loglik": ph.loglik,
            "loglik_null": ph.loglik_null,
            "lr_chi2": 2 * (ph.loglik - ph.loglik_null),
            "lr_df": len(names),
            "events": ph.events,
            "iterations": ph.iterations,
        },
        "cox_stratified_by_cohort": {
            "terms": summarise(stratified, names),
            "events": stratified.events,
        },
        "cox_log_age": {
            "terms": summarise(varying, log_names),
            "lr_chi2_against_ph": lr,
            "lr_df": len(names),
            "lr_p": chi2_sf(lr, len(names)),
            "ratio_by_age": {
                name: {
                    str(age): math.exp(
                        varying.beta[k] + varying.beta[k + len(names)] * math.log(age)
                    )
                    for age in (0.5, 1, 2, 3, 4, 5, 6)
                }
                for k, name in enumerate(names)
            },
        },
        "zph": zph_test(residuals, ph, len(names)),
        "schoenfeld_by_band": binned_scaled(residuals, len(names)),
        "band_fits": band_fits(drives),
        "worked_failure_age": worked_failure_age(table, ph),
        "implied_survival": implied_survival(models, ph),
        "cut_fits": cut_fits(drives),
    }


def worked_failure_age(table: Sequence[EventTime], fit: CoxFit) -> dict[str, Any]:
    """The risk set at one failure age and the fitted chance that a failure came from each model."""
    row = next(r for r in table if r.t == WORKED_AGE_DAYS)
    weights = [n * math.exp(b) for n, b in zip(row.at_risk, [0.0, *fit.beta], strict=True)]
    total_weight = sum(weights)
    total_at_risk = sum(row.at_risk)
    return {
        "age_days": row.t,
        "age_years": row.t / YEAR,
        "deaths": dict(zip(MODELS, row.deaths, strict=True)),
        "at_risk": dict(zip(MODELS, row.at_risk, strict=True)),
        "total_at_risk": total_at_risk,
        "share_of_risk_set": {
            m: n / total_at_risk for m, n in zip(MODELS, row.at_risk, strict=True)
        },
        "fitted_probability": {m: w / total_weight for m, w in zip(MODELS, weights, strict=True)},
    }


def implied_survival(models: Mapping[str, Any], fit: CoxFit) -> dict[str, Any]:
    """Each model's survival as the proportional hazards model implies it, S_ref ** HR, by year."""
    reference = models[REFERENCE]["survival"]
    out: dict[str, Any] = {}
    for k, model in enumerate(MODELS[1:]):
        ratio = math.exp(fit.beta[k])
        out[model] = {
            years: {
                "implied": reference[years]["s"] ** ratio,
                "kaplan_meier": value["s"],
                "at_risk": value["at_risk"],
            }
            for years, value in models[model]["survival"].items()
            if years in reference
        }
    return out


def read_rows(paths: Iterable[Path]) -> Iterable[dict[str, str]]:
    for path in paths:
        with path.open(encoding="utf-8", newline="") as handle:
            yield from csv.DictReader(handle)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    inputs = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
    paths = [verified(args.registry, entry) for entry in inputs["lifetimes"]]
    results = analyse(read_rows(paths), date.fromisoformat(inputs["data_end"]))
    results["inputs"] = {
        "registry_commit": inputs["registry_commit"],
        "dataset_id": inputs["dataset_id"],
        "files": [entry["path"] for entry in inputs["lifetimes"]],
    }
    args.output.mkdir(parents=False, exist_ok=False)
    (args.output / "results.json").write_text(
        json.dumps(results, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
