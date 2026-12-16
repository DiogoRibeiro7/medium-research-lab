"""Part 6: recurrent events, on repeated safety recalls of the same vehicles.

python analysis.py --registry /path/to/data --output /path/to/new-dir

Reads the NHTSA recalls flat file pinned in inputs.json (US public domain):
one record per recall campaign, affected make, model and model year and
recalled component. The unit is a light-vehicle make, model and model year
(model years 2000 to 2019) as NHTSA records it. Only units with at least one
vehicle recall are in the file, so the clock starts at a unit's first recall
report and the events are its later recall reports, counted once per report
date. Follow-up ends on 30 November 2026.

The questions are how many further recalls follow a first one and how soon,
and what each standard recurrent-event method says about it: the mean
cumulative function, a naive count per unit, the Andersen-Gill model with
naive and robust variances, the Prentice-Williams-Peterson gap-time model, a
model of the first gap only, and a model with the number of earlier recalls as
a covariate, set against a simulation in which earlier recalls change nothing.
Standard library only. Every number goes to results.json.
"""

from __future__ import annotations

import argparse
import bisect
import datetime as dt
import hashlib
import io
import json
import math
import random
import zipfile
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
Z = 1.959964
YEAR = 365.25
FOLLOW_END = dt.date(2026, 11, 30)
MODEL_YEARS = (2000, 2019)
FIELDS = 29
LIGHT_MAKES = frozenset(
    {
        "ACURA", "ALFA ROMEO", "AUDI", "BMW", "BUICK", "CADILLAC", "CHEVROLET", "CHRYSLER",
        "DODGE", "FIAT", "FORD", "GENESIS", "GMC", "HONDA", "HUMMER", "HYUNDAI", "INFINITI",
        "JAGUAR", "JEEP", "KIA", "LAND ROVER", "LEXUS", "LINCOLN", "MASERATI", "MAZDA",
        "MERCEDES-BENZ", "MERCURY", "MINI", "MITSUBISHI", "NISSAN", "OLDSMOBILE", "PONTIAC",
        "PORSCHE", "RAM", "SAAB", "SATURN", "SCION", "SMART", "SUBARU", "SUZUKI", "TESLA",
        "TOYOTA", "VOLKSWAGEN", "VOLVO",
    }
)  # fmt: skip
MAKE_ALIASES = {"MERCEDES BENZ": "MERCEDES-BENZ"}
ERAS = ((2000, 2006, "2000-2006"), (2007, 2013, "2007-2013"), (2014, 2019, "2014-2019"))
AGE_BANDS = (
    (-math.inf, 1.0, "under 1"),
    (1.0, 3.0, "1-3"),
    (3.0, 6.0, "3-6"),
    (6.0, math.inf, "6+"),
)
MCF_YEARS = (1, 2, 3, 5, 10)
HORIZON_YEARS = 5
BOOTSTRAP = 200
SEED = 2026
SIM_UNITS = 8000
SIM_REPLICATES = 20
MAX_STRATUM = 5  # PWP strata: 2nd, 3rd, 4th, 5th and later recalls
SHOCK_UNITS = 100  # a campaign reaching this many units in the population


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
class Record:
    campaign: str
    make: str
    model: str
    model_year: str
    component: str
    kind: str
    report_date: str


def parse_lines(lines: Sequence[str], counts: Counter[str]) -> list[Record]:
    """Records of the tab-separated flat file (29 fields, no header)."""
    out = []
    for line in lines:
        fields = line.rstrip("\r\n").split("\t")
        if fields == [""]:
            counts["empty_lines"] += 1
            continue
        if len(fields) != FIELDS:
            raise ValueError(f"Record with {len(fields)} fields, expected {FIELDS}")
        counts["records"] += 1
        out.append(
            Record(
                campaign=fields[1].strip(),
                make=fields[2].strip(),
                model=fields[3].strip(),
                model_year=fields[4].strip(),
                component=fields[6].strip(),
                kind=fields[10].strip(),
                report_date=fields[15].strip(),
            )
        )
    return out


