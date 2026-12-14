"""Part 5: parametric and accelerated failure time models, and extrapolation, on Starlink.

python analysis.py --registry /path/to/data --output /path/to/new-dir

Reads the two files of the GCAT Standard Satellite Catalog pinned in
inputs.json (Jonathan C. McDowell, planet4589.org, CC BY 4.0) and keeps every
Starlink payload launched from 24 May 2019 to 30 June 2026. The event is
reentry, the clock starts at launch, and satellites still in orbit are censored
on 13 December 2026, the last full day before the catalogue's update stamp.

The question is how far a parametric survival model fitted to the reentries
seen so far can be trusted beyond its follow-up. Six families (exponential,
Weibull, Gompertz, log-normal, log-logistic and generalised gamma) are fitted
to the 1,665 first-generation (v1.0) satellites as their history was known at
the end of 2021, 2022, 2023 and 2024, and each fit's extrapolated share
reentered by five years after launch is compared with what has since been
observed. Accelerated failure time models then compare generations. Standard
library only. Every number goes to results.json.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
Z = 1.959964
CENSOR = dt.date(2026, 12, 13)
FIRST_LAUNCH = dt.date(2019, 5, 24)
LAST_LAUNCH = dt.date(2026, 6, 30)
CUTOFFS = (
    dt.date(2021, 12, 31),
    dt.date(2022, 12, 31),
    dt.date(2023, 12, 31),
    dt.date(2024, 12, 31),
)
YEAR = 365.25
HORIZONS = {"5y": 1826, "6y": 2191, "10y": 3652}
SHARE_YEARS = (1, 2, 3, 4, 5, 6)
BAND_DAYS = YEAR / 2
BANDS = 14
CURVE_DAYS = tuple(range(15, 3653, 15))
HAZARD_DAYS = tuple(range(15, 2557, 15))
DRAWS = 1000
SEED = 2026
FAMILY_NAMES = ("exponential", "weibull", "gompertz", "lognormal", "loglogistic", "gengamma")
AFT_FAMILIES = ("weibull", "loglogistic", "lognormal", "gengamma")
AFT_GENERATIONS = ("v1.0", "v1.5", "V2M")
QUANTILES = (0.02, 0.04, 0.06, 0.08)
GENERATIONS = ("v0.9", "v1.0", "v1.5", "V2M", "V2MD", "V2MO", "TSP")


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


def read_catalogue(text: str) -> tuple[list[dict[str, str]], str]:
    """Rows of a GCAT tab-separated catalogue and its update stamp."""
    lines = text.splitlines()
    if not lines or not lines[0].startswith("#JCAT"):
        raise ValueError("Not a GCAT catalogue: the first line must be the #JCAT header")
    header = lines[0].lstrip("#").split("\t")
    stamp = ""
    rows = []
    for line in lines[1:]:
        if line.startswith("#"):
            if line.startswith("# Updated"):
                stamp = line[len("# Updated") :].strip()
            continue
        values = [value.strip() for value in line.split("\t")]
        if len(values) != len(header):
            raise ValueError(f"Row with {len(values)} fields, header has {len(header)}")
        rows.append(dict(zip(header, values, strict=True)))
    return rows, stamp


def vague_day(text: str) -> dt.date:
    """Day of a GCAT vague date such as '2020 Oct  1 1300?'."""
    return dt.datetime.strptime(" ".join(text.replace("?", "").split()[:3]), "%Y %b %d").date()


@dataclass(frozen=True)
class Satellite:
    name: str
    generation: str
    launch: dt.date
    reentry: dt.date | None
    end_code: str
    uncertain_date: bool

    def follow(self, cutoff: dt.date) -> tuple[int, int]:
        """(days from launch, reentered) as the history stood at the end of the cutoff day."""
        if self.reentry is not None and self.reentry <= cutoff:
            return (self.reentry - self.launch).days, 1
        return (cutoff - self.launch).days, 0


def generation(row: Mapping[str, str]) -> str:
    """Satellite version from the pre-launch name and the bus."""
    plname, bus = row["PLName"], row["Bus"]
    if plname.startswith("Starlink V0.9"):
        return "v0.9"
    if plname.startswith("Starlink V1.0"):
        return "v1.0"
    if plname.startswith("Starlink TSP"):
        return "TSP"
    if bus == "Starlink":
        return "v1.5"
    if bus.startswith("Starlink V2M"):
        return bus.removeprefix("Starlink ")
    raise ValueError(f"Unknown Starlink version: {plname!r}, bus {bus!r}")


def starlink(rows: Sequence[Mapping[str, str]]) -> tuple[list[Satellite], dict[str, int]]:
    """Starlink payloads launched up to LAST_LAUNCH, with counts of what was left out."""
    kept: list[Satellite] = []
    left_out: Counter[str] = Counter()
    for row in rows:
        if not (row["Name"].startswith("Starlink") and row["Type"].startswith("P")):
            continue
        launch = vague_day(row["LDate"])
        if launch > LAST_LAUNCH:
            left_out["launched_after_2026_06_30"] += 1
            continue
        if launch < FIRST_LAUNCH:
            raise ValueError(f"{row['Name']}: launched before the first Starlink launch")
        status = row["Status"]
        if status == "R":
            reentry: dt.date | None = vague_day(row["DDate"])
        elif status == "O" and row["DDate"] == "-":
            reentry = None
        else:
            raise ValueError(f"{row['Name']}: status {status!r} with end date {row['DDate']!r}")
        if reentry is not None and (reentry <= launch or reentry > CENSOR):
            raise ValueError(f"{row['Name']}: reentry {reentry} outside follow-up")
        kept.append(
            Satellite(
                name=row["Name"],
                generation=generation(row),
                launch=launch,
                reentry=reentry,
                end_code=row["Type"][7] if len(row["Type"]) > 7 else "-",
                uncertain_date=reentry is not None and "?" in row["DDate"],
            )
        )
    return kept, dict(left_out)


Data = dict[tuple[int, int, int], int]  # (days, reentered, group index) -> satellites


def tabulate(
    satellites: Sequence[Satellite], cutoff: dt.date, groups: Sequence[str] | None = None
) -> Data:
    table: Counter[tuple[int, int, int]] = Counter()
    for sat in satellites:
        group = 0 if groups is None else groups.index(sat.generation)
        days, event = sat.follow(cutoff)
        table[(days, event, group)] += 1
    return dict(table)


# ---------------------------------------------------------------- special functions


def log_incomplete_gamma(a: float, x: float) -> tuple[float, float]:
    """log P(a, x) and log Q(a, x), the regularised lower and upper incomplete gamma."""
    if x <= 0:
        return -math.inf, 0.0
    lead = a * math.log(x) - x - math.lgamma(a)
    if x < a + 1:
        term = total = 1.0 / a
        n = a
        for _ in range(200_000):
            n += 1
            term *= x / n
            total += term
            if term < total * 1e-16:
                break
        log_p = lead + math.log(total)
        p = math.exp(log_p)
        return log_p, (math.log1p(-p) if p < 1 else -math.inf)
    tiny = 1e-300
    b = x + 1 - a
    c = 1 / tiny
    d = 1 / b
    h = d
    for i in range(1, 200_000):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = tiny if abs(d) < tiny else d
        c = b + an / c
        c = tiny if abs(c) < tiny else c
        d = 1 / d
        h *= d * c
        if abs(d * c - 1) < 1e-16:
            break
    log_q = lead + math.log(h)
    q = math.exp(log_q)
    return (math.log1p(-q) if q < 1 else -math.inf), log_q


def log_normal_sf(z: float) -> float:
    if z < 8:
        return math.log(0.5 * math.erfc(z / math.sqrt(2)))
    return -0.5 * z * z - math.log(z * math.sqrt(2 * math.pi)) + math.log1p(-1 / (z * z))


def log1pexp(w: float) -> float:
    return w + math.log1p(math.exp(-w)) if w > 0 else math.log1p(math.exp(w))


# ---------------------------------------------------------------- families


def log_terms(family: str, theta: Sequence[float], loc: float, days: int) -> tuple[float, float]:
    """(log density per day, log survival) at a time in days.

    AFT families: log T = loc + sigma W, with sigma = exp(theta[0]) and, for the
    generalised gamma, Q = theta[1] (Prentice's parametrisation, Q = 0 is the
    log-normal). Exponential: sigma = 1. Gompertz (not AFT): hazard per year
    exp(loc) * exp(a * years), with a = theta[0].
    """
    lt = math.log(days)
    if family == "gompertz":
        a, b, years = theta[0], math.exp(loc), days / YEAR
        cum = b * years if abs(a) < 1e-10 else b / a * math.expm1(a * years)
        return math.log(b) + a * years - cum - math.log(YEAR), -cum
    sigma = 1.0 if family == "exponential" else math.exp(theta[0])
    w = (lt - loc) / sigma
    base = -math.log(sigma) - lt
    if family in ("exponential", "weibull"):
        ew = math.exp(w)
        return w - ew + base, -ew
    if family == "lognormal":
        return -0.5 * w * w - 0.5 * math.log(2 * math.pi) + base, log_normal_sf(w)
    if family == "loglogistic":
        softplus = log1pexp(w)
        return w - 2 * softplus + base, -softplus
    if family == "gengamma":
        q = theta[1]
        if abs(q) < 1e-3:
            return log_terms("lognormal", theta[:1], loc, days)
        g = 1 / (q * q)
        qw = q * w
        u = g * math.exp(qw)
        log_f = math.log(abs(q)) + g * math.log(g) - math.lgamma(g) + g * (qw - math.exp(qw)) + base
        log_p, log_q = log_incomplete_gamma(g, u)
        return log_f, (log_q if q > 0 else log_p)
    raise ValueError(family)


def shape_count(family: str) -> int:
    return {"exponential": 0, "gengamma": 2}.get(family, 1)


def loglik(family: str, params: Sequence[float], data: Data, n_groups: int) -> float:
    """Censored log-likelihood. params: n_groups location coefficients (intercept,
    then one per further group) followed by the family's shape parameters."""
    locs = [params[0]] + [params[0] + params[g] for g in range(1, n_groups)]
    theta = params[n_groups:]
    total = 0.0
    for (days, event, group), count in data.items():
        log_f, log_s = log_terms(family, theta, locs[group], days)
        total += count * (log_f if event else log_s)
    return total


