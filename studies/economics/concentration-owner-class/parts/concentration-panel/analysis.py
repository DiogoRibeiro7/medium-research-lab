"""Market concentration and the owners of their own work in EU industries, 2008-2019.

Reads the nine eu-business-size-owners Silver tables (Eurostat business and labour force
statistics, population and the ECB structural financial indicators) that the runner resolved
offline through the platform SDK, pinned by catalogue and Parquet SHA-256 in article-data.json,
builds a member state x NACE section x year panel of large-firm employment shares and owner
counts, and applies the design recorded in the study README: description, fixed effects of
increasing strictness, long differences, a leave-one-out shift-share instrument, lead placebos,
a change of denominator, a replication on the post-2021 statistics, a division-level check and a
descriptive banking section. Everything is associational.
Only the standard library is used for the numerics; Matplotlib is imported for figures.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from importlib import import_module
from pathlib import Path
from random import Random
from statistics import fmean, median
from typing import Any, cast

# ---------------------------------------------------------------------------
# Inputs


TableRow = Mapping[str, Any]


def read_inputs(report_path: Path) -> tuple[dict[str, list[TableRow]], dict[str, Any]]:
    """Read every pinned table from the runner's verified offline report.

    The runner resolves the article-data contract through the platform SDK, which verifies the
    catalogue and Parquet SHA-256 of each table before this script starts. Only the selected
    columns are read. The returned provenance holds public identifiers only.
    """
    report = json.loads(report_path.read_text(encoding="utf-8"))
    datasets = cast(Mapping[str, Mapping[str, Any]], report["datasets"])
    parquet = import_module("pyarrow.parquet")
    tables: dict[str, list[TableRow]] = {}
    provenance: dict[str, Any] = {"contract_sha256": report["contract_sha256"]}
    for alias in sorted(datasets):
        entry = datasets[alias]
        columns = list(entry["selected_columns"])
        tables[alias] = parquet.read_table(entry["path"], columns=columns).to_pylist()
        provenance[alias] = {
            key: entry[key] for key in ("dataset_id", "catalog_sha256", "parquet_sha256")
        }
    return tables, provenance


def observations(rows: Iterable[TableRow]) -> Iterable[TableRow]:
    """Yield the rows that carry a value, as the provider's JSON-stat value map does."""
    return (row for row in rows if row["value"] is not None)


def flag(row: TableRow) -> str:
    """The Eurostat status flag of a row, or '' when it has none."""
    return str(row.get("status") or "")


Key = tuple[str, str, int]  # (country, activity, year)


@dataclass(slots=True)
class Inputs:
    """Values read from the snapshots, keyed by (country, activity, year)."""

    emp_total: dict[Key, float] = field(default_factory=dict)  # persons employed, all size classes
    emp_large: dict[Key, float] = field(default_factory=dict)  # persons employed, 250 or more
    tur_total: dict[Key, float] = field(default_factory=dict)
    tur_large: dict[Key, float] = field(default_factory=dict)
    micro: dict[Key, float] = field(
        default_factory=dict
    )  # enterprises with 0 to 9 persons employed
    sbs_break: set[Key] = field(default_factory=set)  # a break flag on a large-share input
    new_emp_total: dict[Key, float] = field(default_factory=dict)
    new_emp_large: dict[Key, float] = field(default_factory=dict)
    new_micro: dict[Key, float] = field(default_factory=dict)
    self_all: dict[Key, float] = field(default_factory=dict)  # LFS, thousands
    self_employers: dict[Key, float] = field(default_factory=dict)
    self_solo: dict[Key, float] = field(default_factory=dict)
    lfs_emp: dict[Key, float] = field(default_factory=dict)
    lfs_unreliable: set[Key] = field(default_factory=set)
    population: dict[tuple[str, int], float] = field(default_factory=dict)  # aged 15 to 64
    cr5: dict[tuple[str, int], float] = field(default_factory=dict)
    hhi: dict[tuple[str, int], float] = field(default_factory=dict)


ECB_TO_EUROSTAT = {"GR": "EL"}


def load_inputs(tables: Mapping[str, Sequence[TableRow]], config: Mapping[str, Any]) -> Inputs:
    """Collect the values the panel uses, keyed by (country, activity, year).

    A row enters only when its value is present. Eurostat status flags come from the status
    column ('b' marks a break in series, 'u' low reliability).
    """
    countries = set(config["countries"])
    data = Inputs()

    # Structural business statistics by size class, 2008-2020.
    for name in cast(Mapping[str, str], config["old_sbs_tables"]):
        micro_parts: dict[Key, dict[str, float]] = defaultdict(dict)
        for row in observations(tables[name]):
            if row["geo"] not in countries:
                continue
            key = (row["geo"], row["nace_r2"], int(row["time"]))
            indic, size, value = row["indic_sb"], row["size_emp"], row["value"]
            if indic == "V16110" and size == "TOTAL":
                data.emp_total[key] = value
            elif indic == "V16110" and size == "GE250":
                data.emp_large[key] = value
            elif indic == "V12110" and size == "TOTAL":
                data.tur_total[key] = value
            elif indic == "V12110" and size == "GE250":
                data.tur_large[key] = value
            elif indic == "V11110" and size in ("0-9", "0_1", "2-9"):
                micro_parts[key][size] = value
            if indic == "V16110" and size in ("TOTAL", "GE250") and "b" in flag(row):
                data.sbs_break.add(key)
        for key, parts in micro_parts.items():
            if "0-9" in parts:
                data.micro[key] = parts["0-9"]
            elif "0_1" in parts and "2-9" in parts:
                data.micro[key] = parts["0_1"] + parts["2-9"]

    # Structural business statistics from 2021 (European business statistics regulation).
    for row in observations(tables["sbs_sc_ovw"]):
        if row["geo"] not in countries:
            continue
        key = (row["geo"], row["nace_r2"], int(row["time"]))
        indic, size = row["indic_sbs"], row["size_emp"]
        if indic == "EMP_NR" and size == "TOTAL":
            data.new_emp_total[key] = row["value"]
        elif indic == "EMP_NR" and size == "GE250":
            data.new_emp_large[key] = row["value"]
        elif indic == "ENT_NR" and size == "0-9":
            data.new_micro[key] = row["value"]

    # Labour Force Survey.
    for row in observations(tables["lfsa_esgan2"]):
        if row["geo"] not in countries:
            continue
        key = (row["geo"], row["nace_r2"], int(row["time"]))
        target = {"SELF": data.self_all, "SELF_S": data.self_employers, "SELF_NS": data.self_solo}
        target[row["wstatus"]][key] = row["value"]
        if row["wstatus"] == "SELF" and "u" in flag(row):
            data.lfs_unreliable.add(key)
    for row in observations(tables["lfsa_egan2"]):
        if row["geo"] in countries:
            data.lfs_emp[(row["geo"], row["nace_r2"], int(row["time"]))] = row["value"]
    for row in observations(tables["demo_pjanbroad"]):
        if row["geo"] in countries:
            data.population[(row["geo"], int(row["time"]))] = row["value"]

    # ECB banking concentration, counterpart area A1 for the whole period.
    for record in tables["ecb_ssi_concentration"]:
        if record["COUNT_AREA"] != "A1" or record["OBS_VALUE"] is None:
            continue
        area = str(record["REF_AREA"])
        geo = ECB_TO_EUROSTAT.get(area, area)
        if geo not in countries:
            continue
        target_map = {"S10": data.cr5, "H10": data.hhi}.get(record["SSI_INDICATOR"])
        if target_map is not None:
            target_map[(geo, int(record["TIME_PERIOD"]))] = float(record["OBS_VALUE"])
    return data