def read_flat_file(path: Path, counts: Counter[str]) -> list[Record]:
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != 1:
            raise ValueError(f"{path.name}: expected one file, found {names}")
        with archive.open(names[0]) as handle:
            text = io.TextIOWrapper(handle, encoding="utf-8", newline="")
            return parse_lines(list(text), counts)


def day(text: str) -> dt.date:
    return dt.date(int(text[:4]), int(text[4:6]), int(text[6:8]))


# ---------------------------------------------------------------- units


@dataclass
class Unit:
    make: str
    model: str
    model_year: int
    first: dt.date
    first_airbag: bool
    later: list[int]  # days from the first recall report to each later one
    end: int  # days from the first recall report to the end of follow-up

    @property
    def era(self) -> str:
        return next(label for lo, hi, label in ERAS if lo <= self.model_year <= hi)

    @property
    def age_at_first(self) -> float:
        """Years from 1 July before the model year, a common start of sales, to the first recall."""
        return (self.first - dt.date(self.model_year - 1, 7, 1)).days / YEAR

    @property
    def age_band(self) -> str:
        return next(label for lo, hi, label in AGE_BANDS if lo <= self.age_at_first < hi)


def build_units(records: Sequence[Record]) -> tuple[list[Unit], dict[str, Any]]:
    """Light-vehicle units with their recall report dates and the campaigns behind them."""
    dates: dict[tuple[str, str, int], dict[dt.date, set[tuple[str, str]]]] = defaultdict(
        lambda: defaultdict(set)
    )
    kept_records = 0
    for rec in records:
        if rec.kind != "V" or not rec.model_year.isdigit():
            continue
        make = MAKE_ALIASES.get(rec.make, rec.make)
        year = int(rec.model_year)
        if make not in LIGHT_MAKES or not MODEL_YEARS[0] <= year <= MODEL_YEARS[1]:
            continue
        kept_records += 1
        group = rec.component.split(":")[0].strip()
        dates[(make, rec.model, year)][day(rec.report_date)].add((rec.campaign, group))
    units = []
    campaign_units: Counter[str] = Counter()
    unit_campaigns: dict[tuple[str, str, int], list[tuple[dt.date, set[str]]]] = {}
    late_first = 0
    for key, by_date in dates.items():
        ordered = sorted(by_date)
        if ordered[0] > FOLLOW_END:
            late_first += 1
            continue
        first = ordered[0]
        later = [(d - first).days for d in ordered[1:] if d <= FOLLOW_END]
        units.append(
            Unit(
                make=key[0],
                model=key[1],
                model_year=key[2],
                first=first,
                first_airbag=any(g == "AIR BAGS" for _, g in by_date[first]),
                later=later,
                end=(FOLLOW_END - first).days,
            )
        )
        for d in ordered:
            if d <= FOLLOW_END:
                for campaign in {c for c, _ in by_date[d]}:
                    campaign_units[campaign] += 1
        unit_campaigns[key] = [
            (d, {c for c, _ in by_date[d]}) for d in ordered[1:] if d <= FOLLOW_END
        ]
    # Later recall reports driven by a campaign that reached many units at once.
    shock_events = 0
    airbag_events = 0
    total_later = 0
    for key, events in unit_campaigns.items():
        for d, campaigns in events:
            total_later += 1
            if any(campaign_units[c] >= SHOCK_UNITS for c in campaigns):
                shock_events += 1
            if any(g == "AIR BAGS" for _, g in dates[key][d]):
                airbag_events += 1
    summary = {
        "vehicle_records_kept": kept_records,
        "units_first_recall_after_follow_up": late_first,
        "campaigns": len(campaign_units),
        "campaigns_reaching_100_units": sum(1 for n in campaign_units.values() if n >= SHOCK_UNITS),
        "largest_campaign_units": max(campaign_units.values()),
        "later_events": total_later,
        "later_events_from_campaigns_reaching_100_units": shock_events,
        "later_events_with_airbags": airbag_events,
    }
    return sorted(units, key=lambda u: (u.make, u.model, u.model_year)), summary