# ---------------------------------------------------------------- optimisation


def nelder_mead(
    fun: Callable[[list[float]], float], start: Sequence[float], step: float, iters: int = 5000
) -> tuple[list[float], float]:
    n = len(start)
    points = [list(start)] + [
        [start[j] + (step if i == j else 0.0) for j in range(n)] for i in range(n)
    ]
    values = [fun(p) for p in points]
    for _ in range(iters):
        order = sorted(range(n + 1), key=lambda i: values[i])
        points = [points[i] for i in order]
        values = [values[i] for i in order]
        if values[-1] - values[0] < 1e-11 * (1 + abs(values[0])):
            break
        centre = [sum(p[j] for p in points[:-1]) / n for j in range(n)]
        worst = points[-1]
        reflected = [2 * centre[j] - worst[j] for j in range(n)]
        fr = fun(reflected)
        if fr < values[0]:
            expanded = [3 * centre[j] - 2 * worst[j] for j in range(n)]
            fe = fun(expanded)
            points[-1], values[-1] = (expanded, fe) if fe < fr else (reflected, fr)
        elif fr < values[-2]:
            points[-1], values[-1] = reflected, fr
        else:
            contracted = [0.5 * (centre[j] + worst[j]) for j in range(n)]
            fc = fun(contracted)
            if fc < values[-1]:
                points[-1], values[-1] = contracted, fc
            else:
                for i in range(1, n + 1):
                    points[i] = [0.5 * (points[0][j] + points[i][j]) for j in range(n)]
                    values[i] = fun(points[i])
    best = min(range(n + 1), key=lambda i: values[i])
    return points[best], values[best]