# ---------------------------------------------------------------------------
# Panel


@dataclass(frozen=True, slots=True)
class Obs:
    """One country x activity x year cell with every variable the tests use (None when missing)."""

    country: str
    activity: str
    year: int
    large_share: float | None
    large_turnover_share: float | None
    owners_density: float | None
    employers_density: float | None
    solo_density: float | None
    owners_share: float | None
    micro_density: float | None
    lfs_unreliable: bool
    sbs_break: bool
    employment_density: float | None  # LFS employment in the cell per 1,000 people aged 15 to 64


def _ratio(num: float | None, den: float | None, scale: float) -> float | None:
    if num is None or den is None or den <= 0:
        return None
    return scale * num / den


def section_panel(
    data: Inputs, config: Mapping[str, Any], years: Iterable[int], new: bool = False
) -> list[Obs]:
    """Section-level panel. `new` uses the post-2021 business statistics."""
    out: list[Obs] = []
    for country in config["countries"]:
        for section in config["sections"]:
            for year in years:
                key = (country, section, year)
                pop = data.population.get((country, year))
                if new:
                    large = _ratio(data.new_emp_large.get(key), data.new_emp_total.get(key), 100.0)
                    turnover = None
                    micro = _ratio(data.new_micro.get(key), pop, 1000.0)
                else:
                    large = _ratio(data.emp_large.get(key), data.emp_total.get(key), 100.0)
                    turnover = _ratio(data.tur_large.get(key), data.tur_total.get(key), 100.0)
                    micro = _ratio(data.micro.get(key), pop, 1000.0)
                owners = data.self_all.get(key)
                out.append(
                    Obs(
                        country=country,
                        activity=section,
                        year=year,
                        large_share=large,
                        large_turnover_share=turnover,
                        owners_density=_ratio(owners, pop, 1e6),
                        employers_density=_ratio(data.self_employers.get(key), pop, 1e6),
                        solo_density=_ratio(data.self_solo.get(key), pop, 1e6),
                        owners_share=_ratio(owners, data.lfs_emp.get(key), 100.0),
                        micro_density=micro,
                        lfs_unreliable=key in data.lfs_unreliable,
                        sbs_break=key in data.sbs_break,
                        employment_density=_ratio(data.lfs_emp.get(key), pop, 1e6),
                    )
                )
    return out


def division_panel(data: Inputs, config: Mapping[str, Any], years: Iterable[int]) -> list[Obs]:
    """Division-level panel from the business statistics only (large share and micro density)."""
    sections = set(config["sections"])
    divisions = sorted(
        {a for (_, a, _) in data.emp_total if len(a) == 3 and a[0] in sections and a[1:].isdigit()}
    )
    out: list[Obs] = []
    for country in config["countries"]:
        for division in divisions:
            for year in years:
                key = (country, division, year)
                pop = data.population.get((country, year))
                out.append(
                    Obs(
                        country=country,
                        activity=division,
                        year=year,
                        large_share=_ratio(data.emp_large.get(key), data.emp_total.get(key), 100.0),
                        large_turnover_share=_ratio(
                            data.tur_large.get(key), data.tur_total.get(key), 100.0
                        ),
                        owners_density=None,
                        employers_density=None,
                        solo_density=None,
                        owners_share=None,
                        micro_density=_ratio(data.micro.get(key), pop, 1000.0),
                        lfs_unreliable=False,
                        sbs_break=key in data.sbs_break,
                        employment_density=None,
                    )
                )
    return out


# ---------------------------------------------------------------------------
# Linear algebra and estimators (standard library only)


def demean(
    values: Sequence[float], groups: Sequence[Sequence[Any]], tol: float = 1e-11
) -> list[float]:
    """Project out any number of fixed-effect dimensions by alternating projections."""
    v = list(values)
    if not groups:
        return v
    n = len(v)
    index: list[tuple[list[int], int]] = []
    for g in groups:
        codes: dict[Any, int] = {}
        ids = [codes.setdefault(level, len(codes)) for level in g]
        index.append((ids, len(codes)))
    for _ in range(10_000):
        change = 0.0
        for ids, k in index:
            sums = [0.0] * k
            counts = [0] * k
            for i in range(n):
                sums[ids[i]] += v[i]
                counts[ids[i]] += 1
            means = [s / c for s, c in zip(sums, counts, strict=True)]
            for i in range(n):
                m = means[ids[i]]
                v[i] -= m
                change = max(change, abs(m))
        if change < tol:
            return v
    raise RuntimeError("fixed-effect projection did not converge")


def solve(a: list[list[float]], b: list[float]) -> list[float]:
    """Solve a small dense linear system by Gaussian elimination with partial pivoting."""
    n = len(b)
    m = [[*row, b[i]] for i, row in enumerate(a)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[pivot][col]) < 1e-14:
            raise ValueError("singular system")
        m[col], m[pivot] = m[pivot], m[col]
        for r in range(n):
            if r != col:
                f = m[r][col] / m[col][col]
                for c in range(col, n + 1):
                    m[r][c] -= f * m[col][c]
    return [m[i][n] / m[i][i] for i in range(n)]


def residualise(y: Sequence[float], xs: Sequence[Sequence[float]]) -> list[float]:
    """Residuals of y on the columns xs (no intercept: inputs are already demeaned)."""
    if not xs:
        return list(y)
    k = len(xs)
    xtx = [
        [sum(a * b for a, b in zip(xs[i], xs[j], strict=True)) for j in range(k)] for i in range(k)
    ]
    xty = [sum(a * b for a, b in zip(xs[i], y, strict=True)) for i in range(k)]
    coef = solve(xtx, xty)
    return [yi - sum(c * x[i] for c, x in zip(coef, xs, strict=True)) for i, yi in enumerate(y)]


def _betacf(a: float, b: float, x: float) -> float:
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1.0 + aa / c if abs(1.0 + aa / c) > 1e-300 else 1e-300
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1.0 + aa / c if abs(1.0 + aa / c) > 1e-300 else 1e-300
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return h


def t_cdf(t: float, df: float) -> float:
    """Student t cumulative distribution through the regularised incomplete beta function."""
    if t == 0.0:
        return 0.5
    x = df / (df + t * t)
    a, b = df / 2.0, 0.5
    lbeta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    front = math.exp(a * math.log(x) + b * math.log1p(-x) - lbeta)
    ib = (
        front * _betacf(a, b, x) / a
        if x < (a + 1.0) / (a + b + 2.0)
        else 1.0 - front * _betacf(b, a, 1.0 - x) / b
    )
    return 1.0 - 0.5 * ib if t >= 0 else 0.5 * ib


def t_quantile(p: float, df: float) -> float:
    lo, hi = -50.0, 50.0
    for _ in range(200):
        mid = (lo + hi) / 2.0
        if t_cdf(mid, df) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