# ---------------------------------------------------------------- nonparametric


def mean_cumulative_function(units: Sequence[Unit], grid: Sequence[float]) -> list[float]:
    """Nelson-Aalen mean cumulative number of later recalls at each grid time (days)."""
    events: Counter[int] = Counter()
    for u in units:
        events.update(t for t in u.later)
    ends = sorted(u.end for u in units)
    at_risk = len(units)
    ended = 0
    mcf = 0.0
    out = []
    times = sorted(events)
    i = 0
    for g in grid:
        while i < len(times) and times[i] <= g:
            t = times[i]
            while ended < len(ends) and ends[ended] < t:
                ended += 1
                at_risk -= 1
            if at_risk > 0:
                mcf += events[t] / at_risk
            i += 1
        out.append(mcf)
    return out


def mcf_with_bootstrap(
    units: Sequence[Unit], years: Sequence[float], rng: random.Random
) -> dict[str, Any]:
    grid = [y * YEAR for y in years]
    point = mean_cumulative_function(units, grid)
    draws: list[list[float]] = [[] for _ in grid]
    for _ in range(BOOTSTRAP):
        sample = [units[rng.randrange(len(units))] for _ in units]
        for k, value in enumerate(mean_cumulative_function(sample, grid)):
            draws[k].append(value)
    out = {}
    for y, p, d in zip(years, point, draws, strict=True):
        d.sort()
        out[str(y)] = {
            "mcf": p,
            "low": d[int(0.025 * BOOTSTRAP)],
            "high": d[int(0.975 * BOOTSTRAP) - 1],
            "at_risk": sum(1 for u in units if u.end >= y * YEAR),
        }
    return out


def kaplan_meier_median(times: Sequence[tuple[int, int]]) -> float | None:
    """Median from (time, event) pairs."""
    at_risk = len(times)
    s = 1.0
    by_time: Counter[tuple[int, int]] = Counter(times)
    for t in sorted({t for t, _ in times}):
        d = by_time[(t, 1)]
        if d:
            s *= 1 - d / at_risk
            if s <= 0.5:
                return float(t)
        at_risk -= d + by_time[(t, 0)]
    return None


def kaplan_meier_curve(times: Sequence[tuple[int, int]]) -> list[list[float]]:
    at_risk = len(times)
    s = 1.0
    by_time: Counter[tuple[int, int]] = Counter(times)
    out = []
    for t in sorted({t for t, _ in times}):
        d = by_time[(t, 1)]
        if d:
            s *= 1 - d / at_risk
            out.append([t, round(s, 6), at_risk])
        at_risk -= d + by_time[(t, 0)]
    return out


# ---------------------------------------------------------------- Cox for counting processes


@dataclass(frozen=True)
class Row:
    stratum: int
    start: float
    stop: float
    event: int
    x: tuple[float, ...]
    cluster: int


@dataclass(frozen=True)
class CoxFit:
    names: tuple[str, ...]
    beta: tuple[float, ...]
    naive_se: tuple[float, ...]
    robust_se: tuple[float, ...]
    loglik: float
    events: int
    rows: int

    def table(self) -> dict[str, dict[str, float]]:
        out = {}
        for name, b, s0, s1 in zip(
            self.names, self.beta, self.naive_se, self.robust_se, strict=True
        ):
            out[name] = {
                "hr": math.exp(b),
                "naive_low": math.exp(b - Z * s0),
                "naive_high": math.exp(b + Z * s0),
                "robust_low": math.exp(b - Z * s1),
                "robust_high": math.exp(b + Z * s1),
                "se_ratio": s1 / s0,
            }
        return out


def solve(matrix: Sequence[Sequence[float]], vector: Sequence[float]) -> list[float]:
    n = len(vector)
    work = [[*matrix[i], vector[i]] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(work[r][col]))
        work[col], work[pivot] = work[pivot], work[col]
        if abs(work[col][col]) < 1e-12:
            raise ValueError("Singular information matrix")
        for r in range(n):
            if r != col:
                f = work[r][col] / work[col][col]
                work[r] = [a - f * b for a, b in zip(work[r], work[col], strict=True)]
    return [work[i][n] / work[i][i] for i in range(n)]