def hessian(
    fun: Callable[[list[float]], float], x: Sequence[float], h: float = 1e-4
) -> list[list[float]]:
    n = len(x)
    out = [[0.0] * n for _ in range(n)]
    f0 = fun(list(x))
    for i in range(n):
        for j in range(i, n):
            if i == j:
                up = list(x)
                down = list(x)
                up[i] += h
                down[i] -= h
                value = (fun(up) - 2 * f0 + fun(down)) / (h * h)
            else:
                pp, pm, mp, mm = (list(x) for _ in range(4))
                pp[i] += h
                pp[j] += h
                pm[i] += h
                pm[j] -= h
                mp[i] -= h
                mp[j] += h
                mm[i] -= h
                mm[j] -= h
                value = (fun(pp) - fun(pm) - fun(mp) + fun(mm)) / (4 * h * h)
            out[i][j] = out[j][i] = value
    return out


def inverse(matrix: Sequence[Sequence[float]]) -> list[list[float]] | None:
    n = len(matrix)
    work = [list(row) + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(work[r][col]))
        if abs(work[pivot][col]) < 1e-14:
            return None
        work[col], work[pivot] = work[pivot], work[col]
        scale = work[col][col]
        work[col] = [v / scale for v in work[col]]
        for r in range(n):
            if r != col:
                factor = work[r][col]
                work[r] = [a - factor * b for a, b in zip(work[r], work[col], strict=True)]
    return [row[n:] for row in work]