WEBB = (-math.sqrt(1.5), -1.0, -math.sqrt(0.5), math.sqrt(0.5), 1.0, math.sqrt(1.5))


@dataclass(frozen=True, slots=True)
class Estimate:
    """A slope with country-clustered inference."""

    coef: float
    se: float
    t: float
    ci_low: float
    ci_high: float
    p_cluster: float
    p_wild: float | None
    n: int
    clusters: int
    mean_y: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "coef": self.coef,
            "se": self.se,
            "t": self.t,
            "ci_low": self.ci_low,
            "ci_high": self.ci_high,
            "p_cluster": self.p_cluster,
            "p_wild": self.p_wild,
            "n": self.n,
            "clusters": self.clusters,
            "mean_y": self.mean_y,
        }


def _cluster_slope(
    x: Sequence[float],
    y: Sequence[float],
    clusters: Sequence[str],
    k: int,
    rng: Random | None,
    reps: int,
) -> tuple[float, float, float | None, int]:
    """Slope of y on x (both residualised), CR1 cluster SE and the wild cluster bootstrap p-value.

    The bootstrap imposes the null (WCR): under H0 the residualised y is the restricted residual,
    so each
    replicate is y* = w_g * y within cluster g. All quantities reduce to per-cluster sums.
    """
    n = len(x)
    d = sum(v * v for v in x)
    if d <= 0:
        raise ValueError("regressor has no variation after the fixed effects")
    beta = sum(a * b for a, b in zip(x, y, strict=True)) / d
    s: dict[str, float] = defaultdict(float)  # sum x*y by cluster
    q: dict[str, float] = defaultdict(float)  # sum x*x by cluster
    u: dict[str, float] = defaultdict(float)  # sum x*e by cluster
    for xi, yi, g in zip(x, y, clusters, strict=True):
        s[g] += xi * yi
        q[g] += xi * xi
        u[g] += xi * (yi - beta * xi)
    groups = sorted(s)
    big_g = len(groups)
    factor = big_g / (big_g - 1) * (n - 1) / max(n - k, 1)
    se = math.sqrt(factor * sum(u[g] ** 2 for g in groups)) / d
    p_wild: float | None = None
    if rng is not None and reps > 0:
        t_obs = abs(beta / se)
        sg = [s[g] for g in groups]
        qg = [q[g] for g in groups]
        exceed = 0
        for _ in range(reps):
            w = [WEBB[rng.randrange(6)] for _ in groups]
            b_star = sum(wi * si for wi, si in zip(w, sg, strict=True)) / d
            var = sum((wi * si - b_star * qi) ** 2 for wi, si, qi in zip(w, sg, qg, strict=True))
            se_star = math.sqrt(factor * var) / d
            if se_star > 0 and abs(b_star / se_star) >= t_obs:
                exceed += 1
        p_wild = (exceed + 1) / (reps + 1)
    return beta, se, p_wild, big_g


def fe_regression(
    rows: Sequence[Mapping[str, Any]],
    y: str,
    regressors: Sequence[str],
    fixed_effects: Sequence[Callable[[Mapping[str, Any]], Any]],
    cluster: Callable[[Mapping[str, Any]], str],
    rng: Random | None,
    reps: int,
) -> dict[str, Estimate]:
    """Least squares of y on regressors with absorbed fixed effects; inference on every regressor.

    Rows with any missing value are dropped. Fixed-effect levels with a single observation are
    dropped
    iteratively, since they carry no within variation.
    """
    use = [
        r for r in rows if r.get(y) is not None and all(r.get(x) is not None for x in regressors)
    ]
    while True:
        drop = False
        for fe in fixed_effects:
            counts: dict[Any, int] = defaultdict(int)
            for r in use:
                counts[fe(r)] += 1
            if any(c < 2 for c in counts.values()):
                use = [r for r in use if counts[fe(r)] >= 2]
                drop = True
        if not drop:
            break
    groups = [[fe(r) for r in use] for fe in fixed_effects]
    yv = [float(r[y]) for r in use]
    xs = [[float(r[x]) for r in use] for x in regressors]
    yd = demean(yv, groups)
    xd = [demean(col, groups) for col in xs]
    cl = [cluster(r) for r in use]
    out: dict[str, Estimate] = {}
    for j, name in enumerate(regressors):
        others = [xd[i] for i in range(len(xd)) if i != j]
        xj = residualise(xd[j], others)
        yj = residualise(yd, others)
        beta, se, p_wild, big_g = _cluster_slope(xj, yj, cl, len(regressors), rng, reps)
        t = beta / se
        crit = t_quantile(0.975, big_g - 1)
        out[name] = Estimate(
            coef=beta,
            se=se,
            t=t,
            ci_low=beta - crit * se,
            ci_high=beta + crit * se,
            p_cluster=2.0 * (1.0 - t_cdf(abs(t), big_g - 1)),
            p_wild=p_wild,
            n=len(use),
            clusters=big_g,
            mean_y=fmean(float(r[y]) for r in use),
        )
    return out


def iv_long_difference(
    rows: Sequence[Mapping[str, Any]],
    y: str,
    x: str,
    z: str,
    fixed_effects: Sequence[Callable[[Mapping[str, Any]], Any]],
    cluster: Callable[[Mapping[str, Any]], str],
    rng: Random,
    reps: int,
) -> dict[str, Any]:
    """Just-identified 2SLS with absorbed effects, plus the first stage and the reduced form."""
    use = [
        r for r in rows if r.get(y) is not None and r.get(x) is not None and r.get(z) is not None
    ]
    groups = [[fe(r) for r in use] for fe in fixed_effects]
    yd = demean([float(r[y]) for r in use], groups)
    xd = demean([float(r[x]) for r in use], groups)
    zd = demean([float(r[z]) for r in use], groups)
    cl = [cluster(r) for r in use]
    beta = sum(a * b for a, b in zip(zd, yd, strict=True)) / sum(
        a * b for a, b in zip(zd, xd, strict=True)
    )
    u: dict[str, float] = defaultdict(float)
    for zi, yi, xi, g in zip(zd, yd, xd, cl, strict=True):
        u[g] += zi * (yi - beta * xi)
    big_g, n = len(u), len(use)
    zx = sum(a * b for a, b in zip(zd, xd, strict=True))
    se = math.sqrt(big_g / (big_g - 1) * (n - 1) / (n - 1) * sum(v * v for v in u.values())) / abs(
        zx
    )
    crit = t_quantile(0.975, big_g - 1)
    first_b, first_se, _, _ = _cluster_slope(zd, xd, cl, 1, None, 0)
    rf_b, rf_se, rf_p, _ = _cluster_slope(zd, yd, cl, 1, rng, reps)
    return {
        "coef": beta,
        "se": se,
        "ci_low": beta - crit * se,
        "ci_high": beta + crit * se,
        "first_stage_coef": first_b,
        "first_stage_F": (first_b / first_se) ** 2,
        "reduced_form_coef": rf_b,
        "reduced_form_se": rf_se,
        "reduced_form_p_wild": rf_p,
        "n": n,
        "clusters": big_g,
    }


# ---------------------------------------------------------------------------
# Analyses


Row = dict[str, Any]