def invert(matrix: Sequence[Sequence[float]]) -> list[list[float]]:
    n = len(matrix)
    columns = [solve(matrix, [1.0 if i == j else 0.0 for i in range(n)]) for j in range(n)]
    return [[columns[j][i] for j in range(n)] for i in range(n)]


def cox_pieces(
    rows: Sequence[Row], beta: Sequence[float], want_residuals: bool = False
) -> tuple[float, list[float], list[list[float]], list[list[float]]]:
    """Breslow log partial likelihood, score, information and, optionally, score residuals."""
    p = len(beta)
    loglik = 0.0
    score = [0.0] * p
    info = [[0.0] * p for _ in range(p)]
    residuals: list[list[float]] = [[0.0] * p for _ in rows] if want_residuals else []
    risk = [math.exp(sum(b * v for b, v in zip(beta, r.x, strict=True))) for r in rows]
    by_stratum: dict[int, list[int]] = defaultdict(list)
    for i, r in enumerate(rows):
        by_stratum[r.stratum].append(i)
    for members in by_stratum.values():
        dead_at: dict[float, list[int]] = defaultdict(list)
        for i in members:
            if rows[i].event:
                dead_at[rows[i].stop].append(i)
        times = sorted(dead_at, reverse=True)
        by_stop = sorted(members, key=lambda i: rows[i].stop, reverse=True)
        by_start = sorted(members, key=lambda i: rows[i].start, reverse=True)
        s0 = 0.0
        s1 = [0.0] * p
        s2 = [[0.0] * p for _ in range(p)]
        add = remove = 0
        steps = []  # (time, deaths, s0, xbar) for residuals
        for t in times:
            while add < len(by_stop) and rows[by_stop[add]].stop >= t:
                i = by_stop[add]
                w = risk[i]
                x = rows[i].x
                s0 += w
                for a in range(p):
                    s1[a] += w * x[a]
                    for b in range(a, p):
                        s2[a][b] += w * x[a] * x[b]
                add += 1
            while remove < len(by_start) and rows[by_start[remove]].start >= t:
                i = by_start[remove]
                if rows[i].stop >= t:  # only rows already added
                    w = risk[i]
                    x = rows[i].x
                    s0 -= w
                    for a in range(p):
                        s1[a] -= w * x[a]
                        for b in range(a, p):
                            s2[a][b] -= w * x[a] * x[b]
                remove += 1
            dead = dead_at[t]
            d = len(dead)
            xbar = [v / s0 for v in s1]
            loglik += sum(math.log(risk[i]) for i in dead) - d * math.log(s0)
            for a in range(p):
                score[a] += sum(rows[i].x[a] for i in dead) - d * xbar[a]
                for b in range(a, p):
                    info[a][b] += d * (s2[a][b] / s0 - xbar[a] * xbar[b])
            steps.append((t, d, s0, xbar))
        if want_residuals:
            steps.sort()
            cum_a = [0.0]
            cum_b = [[0.0] * p]
            for _, d, s0_t, xb in steps:
                cum_a.append(cum_a[-1] + d / s0_t)
                cum_b.append([cum_b[-1][a] + d * xb[a] / s0_t for a in range(p)])
            step_times = [s[0] for s in steps]
            xbar_at = {s[0]: s[3] for s in steps}

            for i in members:
                r = rows[i]
                hi_pos = bisect.bisect_right(step_times, r.stop)
                lo_pos = bisect.bisect_right(step_times, r.start)
                a_sum = cum_a[hi_pos] - cum_a[lo_pos]
                res = []
                for a in range(p):
                    b_sum = cum_b[hi_pos][a] - cum_b[lo_pos][a]
                    value = -risk[i] * (r.x[a] * a_sum - b_sum)
                    if r.event:
                        value += r.x[a] - xbar_at[r.stop][a]
                    res.append(value)
                residuals[i] = res
    for a in range(p):
        for b in range(a):
            info[a][b] = info[b][a]
    return loglik, score, info, residuals