def cholesky(matrix: Sequence[Sequence[float]]) -> list[list[float]] | None:
    n = len(matrix)
    low = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = matrix[i][j] - sum(low[i][k] * low[j][k] for k in range(j))
            if i == j:
                if s <= 0:
                    return None
                low[i][i] = math.sqrt(s)
            else:
                low[i][j] = s / low[j][j]
    return low


@dataclass(frozen=True)
class Fit:
    family: str
    params: tuple[float, ...]
    loglik: float
    covariance: tuple[tuple[float, ...], ...] | None
    n_groups: int

    @property
    def aic(self) -> float:
        return 2 * len(self.params) - 2 * self.loglik

    def survival(self, days: int, params: Sequence[float] | None = None, group: int = 0) -> float:
        p = self.params if params is None else params
        loc = p[0] + (p[group] if group else 0.0)
        return math.exp(log_terms(self.family, p[self.n_groups :], loc, days)[1])

    def hazard_per_year(self, days: int) -> float:
        log_f, log_s = log_terms(self.family, self.params[self.n_groups :], self.params[0], days)
        return math.exp(log_f - log_s) * YEAR


def starts(family: str, data: Data, n_groups: int) -> list[list[float]]:
    events = sum(c for (_, e, _), c in data.items() if e)
    exposure = sum(c * t for (t, _, _), c in data.items())
    rate = max(events, 1) / exposure
    zeros = [0.0] * (n_groups - 1)
    mu = -math.log(rate)
    if family == "exponential":
        return [[mu, *zeros]]
    if family == "gompertz":
        lb = math.log(rate * YEAR)
        return [[lb, *zeros, 0.0], [lb - 1, *zeros, 0.5], [lb + 1, *zeros, -0.5]]
    base = [[mu, *zeros, 0.0], [mu + 1, *zeros, 0.5], [mu - 1, *zeros, -0.5]]
    if family == "gengamma":
        return [[*b, q] for b in base for q in (0.5, -0.5, 1.5)]
    return base


def fit(family: str, data: Data, n_groups: int = 1) -> Fit:
    def negative(p: list[float]) -> float:
        try:
            value = -loglik(family, p, data, n_groups)
        except (ValueError, OverflowError, ZeroDivisionError):
            return math.inf
        return value if math.isfinite(value) else math.inf

    best: tuple[list[float], float] | None = None
    for start in starts(family, data, n_groups):
        x, value = nelder_mead(negative, start, 0.5)
        for step in (0.2, 0.05, 0.01):
            x, value = nelder_mead(negative, x, step)
        if best is None or value < best[1]:
            best = (x, value)
    assert best is not None
    x, value = best
    for _ in range(20):  # Newton polish with a numerical gradient and Hessian
        h = 1e-5
        grad = []
        for i in range(len(x)):
            up = list(x)
            down = list(x)
            up[i] += h
            down[i] -= h
            grad.append((negative(up) - negative(down)) / (2 * h))
        inv = inverse(hessian(negative, x))
        if inv is None:
            break
        newton = [-sum(inv[i][j] * grad[j] for j in range(len(x))) for i in range(len(x))]
        moved = False
        for scale in (1.0, 0.5, 0.25, 0.125):
            trial = [a + scale * b for a, b in zip(x, newton, strict=True)]
            trial_value = negative(trial)
            if trial_value < value - 1e-12:
                x, value, moved = trial, trial_value, True
                break
        if not moved or max(abs(s) for s in newton) < 1e-9:
            break
    information = hessian(negative, x)
    covariance = inverse(information)
    if covariance is not None and any(covariance[i][i] <= 0 for i in range(len(x))):
        covariance = None
    return Fit(
        family=family,
        params=tuple(x),
        loglik=-value,
        covariance=None if covariance is None else tuple(tuple(r) for r in covariance),
        n_groups=n_groups,
    )