def cell(r: Mapping[str, Any]) -> tuple[str, str]:
    return (r["country"], r["activity"])


def country(r: Mapping[str, Any]) -> str:
    return str(r["country"])


def year(r: Mapping[str, Any]) -> int:
    return int(r["year"])


def country_year(r: Mapping[str, Any]) -> tuple[str, int]:
    return (r["country"], r["year"])


def activity_year(r: Mapping[str, Any]) -> tuple[str, int]:
    return (r["activity"], r["year"])


def activity(r: Mapping[str, Any]) -> str:
    return str(r["activity"])


SPECS: dict[str, tuple[str, list[Callable[[Mapping[str, Any]], Any]]]] = {
    "two_way": ("Cell and year effects", [cell, year]),
    "country_year": ("Cell and country x year effects", [cell, country_year]),
    "strict": (
        "Cell, country x year and industry x year effects",
        [cell, country_year, activity_year],
    ),
}

OUTCOMES = ("owners_density", "employers_density", "solo_density", "owners_share", "micro_density")


def as_rows(panel: Sequence[Obs]) -> list[Row]:
    return [{name: getattr(o, name) for name in Obs.__slots__} for o in panel]


def add_shifted(rows: list[Row], variable: str, shift: int, name: str) -> None:
    """Add variable at year t + shift (negative shift is a lag) within each cell."""
    index = {(r["country"], r["activity"], r["year"]): r.get(variable) for r in rows}
    for r in rows:
        r[name] = index.get((r["country"], r["activity"], r["year"] + shift))