def fit_cox(rows: Sequence[Row], names: Sequence[str]) -> CoxFit:
    p = len(names)
    beta = [0.0] * p
    loglik = -math.inf
    for _ in range(50):
        loglik, score, info, _ = cox_pieces(rows, beta)
        step = solve(info, score)
        scale = 1.0
        while True:
            trial = [b + scale * s for b, s in zip(beta, step, strict=True)]
            new_loglik = cox_pieces(rows, trial)[0]
            if new_loglik >= loglik - 1e-9 or scale < 1e-4:
                break
            scale /= 2
        beta = trial
        if max(abs(scale * s) for s in step) < 1e-9:
            break
    loglik, _, info, residuals = cox_pieces(rows, beta, want_residuals=True)
    variance = invert(info)
    clusters: dict[int, list[float]] = defaultdict(lambda: [0.0] * p)
    for r, res in zip(rows, residuals, strict=True):
        acc = clusters[r.cluster]
        for a in range(p):
            acc[a] += res[a]
    meat = [[sum(u[a] * u[b] for u in clusters.values()) for b in range(p)] for a in range(p)]
    robust = [
        [
            sum(variance[a][k] * meat[k][m] * variance[m][b] for k in range(p) for m in range(p))
            for b in range(p)
        ]
        for a in range(p)
    ]
    return CoxFit(
        names=tuple(names),
        beta=tuple(beta),
        naive_se=tuple(math.sqrt(variance[a][a]) for a in range(p)),
        robust_se=tuple(math.sqrt(robust[a][a]) for a in range(p)),
        loglik=loglik,
        events=sum(r.event for r in rows),
        rows=len(rows),
    )


# ---------------------------------------------------------------- designs


COVARIATES = (
    "model year 2007-2013",
    "model year 2014-2019",
    "first recall at 1-3 years",
    "first recall at 3-6 years",
    "first recall at 6+ years",
    "first recall involved air bags",
)


def covariates(u: Unit) -> tuple[float, ...]:
    return (
        float(u.era == "2007-2013"),
        float(u.era == "2014-2019"),
        float(u.age_band == "1-3"),
        float(u.age_band == "3-6"),
        float(u.age_band == "6+"),
        float(u.first_airbag),
    )


def gaps(u: Unit) -> list[tuple[int, float, float, int]]:
    """(event number of the recall that ends the gap, gap start, gap end, ended by a recall).

    Event number 2 is the second recall overall, the first after the index recall.
    Recalls on the same day as the previous one cannot happen: dates are distinct.
    """
    out = []
    previous = 0.0
    for k, t in enumerate(u.later, start=2):
        out.append((k, previous, float(t), 1))
        previous = float(t)
    if u.end > previous:
        out.append((len(u.later) + 2, previous, float(u.end), 0))
    return out


def andersen_gill_rows(units: Sequence[Unit], prior_count: bool = False) -> list[Row]:
    rows = []
    for c, u in enumerate(units):
        x = covariates(u)
        for k, start, stop, event in gaps(u):
            extra: tuple[float, ...] = ()
            if prior_count:
                prior = k - 2  # later recalls before this gap
                extra = (float(prior == 1), float(prior == 2), float(prior >= 3))
            rows.append(Row(0, start, stop, event, x + extra, c))
    return rows


def pwp_gap_rows(units: Sequence[Unit]) -> list[Row]:
    rows = []
    for c, u in enumerate(units):
        x = covariates(u)
        for k, start, stop, event in gaps(u):
            rows.append(Row(min(k, MAX_STRATUM), 0.0, stop - start, event, x, c))
    return rows


def first_gap_rows(units: Sequence[Unit]) -> list[Row]:
    rows = []
    for c, u in enumerate(units):
        _, _, stop, event = gaps(u)[0]
        rows.append(Row(0, 0.0, stop, event, covariates(u), c))
    return rows