def predicted_share(model: Fit, days: int, rng: random.Random) -> dict[str, Any]:
    """Share reentered by a time, with a 95% interval from parameter draws.

    The draws come from the normal approximation to the estimates. Where it is
    poor (an interval that does not contain the estimate, or no usable
    covariance), no interval is reported and the reason is recorded.
    """
    share = 1 - model.survival(days)
    low: float | None = None
    high: float | None = None
    root = None if model.covariance is None else cholesky(model.covariance)
    if root is not None:
        draws = []
        n = len(model.params)
        for _ in range(DRAWS):
            z = [rng.gauss(0, 1) for _ in range(n)]
            p = [model.params[i] + sum(root[i][k] * z[k] for k in range(i + 1)) for i in range(n)]
            try:
                draws.append(1 - model.survival(days, p))
            except (ValueError, OverflowError, ZeroDivisionError):
                continue
        draws.sort()
        if len(draws) >= 0.99 * DRAWS:
            low, high = draws[int(0.025 * len(draws))], draws[int(0.975 * len(draws)) - 1]
    note = None
    if low is None or high is None:
        note = "no usable covariance"
    elif not low <= share <= high:
        low = high = None
        note = "normal approximation unusable: interval excludes the estimate"
    return {"share": share, "low": low, "high": high, "interval_note": note}


# ---------------------------------------------------------------- nonparametric


def kaplan_meier(data: Data, group: int = 0) -> list[tuple[int, float, int]]:
    """(day, survival after the day, at risk before it) at each reentry day."""
    rows = {(t, e): c for (t, e, g), c in data.items() if g == group}
    at_risk = sum(rows.values())
    s = 1.0
    out = []
    for t in sorted({t for t, _ in rows}):
        d = rows.get((t, 1), 0)
        if d:
            s *= 1 - d / at_risk
            out.append((t, s, at_risk))
        at_risk -= d + rows.get((t, 0), 0)
    return out


def km_at(curve: Sequence[tuple[int, float, int]], days: int) -> float:
    value = 1.0
    for t, s, _ in curve:
        if t > days:
            break
        value = s
    return value


def km_quantile(curve: Sequence[tuple[int, float, int]], share: float) -> int | None:
    """First day by which the given share has reentered."""
    for t, s, _ in curve:
        if 1 - s >= share:
            return t
    return None


def life_table(data: Data) -> list[dict[str, float]]:
    """Reentries per 1,000 satellite-years by half-year of age."""
    exposure = [0.0] * BANDS
    events = [0] * BANDS
    for (days, event, _), count in data.items():
        for band in range(BANDS):
            lo, hi = band * BAND_DAYS, (band + 1) * BAND_DAYS
            if days <= lo:
                break
            exposure[band] += count * (min(days, hi) - lo)
            if event and days <= hi:
                events[band] += count
    return [
        {
            "band": band,
            "from_years": band / 2,
            "satellite_years": exposure[band] / YEAR,
            "reentries": events[band],
            "rate_per_1000": 1000 * events[band] / (exposure[band] / YEAR),
        }
        for band in range(BANDS)
        if exposure[band] > 0
    ]


# ---------------------------------------------------------------- analysis


def family_summary(model: Fit, rng: random.Random, best_aic: float) -> dict[str, Any]:
    out: dict[str, Any] = {
        "params": list(model.params),
        "loglik": model.loglik,
        "aic": model.aic,
        "delta_aic": model.aic - best_aic,
        "predicted": {name: predicted_share(model, days, rng) for name, days in HORIZONS.items()},
    }
    if model.family in ("weibull", "loglogistic", "lognormal", "gengamma"):
        out["sigma"] = math.exp(model.params[1])
    if model.family == "weibull":
        out["weibull_shape"] = 1 / math.exp(model.params[1])
    if model.family == "gengamma":
        out["q"] = model.params[2]
    if model.family == "gompertz":
        out["gompertz_a_per_year"] = model.params[1]
        out["gompertz_yearly_hazard_factor"] = math.exp(model.params[1])
    return out


def by_calendar_year(satellites: Sequence[Satellite]) -> dict[str, dict[str, float]]:
    """Reentries and satellite-years in orbit by calendar year, to the censoring date."""
    exposure: dict[int, float] = defaultdict(float)
    events: Counter[int] = Counter()
    for sat in satellites:
        end = sat.reentry if sat.reentry is not None else CENSOR
        for year in range(sat.launch.year, end.year + 1):
            start = max(sat.launch, dt.date(year, 1, 1))
            stop = min(end, dt.date(year, 12, 31))
            exposure[year] += (stop - start).days
        if sat.reentry is not None:
            events[sat.reentry.year] += 1
    return {
        str(year): {
            "reentries": events[year],
            "satellite_years": exposure[year] / YEAR,
            "rate_per_1000": 1000 * events[year] / (exposure[year] / YEAR),
        }
        for year in sorted(exposure)
        if exposure[year] > 0
    }