def fixed_effect_grid(
    rows: Sequence[Row], rng: Random, reps: int, x: str = "large_share"
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for y in OUTCOMES:
        out[y] = {}
        for key, (_, fes) in SPECS.items():
            est = fe_regression(rows, y, [x], fes, country, rng, reps)[x]
            out[y][key] = est.as_dict()
    return out


def window_mean(
    rows: Sequence[Row], variable: str, years: Sequence[int]
) -> dict[tuple[str, str], float]:
    acc: dict[tuple[str, str], list[float]] = defaultdict(list)
    for r in rows:
        if years[0] <= r["year"] <= years[-1] and r.get(variable) is not None:
            acc[cell(r)].append(float(r[variable]))
    return {k: fmean(v) for k, v in acc.items()}


def long_differences(
    rows: Sequence[Row],
    config: Mapping[str, Any],
    rng: Random,
    reps: int,
    start: Sequence[int] | None = None,
    end: Sequence[int] | None = None,
) -> dict[str, Any]:
    start = start or config["long_difference"]["start"]
    end = end or config["long_difference"]["end"]
    variables = ("large_share", *OUTCOMES)
    first = {v: window_mean(rows, v, start) for v in variables}
    last = {v: window_mean(rows, v, end) for v in variables}
    cells = sorted({cell(r) for r in rows})
    diff: list[Row] = []
    for c in cells:
        rec: Row = {"country": c[0], "activity": c[1], "year": 0}
        for v in variables:
            a, b = first[v].get(c), last[v].get(c)
            rec["d_" + v] = None if a is None or b is None else b - a
        diff.append(rec)
    # Leave-one-out shift-share instrument: the same industry's change in the other member states.
    by_activity: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for rec in diff:
        if rec["d_large_share"] is not None:
            by_activity[rec["activity"]].append((rec["country"], rec["d_large_share"]))
    for rec in diff:
        others = [v for c, v in by_activity[rec["activity"]] if c != rec["country"]]
        rec["z_leave_one_out"] = fmean(others) if len(others) >= 10 else None
    out: dict[str, Any] = {"cells": diff, "ols": {}, "iv": {}}
    for y in OUTCOMES:
        out["ols"][y] = {
            "country": fe_regression(
                diff, "d_" + y, ["d_large_share"], [country], country, rng, reps
            )["d_large_share"].as_dict(),
            "country_industry": fe_regression(
                diff, "d_" + y, ["d_large_share"], [country, activity], country, rng, reps
            )["d_large_share"].as_dict(),
        }
        out["iv"][y] = iv_long_difference(
            diff, "d_" + y, "d_large_share", "z_leave_one_out", [country], country, rng, reps
        )
    return out


def timing(rows: list[Row], rng: Random, reps: int) -> dict[str, Any]:
    """Leads of concentration as placebos, and the reverse direction (past owners predicting it)."""
    add_shifted(rows, "large_share", 2, "large_share_lead2")
    add_shifted(rows, "large_share", -2, "large_share_lag2")
    add_shifted(rows, "owners_density", -2, "owners_density_lag2")
    fes = SPECS["country_year"][1]
    joint = fe_regression(
        rows,
        "owners_density",
        ["large_share_lead2", "large_share", "large_share_lag2"],
        fes,
        country,
        rng,
        reps,
    )
    reverse = fe_regression(rows, "large_share", ["owners_density_lag2"], fes, country, rng, reps)
    return {
        "owners_on_lead_current_lag": {k: v.as_dict() for k, v in joint.items()},
        "large_share_on_lagged_owners": reverse["owners_density_lag2"].as_dict(),
    }


def robustness(rows: Sequence[Row], rng: Random, reps: int) -> dict[str, Any]:
    fes = SPECS["country_year"][1]
    reliable = [r for r in rows if not r["lfs_unreliable"]]
    broken = {cell(r) for r in rows if r["sbs_break"] and r["year"] > 2008}
    unbroken = [r for r in rows if cell(r) not in broken]
    out = {
        "drop_lfs_unreliable": fe_regression(
            reliable, "owners_density", ["large_share"], fes, country, rng, reps
        )["large_share"].as_dict(),
        "drop_cells_with_sbs_breaks": fe_regression(
            unbroken, "owners_density", ["large_share"], fes, country, rng, reps
        )["large_share"].as_dict(),
        "turnover_share": fe_regression(
            rows, "owners_density", ["large_turnover_share"], fes, country, rng, reps
        )["large_turnover_share"].as_dict(),
        "cells_with_sbs_breaks": len(broken),
        "control_employment_density": {
            k: v.as_dict()
            for k, v in fe_regression(
                rows,
                "owners_density",
                ["large_share", "employment_density"],
                fes,
                country,
                rng,
                reps,
            ).items()
        },
    }
    # The 2018 break: most member states moved to the enterprise as statistical unit, which groups
    # legal
    # units and can lift the share of the largest size class in one step.
    jump: dict[str, list[float]] = {"flagged": [], "unflagged": []}
    index = {(r["country"], r["activity"], r["year"]): r for r in rows}
    for r in rows:
        if r["year"] != 2018 or r["large_share"] is None:
            continue
        prev = index.get((r["country"], r["activity"], 2017))
        if prev is None or prev["large_share"] is None:
            continue
        jump["flagged" if r["sbs_break"] else "unflagged"].append(
            r["large_share"] - prev["large_share"]
        )
    out["jump_2017_2018"] = {
        k: {"n": len(v), "mean": fmean(v), "median": median(v)} for k, v in jump.items() if v
    }
    out["_jumps"] = jump
    pre = [r for r in rows if r["year"] <= 2017]
    out["pre_2018"] = {
        key: {
            y: fe_regression(pre, y, ["large_share"], SPECS[key][1], country, rng, reps)[
                "large_share"
            ].as_dict()
            for y in ("owners_density", "employers_density", "owners_share")
        }
        for key in SPECS
    }
    return out


def nonfarm_owners_density(data: Inputs, c: str, y: int) -> float | None:
    """Self-employed outside farming (LFS total minus section A) per 1,000 aged 15-64."""
    total, farm, pop = (
        data.self_all.get((c, "TOTAL", y)),
        data.self_all.get((c, "A", y)),
        data.population.get((c, y)),
    )
    if total is None or farm is None or pop is None:
        return None
    return 1e6 * (total - farm) / pop


def aggregate_changes(
    rows: Sequence[Row], data: Inputs, config: Mapping[str, Any]
) -> dict[str, Any]:
    """EU totals by industry over member states with both end years, from the raw counts."""
    start, end = config["main_window"]
    out: dict[str, Any] = {}
    for section in config["sections"]:
        rec: dict[str, Any] = {}
        countries = [
            c
            for c in config["countries"]
            if all(
                (c, section, y) in data.emp_total and (c, section, y) in data.emp_large
                for y in (start, end)
            )
        ]
        if countries:
            rec["large_share"] = {
                str(y): 100.0
                * sum(data.emp_large[(c, section, y)] for c in countries)
                / sum(data.emp_total[(c, section, y)] for c in countries)
                for y in (start, end)
            }
            rec["large_share_countries"] = len(countries)
        owners_countries = [
            c
            for c in config["countries"]
            if all((c, section, y) in data.self_all for y in (start, end))
        ]
        if owners_countries:
            rec["owners_density"] = {
                str(y): 1e6
                * sum(data.self_all[(c, section, y)] for c in owners_countries)
                / sum(data.population[(c, y)] for c in owners_countries)
                for y in (start, end)
            }
            rec["owners_countries"] = len(owners_countries)
        micro_countries = [
            c
            for c in config["countries"]
            if all((c, section, y) in data.micro for y in (start, end))
        ]
        if micro_countries:
            rec["micro_density"] = {
                str(y): 1000.0
                * sum(data.micro[(c, section, y)] for c in micro_countries)
                / sum(data.population[(c, y)] for c in micro_countries)
                for y in (start, end)
            }
            rec["micro_countries"] = len(micro_countries)
        out[section] = rec
    # Owners outside farming (LFS total minus section A), member states with both years.
    complete = [
        c
        for c in config["countries"]
        if all(nonfarm_owners_density(data, c, y) is not None for y in (start, end))
    ]
    out["_nonfarm_owners"] = {
        "countries": len(complete),
        **{
            str(y): 1e6
            * sum(data.self_all[(c, "TOTAL", y)] - data.self_all[(c, "A", y)] for c in complete)
            / sum(data.population[(c, y)] for c in complete)
            for y in (start, end)
        },
    }
    return out


def implied_share(rows: Sequence[Row], beta: float, config: Mapping[str, Any]) -> dict[str, Any]:
    """If the slope were causal: owners lost through concentration versus the observed change."""
    start, end = config["long_difference"]["start"], config["long_difference"]["end"]
    first_x, last_x = window_mean(rows, "large_share", start), window_mean(rows, "large_share", end)
    first_y, last_y = (
        window_mean(rows, "owners_density", start),
        window_mean(rows, "owners_density", end),
    )
    cells = [c for c in first_x if c in last_x and c in first_y and c in last_y]
    dx = [last_x[c] - first_x[c] for c in cells]
    dy = [last_y[c] - first_y[c] for c in cells]
    return {
        "cells": len(cells),
        "mean_change_large_share": fmean(dx),
        "median_change_large_share": median(dx),
        "share_cells_large_share_up": sum(v > 0 for v in dx) / len(dx),
        "mean_change_owners_density": fmean(dy),
        "implied_change_owners_density": beta * fmean(dx),
    }


def replication(data: Inputs, config: Mapping[str, Any], rng: Random, reps: int) -> dict[str, Any]:
    first, last = config["replication_window"]
    rows = as_rows(section_panel(data, config, range(first, last + 1), new=True))
    out: dict[str, Any] = {
        "years": sorted({r["year"] for r in rows if r["large_share"] is not None})
    }
    for y in ("owners_density", "employers_density", "micro_density", "owners_share"):
        out[y] = {}
        for key in ("two_way", "country_year"):
            out[y][key] = fe_regression(
                rows, y, ["large_share"], SPECS[key][1], country, rng, reps
            )["large_share"].as_dict()
    return out


def divisions(data: Inputs, config: Mapping[str, Any], rng: Random, reps: int) -> dict[str, Any]:
    first, last = config["main_window"]
    rows = as_rows(division_panel(data, config, range(first, last + 1)))
    out: dict[str, Any] = {
        "divisions": len({r["activity"] for r in rows if r["large_share"] is not None})
    }
    for key in SPECS:
        out[key] = fe_regression(
            rows, "micro_density", ["large_share"], SPECS[key][1], country, rng, reps
        )["large_share"].as_dict()
    return out


def retail(data: Inputs, config: Mapping[str, Any]) -> list[dict[str, Any]]:
    division = config["retail_division"]
    start, end = config["main_window"]
    out = []
    for c in config["countries"]:
        rec: dict[str, Any] = {"country": c}
        for y in (start, end):
            rec[f"large_share_{y}"] = _ratio(
                data.emp_large.get((c, division, y)), data.emp_total.get((c, division, y)), 100.0
            )
            rec[f"micro_density_{y}"] = _ratio(
                data.micro.get((c, division, y)), data.population.get((c, y)), 1000.0
            )
            rec[f"trade_owners_density_{y}"] = _ratio(
                data.self_all.get((c, "G", y)), data.population.get((c, y)), 1e6
            )
        out.append(rec)
    return out


def retail_regression(
    data: Inputs, config: Mapping[str, Any], section_rows: Sequence[Row], rng: Random, reps: int
) -> dict[str, Any]:
    """Retail alone: country and year effects; retail division for micro firms, trade for owners."""
    first, last = config["main_window"]
    division = config["retail_division"]
    rows = [
        r
        for r in as_rows(division_panel(data, config, range(first, last + 1)))
        if r["activity"] == division
    ]
    trade = [r for r in section_rows if r["activity"] == "G"]
    out: dict[str, Any] = {}
    for label, use in (("2008_2019", rows), ("2008_2017", [r for r in rows if r["year"] <= 2017])):
        out[f"micro_density_{label}"] = fe_regression(
            use, "micro_density", ["large_share"], [country, year], country, rng, reps
        )["large_share"].as_dict()
    for label, use in (
        ("2008_2019", trade),
        ("2008_2017", [r for r in trade if r["year"] <= 2017]),
    ):
        out[f"trade_owners_density_{label}"] = fe_regression(
            use, "owners_density", ["large_share"], [country, year], country, rng, reps
        )["large_share"].as_dict()
    return out


def banking(data: Inputs, config: Mapping[str, Any], rng: Random) -> dict[str, Any]:
    start, end = config["main_window"]
    rows = []
    for c in config["countries"]:
        cr = {y: data.cr5.get((c, y)) for y in range(start, 2026)}
        owners = [nonfarm_owners_density(data, c, y) for y in (start, end)]
        micro = [
            (
                1000.0
                * sum(data.micro[(c, s, y)] for s in config["sections"])
                / data.population[(c, y)]
                if all((c, s, y) in data.micro for s in config["sections"])
                else None
            )
            for y in (start, end)
        ]
        rows.append(
            {
                "country": c,
                "cr5": {str(y): v for y, v in cr.items() if v is not None},
                "hhi_start": data.hhi.get((c, start)),
                "hhi_end": data.hhi.get((c, end)),
                "owners_density": owners,
                "micro_density": micro,
            }
        )

    def corr(pairs: list[tuple[float, float]]) -> dict[str, Any]:
        xs, ys = [p[0] for p in pairs], [p[1] for p in pairs]
        mx, my = fmean(xs), fmean(ys)
        sxy = sum((a - mx) * (b - my) for a, b in pairs)
        sxx = sum((a - mx) ** 2 for a in xs)
        syy = sum((b - my) ** 2 for b in ys)
        r = sxy / math.sqrt(sxx * syy)
        exceed = 0
        shuffled = ys[:]
        for _ in range(9999):
            rng.shuffle(shuffled)
            s = sum((a - mx) * (b - my) for a, b in zip(xs, shuffled, strict=True))
            if abs(s / math.sqrt(sxx * syy)) >= abs(r):
                exceed += 1
        return {"r": r, "p_permutation": (exceed + 1) / 10000, "n": len(pairs)}

    def change(rec: Mapping[str, Any], key: str) -> float | None:
        v = rec[key]
        return None if v[0] is None or v[1] is None else v[1] - v[0]

    d_cr5 = {
        r["country"]: r["cr5"][str(end)] - r["cr5"][str(start)]
        for r in rows
        if str(start) in r["cr5"] and str(end) in r["cr5"]
    }
    pairs_owners = [
        (d_cr5[r["country"]], change(r, "owners_density")) for r in rows if r["country"] in d_cr5
    ]
    pairs_micro = [
        (d_cr5[r["country"]], change(r, "micro_density")) for r in rows if r["country"] in d_cr5
    ]
    return {
        "countries": rows,
        "median_cr5": {
            str(y): median(v for r in rows for k, v in r["cr5"].items() if k == str(y))
            for y in range(start, 2026)
        },
        "cr5_up_2008_2019": sum(v > 0 for v in d_cr5.values()),
        "cr5_countries_2008_2019": len(d_cr5),
        "corr_d_cr5_owners": corr([p for p in pairs_owners if p[1] is not None]),  # type: ignore[misc]
        "corr_d_cr5_micro": corr([p for p in pairs_micro if p[1] is not None]),  # type: ignore[misc]
        "corr_d_cr5_owners_without_el_cy": corr(
            [
                (d_cr5[r["country"]], cast(float, change(r, "owners_density")))
                for r in rows
                if r["country"] in d_cr5
                and r["country"] not in ("EL", "CY")
                and change(r, "owners_density") is not None
            ]
        ),
    }


def run(data: Inputs, config: Mapping[str, Any], seed: int) -> dict[str, Any]:
    reps = int(config["bootstrap_replications"])
    rng = Random(seed)
    first, last = config["main_window"]
    rows = as_rows(section_panel(data, config, range(first, last + 1)))
    results: dict[str, Any] = {
        "coverage": {
            "cells": len({cell(r) for r in rows}),
            "observations": len(rows),
            **{
                v: sum(r[v] is not None for r in rows)
                for v in ("large_share", "large_turnover_share", *OUTCOMES)
            },
        },
        "aggregate": aggregate_changes(rows, data, config),
        "fixed_effects": fixed_effect_grid(rows, rng, reps),
    }
    results["implied"] = implied_share(
        rows, results["fixed_effects"]["owners_density"]["two_way"]["coef"], config
    )
    long = long_differences(rows, config, rng, reps)
    results["long_differences"] = {"ols": long["ols"], "iv": long["iv"]}
    results["long_difference_cells"] = [
        {k: v for k, v in rec.items() if k != "year"} for rec in long["cells"]
    ]
    pre = long_differences(rows, config, rng, reps, start=[2008, 2009], end=[2016, 2017])
    results["long_differences_pre_2018"] = {"ols": pre["ols"], "iv": pre["iv"]}
    results["timing"] = timing(rows, rng, reps)
    results["robustness"] = robustness(rows, rng, reps)
    results["break_jumps"] = results["robustness"].pop("_jumps")
    results["replication"] = replication(data, config, rng, reps)
    results["divisions"] = divisions(data, config, rng, reps)
    results["retail"] = retail(data, config)
    results["retail_regression"] = retail_regression(data, config, rows, rng, reps)
    results["banking"] = banking(data, config, rng)
    return results


# ---------------------------------------------------------------------------
# Figures

BLUE, ORANGE, AQUA, RED = "#257de0", "#f47230", "#00b894", "#c0392b"
INK, MUTED, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
SOURCE = (
    "Eurostat (sbs_sc_ind_r2, sbs_sc_con_r2, sbs_sc_dt_r2, sbs_sc_1b_se_r2, sbs_sc_ovw, "
    "lfsa_esgan2, "
    "lfsa_egan2, demo_pjanbroad) and ECB structural financial indicators (SSI), retrieved 9 "
    "December 2026; "
    "analysis by Diogo Ribeiro."
)
CRISIS = ("EL", "CY", "ES", "IT", "PT", "IE")


def _style_axes(axes: Any, profile: Any, grid: str | None = "y") -> None:
    for side in ("top", "right"):
        axes.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        axes.spines[side].set_color(AXIS)
    axes.tick_params(colors=MUTED, labelsize=profile.font_points - 1)
    axes.xaxis.label.set_color(MUTED)
    axes.yaxis.label.set_color(MUTED)
    if grid:
        axes.grid(axis=grid, color=GRID, lw=0.6)
        axes.set_axisbelow(True)


def draw_figures(output: Path, results: Mapping[str, Any], config: Mapping[str, Any]) -> None:
    from medium_research.visualisation import FigureMetadata, FigureProfile, export_pair

    figure_module = import_module("matplotlib.figure")
    figures = output / "figures"
    figures.mkdir(exist_ok=True)
    names = cast(Mapping[str, str], config["sections"])

    def new_figure(profile: FigureProfile) -> Any:
        return figure_module.Figure(
            figsize=(profile.width_inches, profile.height_inches),
            layout="constrained",
            facecolor="white",
        )

    def title(figure: Any, profile: FigureProfile, text: str) -> None:
        if profile.show_title:
            figure.suptitle(text, fontsize=profile.font_points + 2, color=INK, x=0.01, ha="left")

    # 1. Industries: EU change in the large-firm share against the change in owners.
    agg = results["aggregate"]
    points = [
        (
            s,
            agg[s]["large_share"]["2019"] - agg[s]["large_share"]["2008"],
            agg[s]["owners_density"]["2019"] - agg[s]["owners_density"]["2008"],
        )
        for s in names
        if "large_share" in agg[s] and agg[s].get("owners_countries", 0) >= 19
    ]
    meta = FigureMetadata(
        figure_id="industry-changes",
        title="The two industries that concentrated most both lost owners",
        caption=(
            "EU totals by NACE section, 2008 to 2019, over the member states with data in both "
            "years. Horizontal: "
            "change in the share of persons employed in enterprises with 250 or more persons "
            "employed "
            "(percentage points). Vertical: change in self-employed persons in the section per "
            "1,000 people "
            "aged 15 to 64. Mining, energy and water are left out because fewer than 19 member "
            "states publish "
            "their self-employment. The 2019 large-firm shares include the 2018 change of "
            "statistical unit in "
            "most member states."
        ),
        alt_text=(
            "Scatter of nine industries. Trade and manufacturing sit far right with owners "
            "falling; "
            "professional services sit right with owners rising; the others cluster near zero."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw_industries(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        ax = figure.subplots()
        ax.axhline(0, color=AXIS, lw=0.8)
        ax.axvline(0, color=AXIS, lw=0.8)
        offsets = {"H": (5, -11), "I": (5, 4), "C": (-10, 8), "G": (-10, -13), "M": (-10, 7)}
        for s, dx, dy in points:
            color = RED if dx > 3 and dy < 0 else (BLUE if dx > 3 else MUTED)
            ax.scatter([dx], [dy], s=40, color=color, zorder=3)
            off = offsets.get(s, (5, 4))
            ax.annotate(
                names[s],
                (dx, dy),
                xytext=off,
                textcoords="offset points",
                ha="right" if off[0] < 0 else "left",
                fontsize=profile.font_points - 2,
                color=INK,
            )
        ax.set_xlabel("Change in large-firm share of persons employed, 2008 to 2019 (points)")
        ax.set_ylabel("Change in owners per 1,000 aged 15-64")
        _style_axes(ax, profile, grid="both")
        title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_industries, height_ratio=0.62)

    # 2. The estimate ladder: owners counted per person and as a share of jobs.
    fe, ld, ldp, rob = (
        results["fixed_effects"],
        results["long_differences"],
        results["long_differences_pre_2018"],
        results["robustness"]["pre_2018"],
    )

    def ladder(outcome: str) -> list[tuple[str, dict[str, Any], dict[str, Any] | None]]:
        return [
            ("Cell and year effects", fe[outcome]["two_way"], rob["two_way"].get(outcome)),
            ("+ country x year", fe[outcome]["country_year"], rob["country_year"].get(outcome)),
            ("+ industry x year", fe[outcome]["strict"], rob["strict"].get(outcome)),
            (
                "Long difference, country effects",
                ld["ols"][outcome]["country"],
                ldp["ols"][outcome]["country"],
            ),
            (
                "Long difference, + industry",
                ld["ols"][outcome]["country_industry"],
                ldp["ols"][outcome]["country_industry"],
            ),
            ("Shift-share instrument", ld["iv"][outcome], ldp["iv"][outcome]),
        ]

    meta = FigureMetadata(
        figure_id="estimate-ladder",
        title="Counted per person, the link shrinks as the comparison tightens",
        caption=(
            "Change in owners associated with a 10-point rise in the large-firm share, 95% "
            "intervals clustered "
            "by member state. Left: self-employed per 1,000 people aged 15 to 64. Right: "
            "self-employed as a "
            "percent of the section's employment. Filled: 2008 to 2019. Hollow: 2008 to 2017, "
            "before the 2018 "
            "change of statistical unit. Long differences compare 2008-2009 with 2018-2019 "
            "(2016-2017 for "
            "the hollow markers)."
        ),
        alt_text=(
            "Two coefficient plots. On owners per person the estimates are negative in the loose "
            "specifications "
            "and cross zero once industry trends are removed or the window stops in 2017. On "
            "owners as a share "
            "of jobs every estimate is negative and most intervals exclude zero."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw_ladder(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 2, sharey=True)
        for ax, (outcome, label) in zip(
            axes,
            (
                ("owners_density", "Owners per 1,000 aged 15-64"),
                ("owners_share", "Owners, % of jobs"),
            ),
            strict=True,
        ):
            rungs = ladder(outcome)
            for i, (_, est, pre) in enumerate(rungs):
                yv = len(rungs) - 1 - i
                ax.plot(
                    [10 * est["ci_low"], 10 * est["ci_high"]], [yv + 0.12] * 2, color=BLUE, lw=1.6
                )
                ax.scatter([10 * est["coef"]], [yv + 0.12], color=BLUE, s=28, zorder=3)
                if pre is not None:
                    ax.plot(
                        [10 * pre["ci_low"], 10 * pre["ci_high"]],
                        [yv - 0.12] * 2,
                        color=ORANGE,
                        lw=1.2,
                    )
                    ax.scatter(
                        [10 * pre["coef"]],
                        [yv - 0.12],
                        facecolor="white",
                        edgecolor=ORANGE,
                        s=28,
                        zorder=3,
                    )
            ax.axvline(0, color=INK, lw=0.8)
            ax.set_yticks(
                range(len(rungs)), [r[0] for r in reversed(rungs)], fontsize=profile.font_points - 1
            )
            ax.set_xlabel(label + ", per 10 points")
            _style_axes(ax, profile, grid="x")
        title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_ladder, height_ratio=0.62)

    # 3. Timing: future, current and past large-firm shares in one regression.
    tim = results["timing"]["owners_on_lead_current_lag"]
    meta = FigureMetadata(
        figure_id="timing",
        title="No sign that owners decline after large firms gain",
        caption=(
            "One regression of self-employed per 1,000 people aged 15 to 64 on the large-firm "
            "share two years "
            "later, in the same year and two years earlier, with cell and country x year effects, "
            "2008 to 2019. "
            "Change per 10 points, 95% intervals clustered by member state."
        ),
        alt_text=(
            "Three estimates. The one for the large-firm share two years later is the most "
            "negative; the "
            "current and two-years-earlier estimates are close to zero. All intervals cross zero."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw_timing(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        ax = figure.subplots()
        labels = [
            ("large_share_lead2", "Two years later"),
            ("large_share", "Same year"),
            ("large_share_lag2", "Two years earlier"),
        ]
        for i, (key, _label) in enumerate(labels):
            est = tim[key]
            ax.plot([i, i], [10 * est["ci_low"], 10 * est["ci_high"]], color=BLUE, lw=1.8)
            ax.scatter([i], [10 * est["coef"]], color=BLUE, s=36, zorder=3)
        ax.axhline(0, color=INK, lw=0.8)
        ax.set_xticks(range(3), [lab for _, lab in labels])
        ax.set_xlim(-0.6, 2.6)
        ax.set_ylabel("Owners per 1,000, per 10 points")
        ax.set_xlabel("Large-firm share measured")
        _style_axes(ax, profile)
        title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_timing, height_ratio=0.55)

    # 4. The 2018 change of statistical unit.
    jumps = results["break_jumps"]
    meta = FigureMetadata(
        figure_id="break-2018",
        title="Part of the rise in concentration is a change in how firms are counted",
        caption=(
            "Change in the large-firm share of persons employed from 2017 to 2018 in each member "
            "state and "
            "industry, split by whether Eurostat flags a break in series for 2018 (most often the "
            "move to the "
            "enterprise as statistical unit). Horizontal lines are medians."
        ),
        alt_text=(
            "Two strips of dots. Cells flagged with a break jump by more, with a median above one "
            "point; "
            "unflagged cells sit close to zero."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw_break(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        ax = figure.subplots()
        jitter = Random(7)
        for i, (key, _label, color) in enumerate(
            (("unflagged", "No break flag", MUTED), ("flagged", "Break flag in 2018", RED))
        ):
            values = jumps[key]
            xs = [i + jitter.uniform(-0.18, 0.18) for _ in values]
            ax.scatter(xs, values, s=10, color=color, alpha=0.6)
            ax.plot([i - 0.28, i + 0.28], [median(values)] * 2, color=INK, lw=1.6)
            ax.annotate(
                f"median {median(values):.2f}",
                (i + 0.3, median(values)),
                fontsize=profile.font_points - 2,
                color=INK,
                va="center",
            )
        ax.axhline(0, color=AXIS, lw=0.8)
        ax.set_xticks([0, 1], ["No break flag", "Break flag in 2018"])
        ax.set_xlim(-0.6, 1.9)
        every = jumps["flagged"] + jumps["unflagged"]
        ax.set_ylim(min(every) - 1, max(every) + 1)
        ax.set_ylabel("Change in large-firm share, 2017 to 2018 (points)")
        _style_axes(ax, profile)
        title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_break, height_ratio=0.6)

    # 5. Retail by member state.
    ret = [
        r
        for r in results["retail"]
        if all(
            r.get(k) is not None
            for k in (
                "large_share_2008",
                "large_share_2019",
                "micro_density_2008",
                "micro_density_2019",
            )
        )
        and r["country"] != "SK"
    ]
    meta = FigureMetadata(
        figure_id="retail",
        title="Retail: big chains gained and small shops thinned out",
        caption=(
            "Retail trade (NACE G47) by member state, 2008 (start of arrow) to 2019 (head). "
            "Horizontal: share of "
            "persons employed in enterprises with 250 or more persons employed. Vertical: "
            "enterprises with 0 to 9 "
            "persons employed per 1,000 people aged 15 to 64. Slovakia is left out because its "
            "micro-enterprise "
            "count jumps sevenfold, a register change. Member states without both years are left "
            "out."
        ),
        alt_text=(
            "Arrows for about twenty member states. Most point right, towards a larger chain "
            "share, and many point "
            "down, towards fewer small retailers per person."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw_retail(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        ax = figure.subplots()
        xs = [v for r in ret for v in (r["large_share_2008"], r["large_share_2019"])]
        ys = [v for r in ret for v in (r["micro_density_2008"], r["micro_density_2019"])]
        ax.set_xlim(min(xs) - 3, max(xs) + 5)
        ax.set_ylim(min(ys) - 1, max(ys) + 1.5)
        for r in ret:
            x0, x1, y0, y1 = (
                r["large_share_2008"],
                r["large_share_2019"],
                r["micro_density_2008"],
                r["micro_density_2019"],
            )
            ax.scatter([x0], [y0], s=8, color=AXIS, zorder=2)
            color = RED if (x1 > x0 and y1 < y0) else MUTED
            ax.annotate(
                "",
                xy=(x1, y1),
                xytext=(x0, y0),
                arrowprops={
                    "arrowstyle": "-|>",
                    "color": color,
                    "lw": 1.1,
                    "shrinkA": 0,
                    "shrinkB": 0,
                },
            )
            off = (-4, -2) if r["country"] == "CY" else (3, 2)
            ax.annotate(
                r["country"],
                (x1, y1),
                xytext=off,
                textcoords="offset points",
                ha="right" if off[0] < 0 else "left",
                fontsize=profile.font_points - 3,
                color=INK,
            )
        ax.set_xlabel("Large-firm share of retail employment (%)")
        ax.set_ylabel("Small retailers per 1,000 aged 15-64")
        _style_axes(ax, profile, grid="both")
        title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_retail, height_ratio=0.7)

    # 6. Banking.
    bank = results["banking"]
    bpts = [
        (
            r["country"],
            r["cr5"]["2019"] - r["cr5"]["2008"],
            r["owners_density"][1] - r["owners_density"][0],
        )
        for r in bank["countries"]
        if "2008" in r["cr5"] and "2019" in r["cr5"] and None not in r["owners_density"]
    ]
    meta = FigureMetadata(
        figure_id="banking",
        title="Banking concentrated most where the euro crisis hit, and owners fell there",
        caption=(
            "Member states, 2008 to 2019. Horizontal: change in the share of the five largest "
            "credit institutions "
            "in total assets (CR5, points). Vertical: change in self-employed persons outside "
            "agriculture, forestry "
            "and fishing per 1,000 people aged 15 to 64. Red: member states that went through a "
            "sovereign or banking "
            f"crisis programme or bank restructuring after 2008 ({', '.join(CRISIS)})."
        ),
        alt_text=(
            "Scatter of 26 member states sloping down. Greece, Cyprus, Spain and Italy sit far "
            "right with owners "
            "falling; most others cluster near no change in concentration with owners rising."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw_bank(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        ax = figure.subplots()
        ax.axhline(0, color=AXIS, lw=0.8)
        ax.axvline(0, color=AXIS, lw=0.8)
        offsets = {"NL": (-4, 4), "FR": (-4, -9), "EE": (4, -9)}
        for c, dx, dy in bpts:
            color = RED if c in CRISIS else BLUE
            ax.scatter([dx], [dy], s=30, color=color, zorder=3)
            off = offsets.get(c, (4, 3))
            ax.annotate(
                c,
                (dx, dy),
                xytext=off,
                textcoords="offset points",
                ha="right" if off[0] < 0 else "left",
                fontsize=profile.font_points - 3,
                color=INK,
            )
        ax.set_xlabel("Change in CR5 of credit institutions, 2008 to 2019 (points)")
        ax.set_ylabel("Change in non-farm owners per 1,000 aged 15-64")
        _style_axes(ax, profile, grid="both")
        title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_bank, height_ratio=0.62)


# ---------------------------------------------------------------------------
# Entry point


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--inputs", required=True, type=Path, help="runner's verified SDK report")
    parser.add_argument("--seed", type=int, default=20261209)
    parser.add_argument("--no-figures", action="store_true")
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    tables, provenance = read_inputs(args.inputs)
    results = run(load_inputs(tables, config), config, args.seed)
    results["inputs"] = provenance
    results["seed"] = args.seed
    cells = results.pop("long_difference_cells")
    (args.output_dir / "results").mkdir(parents=True, exist_ok=True)
    (args.output_dir / "results" / "estimates.json").write_text(
        json.dumps(results, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )
    columns = [
        "country",
        "activity",
        "d_large_share",
        *("d_" + o for o in OUTCOMES),
        "z_leave_one_out",
    ]
    with (args.output_dir / "results" / "long_difference_cells.csv").open(
        "w", encoding="utf-8", newline=""
    ) as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(columns)
        for rec in cells:
            writer.writerow(
                [
                    ""
                    if rec.get(c) is None
                    else (f"{rec[c]:.6f}" if isinstance(rec[c], float) else rec[c])
                    for c in columns
                ]
            )
    if not args.no_figures:
        draw_figures(args.output_dir, results, config)


if __name__ == "__main__":
    main()