def gap_curves(units: Sequence[Unit]) -> dict[str, Any]:
    by_k: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for u in units:
        for k, start, stop, event in gaps(u):
            by_k[min(k, MAX_STRATUM)].append((int(stop - start), event))
    return {
        str(k): {
            "gaps": len(v),
            "recalls": sum(e for _, e in v),
            "median_days": kaplan_meier_median(v),
            "curve": kaplan_meier_curve(v),
        }
        for k, v in sorted(by_k.items())
    }


# ---------------------------------------------------------------- simulation


def simulate(rng: random.Random, units: int = SIM_UNITS) -> list[Unit]:
    """Units whose recalls follow a Poisson process with a unit-specific rate.

    The rate is a gamma frailty (shape 0.5, so variance 2) times 0.35 recalls a
    year. Earlier recalls change nothing. Follow-up is uniform between 4 and 20
    years. Covariates are all at their reference levels.
    """
    out = []
    for _ in range(units):
        rate = rng.gammavariate(0.5, 2.0) * 0.35 / YEAR
        end = int(rng.uniform(4, 20) * YEAR)
        times: list[int] = []
        t = 0.0
        while rate > 0:
            t += rng.expovariate(rate)
            day_t = int(t) + 1
            if day_t > end:
                break
            if not times or day_t > times[-1]:
                times.append(day_t)
        out.append(Unit("SIM", "SIM", 2000, dt.date(2010, 1, 1), False, times, end))
    return out


def simulation_summary() -> dict[str, Any]:
    rng = random.Random(SEED)
    prior: list[list[float]] = [[], [], []]
    medians: dict[str, list[float]] = defaultdict(list)
    for _ in range(SIM_REPLICATES):
        units = simulate(rng)
        rows = [
            Row(0, r.start, r.stop, r.event, r.x[-3:], r.cluster)
            for r in andersen_gill_rows(units, prior_count=True)
        ]
        fit = fit_cox(rows, ("1 earlier", "2 earlier", "3+ earlier"))
        for k in range(3):
            prior[k].append(math.exp(fit.beta[k]))
        for label, v in gap_curves(units).items():
            if v["median_days"] is not None:
                medians[label].append(v["median_days"])

    def summary(values: list[float]) -> dict[str, float]:
        values = sorted(values)
        return {"mean": sum(values) / len(values), "min": values[0], "max": values[-1]}

    return {
        "units": SIM_UNITS,
        "replicates": SIM_REPLICATES,
        "seed": SEED,
        "true_prior_count_hr": 1.0,
        "prior_count_hr": {
            name: summary(v) for name, v in zip(("1", "2", "3+"), prior, strict=True)
        },
        "median_gap_days_by_event_number": {k: summary(v) for k, v in sorted(medians.items())},
    }


# ---------------------------------------------------------------- analysis