def backtest(v1: Sequence[Satellite], rng: random.Random) -> dict[str, Any]:
    full = tabulate(v1, CENSOR)
    curve = kaplan_meier(full)
    observed = {
        name: {
            "share": 1 - km_at(curve, days),
            "at_risk": next((n for t, _, n in curve if t > days), 0),
        }
        for name, days in HORIZONS.items()
        if days <= max(t for t, _, _ in full)
    }
    observed["5y"]["reentered"] = sum(
        1 for s in v1 if s.reentry is not None and (s.reentry - s.launch).days <= HORIZONS["5y"]
    )
    observed["5y"]["satellites"] = len(v1)
    observed["5y"]["min_follow_up_days"] = min((CENSOR - s.launch).days for s in v1)
    runs = []
    for cutoff in (*CUTOFFS, CENSOR):
        data = tabulate(v1, cutoff)
        models = {family: fit(family, data) for family in FAMILY_NAMES}
        best = min(m.aic for m in models.values())
        runs.append(
            {
                "cutoff": cutoff.isoformat(),
                "reentries": sum(c for (_, e, _), c in data.items() if e),
                "max_follow_up_days": max(t for t, _, _ in data),
                "min_follow_up_days": min(t for t, _, _ in data),
                "km_at_max_follow_up": 1 - kaplan_meier(data)[-1][1],
                "km_share_5y": (
                    1 - km_at(kaplan_meier(data), HORIZONS["5y"])
                    if max(t for t, _, _ in data) >= HORIZONS["5y"]
                    else None
                ),
                "km_at_risk_5y": sum(c for (t, _, _), c in data.items() if t > HORIZONS["5y"]),
                "best_aic": min(models, key=lambda f: models[f].aic),
                "families": {f: family_summary(m, rng, best) for f, m in models.items()},
                "survival_curves": {
                    f: [round(m.survival(t), 6) for t in CURVE_DAYS] for f, m in models.items()
                },
                "hazard_per_1000_at_years": {
                    f: {str(y): 1000 * m.hazard_per_year(round(y * YEAR)) for y in range(1, 8)}
                    for f, m in models.items()
                },
                "hazard_per_1000": {
                    f: [round(1000 * m.hazard_per_year(t), 3) for t in HAZARD_DAYS]
                    for f, m in models.items()
                },
            }
        )
    return {
        "satellites": len(v1),
        "launch_first": min(s.launch for s in v1).isoformat(),
        "launch_last": max(s.launch for s in v1).isoformat(),
        "reentered": sum(1 for s in v1 if s.reentry is not None),
        "observed": observed,
        "observed_share_by_year": {str(y): 1 - km_at(curve, round(y * YEAR)) for y in SHARE_YEARS},
        "km_curve": [[t, round(s, 6), n] for t, s, n in curve],
        "life_table": life_table(full),
        "by_calendar_year": by_calendar_year(v1),
        "runs": runs,
    }


def aft(satellites: Sequence[Satellite]) -> dict[str, Any]:
    chosen = [s for s in satellites if s.generation in AFT_GENERATIONS]
    data = tabulate(chosen, CENSOR, AFT_GENERATIONS)
    groups = len(AFT_GENERATIONS)
    models: dict[str, dict[str, Any]] = {}
    for family in AFT_FAMILIES:
        model = fit(family, data, groups)
        ratios = {}
        for g in range(1, groups):
            coef = model.params[g]
            se = math.sqrt(model.covariance[g][g]) if model.covariance else None
            ratios[AFT_GENERATIONS[g]] = {
                "time_ratio": math.exp(coef),
                "low": None if se is None else math.exp(coef - Z * se),
                "high": None if se is None else math.exp(coef + Z * se),
            }
        separate = {}
        for g, name in enumerate(AFT_GENERATIONS):
            own = {(t, e, 0): c for (t, e, gg), c in data.items() if gg == g}
            separate[name] = math.exp(fit(family, own).params[1])
        models[family] = {
            "aic": model.aic,
            "sigma": math.exp(model.params[groups]),
            "time_ratios": ratios,
            "sigma_separate_fits": separate,
        }
    curves = {name: kaplan_meier(data, g) for g, name in enumerate(AFT_GENERATIONS)}
    quantiles = {
        name: {str(q): km_quantile(curves[name], q) for q in QUANTILES} for name in AFT_GENERATIONS
    }
    empirical: dict[str, dict[str, float | None]] = {}
    for name in AFT_GENERATIONS[1:]:
        empirical[name] = {}
        for q in QUANTILES:
            base, other = quantiles["v1.0"][str(q)], quantiles[name][str(q)]
            empirical[name][str(q)] = None if base is None or other is None else other / base
    return {
        "generations": {
            name: {
                "satellites": sum(1 for s in chosen if s.generation == name),
                "reentered": sum(1 for s in chosen if s.generation == name and s.reentry),
                "max_follow_up_days": max(
                    (CENSOR - s.launch).days for s in chosen if s.generation == name
                ),
            }
            for name in AFT_GENERATIONS
        },
        "models": models,
        "best_aic": min(models, key=lambda f: models[f]["aic"]),
        "km_quantile_days": quantiles,
        "km_quantile_ratios": empirical,
    }


def fleet(satellites: Sequence[Satellite], left_out: Mapping[str, int]) -> dict[str, Any]:
    by_generation: dict[str, Any] = {}
    for name in GENERATIONS:
        group = [s for s in satellites if s.generation == name]
        if not group:
            continue
        data = tabulate(group, CENSOR)
        curve = kaplan_meier(data)
        gone = [s for s in group if s.reentry is not None]
        by_generation[name] = {
            "satellites": len(group),
            "reentered": len(gone),
            "launch_first": min(s.launch for s in group).isoformat(),
            "launch_last": max(s.launch for s in group).isoformat(),
            "end_codes_reentered": dict(Counter(s.end_code for s in gone).most_common()),
            "end_codes_in_orbit": dict(
                Counter(s.end_code for s in group if s.reentry is None).most_common()
            ),
            "share_reentered_by_year": {
                str(y): 1 - km_at(curve, round(y * YEAR))
                for y in SHARE_YEARS
                if y * YEAR <= max(t for t, _, _ in data)
            },
            "km_curve": [[t, round(s, 6), n] for t, s, n in curve],
            "max_follow_up_days": max(t for t, _, _ in data),
        }
    reentries_by_year: dict[str, dict[str, int]] = defaultdict(dict)
    for (year, code), count in sorted(
        Counter((s.reentry.year, s.end_code) for s in satellites if s.reentry is not None).items()
    ):
        reentries_by_year[str(year)][code] = count
    gone = [s for s in satellites if s.reentry is not None]
    return {
        "satellites": len(satellites),
        "reentered": len(gone),
        "uncertain_reentry_dates": sum(s.uncertain_date for s in gone),
        "end_codes_reentered": dict(Counter(s.end_code for s in gone).most_common()),
        "left_out": dict(left_out),
        "by_generation": by_generation,
        "reentries_by_year": dict(reentries_by_year),
        "reentries_by_year_total": {
            year: sum(codes.values()) for year, codes in reentries_by_year.items()
        },
        "min_days_to_reentry": min((s.reentry - s.launch).days for s in gone if s.reentry),
    }


def analyse(rows: Sequence[Mapping[str, str]], stamps: Sequence[str]) -> dict[str, Any]:
    satellites, left_out = starlink(rows)
    rng = random.Random(SEED)
    v1 = [s for s in satellites if s.generation == "v1.0"]
    return {
        "data": {
            "catalogue_stamps": list(stamps),
            "censor_date": CENSOR.isoformat(),
            "last_launch": LAST_LAUNCH.isoformat(),
            "cutoffs": [c.isoformat() for c in CUTOFFS],
        },
        "fleet": fleet(satellites, left_out),
        "backtest": backtest(v1, rng),
        "aft": aft(satellites),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    inputs = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
    rows: list[dict[str, str]] = []
    stamps = []
    for entry in inputs["files"].values():
        path = verified(args.registry, entry)
        file_rows, stamp = read_catalogue(path.read_text(encoding="utf-8"))
        rows.extend(file_rows)
        stamps.append(stamp)
    results = analyse(rows, stamps)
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