def analyse(records: Sequence[Record], counts: Mapping[str, int]) -> dict[str, Any]:
    units, summary = build_units(records)
    rng = random.Random(SEED)
    total_later = sum(len(u.later) for u in units)
    by_era: dict[str, Any] = {}
    for _, _, label in ERAS:
        group = [u for u in units if u.era == label]
        follow = sum(u.end for u in group) / YEAR
        by_era[label] = {
            "units": len(group),
            "later_recalls": sum(len(u.later) for u in group),
            "mean_later_per_unit": sum(len(u.later) for u in group) / len(group),
            "unit_years": follow,
            "rate_per_unit_year": sum(len(u.later) for u in group) / follow,
            "mean_follow_up_years": follow / len(group),
            "mcf": mcf_with_bootstrap(group, MCF_YEARS, rng),
        }
    grid_years = [m / 12 for m in range(0, 241)]
    curves = {
        label: [
            round(v, 5)
            for v in mean_cumulative_function(
                [u for u in units if u.era == label], [y * YEAR for y in grid_years]
            )
        ]
        for _, _, label in ERAS
    }
    at_risk_curve = {
        label: [sum(1 for u in units if u.era == label and u.end >= y * YEAR) for y in grid_years]
        for _, _, label in ERAS
    }
    ag = fit_cox(andersen_gill_rows(units), COVARIATES)
    ag_prior = fit_cox(
        andersen_gill_rows(units, prior_count=True),
        (
            *COVARIATES,
            "1 earlier later recall",
            "2 earlier later recalls",
            "3+ earlier later recalls",
        ),
    )
    pwp = fit_cox(pwp_gap_rows(units), COVARIATES)
    first = fit_cox(first_gap_rows(units), COVARIATES)
    no_airbag_units = [
        Unit(u.make, u.model, u.model_year, u.first, u.first_airbag, u.later, u.end)
        for u in units
        if not u.first_airbag
    ]
    oldest, newest = by_era["2000-2006"], by_era["2014-2019"]
    comparisons = {
        "mcf_5y_newest_over_oldest": newest["mcf"]["5"]["mcf"] / oldest["mcf"]["5"]["mcf"],
        "naive_mean_newest_over_oldest": newest["mean_later_per_unit"]
        / oldest["mean_later_per_unit"],
        "naive_rate_newest_over_oldest": newest["rate_per_unit_year"]
        / oldest["rate_per_unit_year"],
        "share_units_with_no_later_recall": sum(1 for u in units if not u.later) / len(units),
    }
    return {
        "comparisons": comparisons,
        "data": {
            "records": counts["records"],
            "empty_lines": counts["empty_lines"],
            "follow_up_end": FOLLOW_END.isoformat(),
            "model_years": list(MODEL_YEARS),
            **summary,
        },
        "units": {
            "units": len(units),
            "later_recalls": total_later,
            "units_with_no_later_recall": sum(1 for u in units if not u.later),
            "recall_dates_per_unit": dict(
                sorted(Counter(min(len(u.later) + 1, 10) for u in units).items())
            ),
            "makes": len({u.make for u in units}),
            "units_by_make_top": Counter(u.make for u in units).most_common(10),
            "first_recall_airbag_units": sum(1 for u in units if u.first_airbag),
            "age_at_first_quantiles": {
                str(q): sorted(u.age_at_first for u in units)[int(q * (len(units) - 1))]
                for q in (0.1, 0.25, 0.5, 0.75, 0.9)
            },
            "by_age_band": dict(Counter(u.age_band for u in units)),
            "by_era": by_era,
            "mean_follow_up_years": sum(u.end for u in units) / len(units) / YEAR,
        },
        "mcf_curves": {"years": grid_years, "mcf": curves, "at_risk": at_risk_curve},
        "mcf_all": mcf_with_bootstrap(units, MCF_YEARS, rng),
        "gap_times": gap_curves(units),
        "models": {
            "andersen_gill": ag.table() | {"_events": ag.events, "_rows": ag.rows},
            "andersen_gill_prior_count": ag_prior.table() | {"_events": ag_prior.events},
            "pwp_gap_time": pwp.table() | {"_events": pwp.events, "_rows": pwp.rows},
            "first_gap": first.table() | {"_events": first.events, "_rows": first.rows},
        },
        "sensitivity_first_recall_not_airbag": {
            "units": len(no_airbag_units),
            "mcf": mcf_with_bootstrap(no_airbag_units, MCF_YEARS, rng),
        },
        "simulation": simulation_summary(),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    inputs = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
    counts: Counter[str] = Counter()
    records: list[Record] = []
    for name in ("pre_2010", "post_2010"):
        records.extend(read_flat_file(verified(args.registry, inputs["files"][name]), counts))
    verified(args.registry, inputs["files"]["dictionary"])
    results = analyse(records, counts)
    results["inputs"] = {
        "registry_commit": inputs["registry_commit"],
        "dataset_id": inputs["dataset_id"],
        "files": [entry["path"] for entry in inputs["files"].values()],
    }
    args.output.mkdir(parents=False, exist_ok=False)
    (args.output / "results.json").write_text(
        json.dumps(results, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
