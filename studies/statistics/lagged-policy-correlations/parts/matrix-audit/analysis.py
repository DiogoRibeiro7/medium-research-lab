"""What a lagged correlation matrix of fiscal and macroeconomic indicators measures, EU-27.

The analysis reads pinned Eurostat snapshots from the data registry, verifies each file's
SHA-256 and applies, in order, the methods recorded in the study README: the naive lagged
Pearson matrix, persistence and Bartlett's variance, three transformations, prewhitening and
the cross-correlation function, surrogate and multiple-testing inference, common shocks and
pooling, Dumitrescu-Hurlin Granger tests in both directions, local projections and a final
matrix of prewhitened, year-demeaned changes. Everything is descriptive. Only the standard
library is used for the numerics; Matplotlib is imported for figures.
"""

import argparse
import csv
import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from random import Random
from statistics import NormalDist, fmean, median, pstdev
from typing import Any, cast

Series = list[float | None]
Panel = dict[str, dict[str, Series]]  # variable -> country -> series aligned to the year grid
Cell = tuple[int, int, int]  # (row variable index, column variable index, lag); row < column

NORMAL = NormalDist()


# ---------------------------------------------------------------------------
# Inputs


def read_jsonstat(path: Path) -> tuple[list[dict[str, Any]], dict[int, str]]:
    """Return JSON-stat 2.0 observations keyed by dimension, plus status flags by offset."""
    document = json.loads(path.read_bytes())
    ids: list[str] = document["id"]
    sizes: list[int] = document["size"]
    categories: list[list[str]] = []
    for key in ids:
        index = document["dimension"][key]["category"]["index"]
        categories.append(list(index) if isinstance(index, list) else sorted(index, key=index.get))
    strides = [1] * len(sizes)
    for position in range(len(sizes) - 2, -1, -1):
        strides[position] = strides[position + 1] * sizes[position + 1]

    def decode(offset: int) -> dict[str, Any]:
        return {
            dim: cats[(offset // stride) % len(cats)]
            for dim, stride, cats in zip(ids, strides, categories, strict=True)
        }

    rows: list[dict[str, Any]] = []
    for key, value in document["value"].items():
        row = decode(int(key))
        row["value"] = value
        row["offset"] = int(key)
        rows.append(row)
    status = {int(k): str(v) for k, v in document.get("status", {}).items()}
    return rows, status


def verified_inputs(registry_root: Path, config: Mapping[str, Any]) -> dict[tuple[str, str], Path]:
    """Locate every pinned registry file and refuse any whose SHA-256 differs from the pin."""
    paths: dict[tuple[str, str], Path] = {}
    for dataset, files in cast(Mapping[str, Mapping[str, str]], config["registry_files"]).items():
        for name, expected in files.items():
            path = registry_root / "datasets" / dataset / "raw" / name
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest != expected:
                raise ValueError(
                    f"{dataset}/{name}: SHA-256 {digest} differs from pinned {expected}"
                )
            paths[(dataset, name)] = path
    return paths


@dataclass(frozen=True, slots=True)
class Data:
    years: list[int]
    countries: list[str]
    order: list[str]
    levels: Panel
    breaks: dict[str, set[int]]  # unemployment break years by country


def load_data(config: Mapping[str, Any], paths: Mapping[tuple[str, str], Path]) -> Data:
    years = list(range(int(config["first_year"]), int(config["last_year"]) + 1))
    position = {str(y): i for i, y in enumerate(years)}
    countries = list(config["countries"])
    variables = cast(Mapping[str, Mapping[str, Any]], config["variables"])
    order = list(config["order"])
    cache: dict[tuple[str, str], tuple[list[dict[str, Any]], dict[int, str]]] = {}
    levels: Panel = {}
    breaks: dict[str, set[int]] = {c: set() for c in countries}
    for key in order:
        spec = variables[key]
        if "derived" in spec:
            continue
        source = (str(spec["dataset"]), str(spec["file"]))
        if source not in cache:
            cache[source] = read_jsonstat(paths[source])
        rows, status = cache[source]
        filters = cast(Mapping[str, str], spec["filters"])
        panel = {c: cast(Series, [None] * len(years)) for c in countries}
        for row in rows:
            if row["geo"] not in panel or row["time"] not in position or row["value"] is None:
                continue
            if any(row.get(k) != v for k, v in filters.items()):
                continue
            panel[row["geo"]][position[row["time"]]] = float(row["value"])
            if key == "une" and "b" in status.get(row["offset"], ""):
                breaks[row["geo"]].add(int(row["time"]))
        levels[key] = panel
    # Real expenditure growth: change in the log expenditure ratio plus log real GDP growth (%).
    rexp: dict[str, Series] = {}
    for c in countries:
        e, g = levels["exp"][c], levels["gdp"][c]
        out: Series = [None] * len(years)
        for t in range(1, len(years)):
            e0, e1, gt = e[t - 1], e[t], g[t]
            if e0 is not None and e1 is not None and gt is not None and e0 > 0 and e1 > 0:
                out[t] = 100.0 * (math.log(e1) - math.log(e0) + math.log1p(gt / 100.0))
        rexp[c] = out
    levels["rexp"] = rexp
    return Data(years, countries, order, levels, breaks)


# ---------------------------------------------------------------------------
# Small numerics


def pearson_idx(a: Series, b: Series, idx: Sequence[tuple[int, int]]) -> float | None:
    """Pearson correlation of a[t] and b[s] over the index pairs (t, s)."""
    n = len(idx)
    if n < 3:
        return None
    xs = [cast(float, a[t]) for t, _ in idx]
    ys = [cast(float, b[s]) for _, s in idx]
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = syy = sxy = 0.0
    for x, y in zip(xs, ys, strict=True):
        dx, dy = x - mx, y - my
        sxx += dx * dx
        syy += dy * dy
        sxy += dx * dy
    if sxx <= 0 or syy <= 0:
        return None
    return max(-1.0, min(1.0, sxy / math.sqrt(sxx * syy)))


def lag_index(a: Series, b: Series, lag: int) -> list[tuple[int, int]]:
    """Index pairs (t, t - lag) where a[t] and b[t - lag] both exist."""
    n = len(a)
    return [
        (t, t - lag)
        for t in range(n)
        if 0 <= t - lag < n and a[t] is not None and b[t - lag] is not None
    ]


def corr_lag(a: Series, b: Series, lag: int) -> tuple[float | None, int]:
    idx = lag_index(a, b, lag)
    return pearson_idx(a, b, idx), len(idx)


def solve(matrix: list[list[float]], rhs: list[float]) -> list[float] | None:
    """Solve a small dense linear system by Gaussian elimination with partial pivoting."""
    n = len(rhs)
    m = [[*row, rhs[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[pivot][col]) < 1e-12:
            return None
        m[col], m[pivot] = m[pivot], m[col]
        for r in range(col + 1, n):
            f = m[r][col] / m[col][col]
            if f:
                for c in range(col, n + 1):
                    m[r][c] -= f * m[col][c]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (m[r][n] - sum(m[r][c] * x[c] for c in range(r + 1, n))) / m[r][r]
    return x


def invert(matrix: list[list[float]]) -> list[list[float]] | None:
    n = len(matrix)
    columns = []
    for j in range(n):
        e = [1.0 if i == j else 0.0 for i in range(n)]
        col = solve(matrix, e)
        if col is None:
            return None
        columns.append(col)
    return [[columns[j][i] for j in range(n)] for i in range(n)]


def ols(
    rows: Sequence[Sequence[float]], y: Sequence[float]
) -> tuple[list[float], list[float]] | None:
    """Least squares coefficients and residuals for a small design."""
    k = len(rows[0])
    xtx = [[0.0] * k for _ in range(k)]
    xty = [0.0] * k
    for row, yi in zip(rows, y, strict=True):
        for i in range(k):
            ri = row[i]
            xty[i] += ri * yi
            for j in range(i, k):
                xtx[i][j] += ri * row[j]
    for i in range(k):
        for j in range(i):
            xtx[i][j] = xtx[j][i]
    beta = solve(xtx, xty)
    if beta is None:
        return None
    resid = [
        yi - sum(b * r for b, r in zip(beta, row, strict=True))
        for row, yi in zip(rows, y, strict=True)
    ]
    return beta, resid


def lag1(series: Series) -> float | None:
    """Lag-1 sample autocorrelation, mean-centred, full-sample denominator."""
    values = [v for v in series if v is not None]
    if len(values) < 5:
        return None
    mean = fmean(values)
    denom = sum((v - mean) ** 2 for v in values)
    if denom <= 0:
        return None
    num = 0.0
    for t in range(1, len(series)):
        a, b = series[t], series[t - 1]
        if a is not None and b is not None:
            num += (a - mean) * (b - mean)
    return num / denom


@dataclass(frozen=True, slots=True)
class ARFit:
    order: int
    intercept: float
    coefs: tuple[float, ...]
    residuals: tuple[float, ...]


def ar_rows(series: Series, p: int, start: int) -> tuple[list[list[float]], list[float]]:
    rows: list[list[float]] = []
    y: list[float] = []
    for t in range(max(p, start), len(series)):
        window = [series[t - j] for j in range(p + 1)]
        if all(v is not None for v in window):
            y.append(cast(float, window[0]))
            rows.append([1.0, *[cast(float, v) for v in window[1:]]])
    return rows, y


def fit_ar(series: Series, max_order: int) -> ARFit | None:
    """AR order by AIC on a common sample, then refit on all usable observations."""
    best: tuple[float, int] | None = None
    for p in range(max_order + 1):
        rows, y = ar_rows(series, p, max_order)
        if len(y) < p + 6:
            continue
        fit = ols(rows, y)
        if fit is None:
            continue
        rss = sum(e * e for e in fit[1])
        if rss <= 0:
            continue
        aic = len(y) * math.log(rss / len(y)) + 2 * (p + 1)
        if best is None or aic < best[0]:
            best = (aic, p)
    if best is None:
        return None
    p = best[1]
    rows, y = ar_rows(series, p, 0)
    fit = ols(rows, y)
    if fit is None:
        return None
    beta, resid = fit
    return ARFit(p, beta[0], tuple(beta[1:]), tuple(resid))


def ar_filter(series: Series, coefs: Sequence[float]) -> Series:
    """Apply the AR operator 1 - sum(phi_j L^j); the intercept is irrelevant for correlations."""
    p = len(coefs)
    out: Series = [None] * len(series)
    for t in range(p, len(series)):
        window = [series[t - j] for j in range(p + 1)]
        if all(v is not None for v in window):
            out[t] = cast(float, window[0]) - sum(
                c * cast(float, window[j + 1]) for j, c in enumerate(coefs)
            )
    return out


def surrogate(series: Series, fit: ARFit, rng: Random) -> Series:
    """AR-sieve surrogate: observed first values, then recursion with resampled residuals."""
    present = [t for t, v in enumerate(series) if v is not None]
    out: Series = [None] * len(series)
    if not present:
        return out
    first, last = present[0], present[-1]
    residuals = fit.residuals
    centre = fmean(residuals)
    centred = [e - centre for e in residuals]
    p = fit.order
    values: list[float] = []
    for t in range(first, last + 1):
        if len(values) < p:
            seed_value = series[t]
            values.append(float(seed_value) if seed_value is not None else fit.intercept)
            continue
        mean = fit.intercept + sum(c * values[-1 - j] for j, c in enumerate(fit.coefs))
        values.append(mean + centred[rng.randrange(len(centred))])
    for offset, t in enumerate(range(first, last + 1)):
        if series[t] is not None:
            out[t] = values[offset]
    return out


def linear_detrend(series: Series) -> Series:
    pts = [(t, v) for t, v in enumerate(series) if v is not None]
    out: Series = [None] * len(series)
    if len(pts) < 3:
        return out
    fit = ols([[1.0, float(t)] for t, _ in pts], [v for _, v in pts])
    if fit is None:
        return out
    for (t, _), e in zip(pts, fit[1], strict=True):
        out[t] = e
    return out


def difference(series: Series) -> Series:
    out: Series = [None] * len(series)
    for t in range(1, len(series)):
        a, b = series[t], series[t - 1]
        if a is not None and b is not None:
            out[t] = a - b
    return out


def year_demean(panel: Mapping[str, Series]) -> dict[str, Series]:
    """Subtract the cross-country mean of each year (over the countries observed that year)."""
    countries = list(panel)
    n = len(next(iter(panel.values())))
    out = {c: cast(Series, [None] * n) for c in countries}
    for t in range(n):
        values = [panel[c][t] for c in countries if panel[c][t] is not None]
        if len(values) < 2:
            continue
        mean = fmean(cast(list[float], values))
        for c in countries:
            v = panel[c][t]
            if v is not None:
                out[c][t] = v - mean
    return out


def bh(pvalues: Sequence[float], q: float) -> list[bool]:
    """Benjamini-Hochberg step-up decisions at false discovery rate q."""
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    cutoff = -1
    for rank, i in enumerate(order, start=1):
        if pvalues[i] <= q * rank / m:
            cutoff = rank
    keep = [False] * m
    for rank, i in enumerate(order, start=1):
        if rank <= cutoff:
            keep[i] = True
    return keep


def normal_two_sided(z: float) -> float:
    return 2.0 * (1.0 - NORMAL.cdf(abs(z)))


# Regularised incomplete beta and gamma (Numerical Recipes style) for F, t and chi-square tails.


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
        c = 1.0 + aa / c if abs(c) > 1e-300 else 1e300
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1.0 + aa / c if abs(c) > 1e-300 else 1e300
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 3e-14:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    front = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def f_sf(f: float, d1: float, d2: float) -> float:
    if f <= 0:
        return 1.0
    return betainc(d2 / 2.0, d1 / 2.0, d2 / (d2 + d1 * f))


def t_quantile(p: float, df: float) -> float:
    """Upper quantile of Student's t by bisection on the incomplete-beta CDF."""
    lo, hi = 0.0, 50.0
    for _ in range(200):
        mid = (lo + hi) / 2
        tail = 0.5 * betainc(df / 2.0, 0.5, df / (df + mid * mid))
        if tail > 1 - p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def chi2_sf(x: float, k: float) -> float:
    """Upper tail of the chi-square distribution via the regularised incomplete gamma function."""
    if x <= 0:
        return 1.0
    a, z = k / 2.0, x / 2.0
    if z < a + 1.0:
        term = total = 1.0 / a
        ap = a
        for _ in range(1000):
            ap += 1.0
            term *= z / ap
            total += term
            if abs(term) < abs(total) * 1e-15:
                break
        return max(0.0, 1.0 - total * math.exp(-z + a * math.log(z) - math.lgamma(a)))
    b = z + 1.0 - a
    c, d = 1e300, 1.0 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = b + an / c if abs(c) > 1e-300 else 1e300
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 3e-15:
            break
    return min(1.0, math.exp(-z + a * math.log(z) - math.lgamma(a)) * h)


# ---------------------------------------------------------------------------
# Transformations


def transform_panel(data: Data, config: Mapping[str, Any], kind: str) -> Panel:
    variables = cast(Mapping[str, Mapping[str, Any]], config["variables"])
    out: Panel = {}
    for key in data.order:
        out[key] = {}
        for c in data.countries:
            s = data.levels[key][c]
            if kind == "levels":
                out[key][c] = list(s)
            elif kind == "detrended":
                out[key][c] = linear_detrend(s)
            elif kind == "changes":
                out[key][c] = difference(s) if variables[key]["change"] == "difference" else list(s)
            else:
                raise ValueError(kind)
    return out


def country_view(panel: Panel, order: Sequence[str], country: str) -> list[Series]:
    return [panel[key][country] for key in order]


# ---------------------------------------------------------------------------
# Matrices


def unique_cells(nvar: int, lags: Sequence[int]) -> list[Cell]:
    return [(i, j, k) for i in range(nvar) for j in range(i + 1, nvar) for k in lags]


def cell_indices(series: Sequence[Series], cells: Sequence[Cell]) -> list[list[tuple[int, int]]]:
    return [lag_index(series[i], series[j], k) for i, j, k in cells]


def ordered_value(values: Mapping[Cell, float | None], i: int, j: int, k: int) -> float | None:
    """r for row i at t and column j at t - k, using r_ij(k) = r_ji(-k) for the lower triangle."""
    if i < j:
        return values.get((i, j, k))
    return values.get((j, i, -k))


def matrix_summary(
    values: Mapping[Cell, float | None], nvar: int, lags: Sequence[int], strong: float
) -> dict[str, Any]:
    """Median |r|, share of strong cells, similarity to the lag-0 matrix and argmax lag."""
    by_lag: dict[str, Any] = {}
    base = [ordered_value(values, i, j, 0) for i in range(nvar) for j in range(nvar) if i != j]
    for k in lags:
        cells = [ordered_value(values, i, j, k) for i in range(nvar) for j in range(nvar) if i != j]
        finite = [abs(v) for v in cells if v is not None]
        pairs = [
            (a, b) for a, b in zip(base, cells, strict=True) if a is not None and b is not None
        ]
        similarity = None
        if k != 0 and len(pairs) > 3:
            ax = [a for a, _ in pairs]
            bx = [b for _, b in pairs]
            similarity = pearson_idx(
                cast(Series, ax), cast(Series, bx), [(t, t) for t in range(len(ax))]
            )
        by_lag[str(k)] = {
            "median_abs": median(finite) if finite else None,
            "share_strong": sum(v >= strong for v in finite) / len(finite) if finite else None,
            "similarity_to_lag0": similarity,
        }
    argmax: dict[str, int] = defaultdict(int)
    for i in range(nvar):
        for j in range(i + 1, nvar):
            best = None
            for k in lags:
                v = values.get((i, j, k))
                if v is not None and (best is None or abs(v) > best[0]):
                    best = (abs(v), abs(k))
            if best is not None:
                argmax[str(best[1])] += 1
    return {"by_lag": by_lag, "argmax_abs_lag": dict(argmax)}


@dataclass
class InferenceTally:
    cells: int = 0
    naive: int = 0
    strong: int = 0
    bartlett: int = 0
    surrogate: int = 0
    bh: int = 0
    max_t: int = 0


def country_inference(
    series: Sequence[Series],
    cells: Sequence[Cell],
    config: Mapping[str, Any],
    rng: Random,
    hist_obs: list[int],
    hist_null: list[int],
) -> tuple[dict[Cell, float | None], InferenceTally, dict[Cell, float]]:
    """Observed cells and their flags under six rules; surrogates are independent AR sieves."""
    minimum = int(config["minimum_pairs"])
    strong = float(config["strong_threshold"])
    bins = int(config["histogram_bins"])
    indices = cell_indices(series, cells)
    observed: dict[Cell, float | None] = {}
    usable: list[int] = []
    for c, (cell, idx) in enumerate(zip(cells, indices, strict=True)):
        r = pearson_idx(series[cell[0]], series[cell[1]], idx) if len(idx) >= minimum else None
        observed[cell] = r
        if r is not None:
            usable.append(c)
            hist_obs[min(bins - 1, int(abs(r) * bins))] += 1
    fits = [fit_ar(s, int(config["ar_max_order"])) for s in series]
    phi = [lag1(s) for s in series]
    exceed = [0] * len(cells)
    sum_sq = [0.0] * len(cells)
    maxima: list[float] = []
    for _ in range(int(config["surrogates"])):
        fake = [
            surrogate(s, f, rng) if f is not None else cast(Series, [None] * len(s))
            for s, f in zip(series, fits, strict=True)
        ]
        biggest = 0.0
        for c in usable:
            cell = cells[c]
            r = pearson_idx(fake[cell[0]], fake[cell[1]], indices[c])
            if r is None:
                continue
            a = abs(r)
            sum_sq[c] += r * r
            hist_null[min(bins - 1, int(a * bins))] += 1
            if a >= abs(cast(float, observed[cell])):
                exceed[c] += 1
            biggest = max(biggest, a)
        maxima.append(biggest)
    maxima.sort()
    threshold = maxima[min(len(maxima) - 1, math.ceil(0.95 * len(maxima)) - 1)]
    tally = InferenceTally()
    pvals: list[float] = []
    zscores: dict[Cell, float] = {}
    b = int(config["surrogates"])
    for c in usable:
        cell = cells[c]
        r = cast(float, observed[cell])
        n = len(indices[c])
        tally.cells += 1
        tally.naive += abs(r) > 1.96 / math.sqrt(n)
        tally.strong += abs(r) >= strong
        a, bb = phi[cell[0]], phi[cell[1]]
        ab = min(0.98, (a or 0.0) * (bb or 0.0))
        se_b = math.sqrt((1 + ab) / (n * (1 - ab)))
        tally.bartlett += abs(r) > 1.96 * se_b
        tally.surrogate += (1 + exceed[c]) / (b + 1) < 0.05
        sd = math.sqrt(sum_sq[c] / b)
        z = r / sd if sd > 0 else 0.0
        zscores[cell] = z
        pvals.append(normal_two_sided(z))
        tally.max_t += abs(r) > threshold
    tally.bh = sum(bh(pvals, float(config["fdr_q"])))
    return observed, tally, zscores


# ---------------------------------------------------------------------------
# Cross-correlation functions


def mean_group(values: Sequence[float | None]) -> dict[str, float | int | None]:
    finite = [v for v in values if v is not None]
    if len(finite) < 3:
        return {"mean": None, "se": None, "countries": len(finite), "positive": None}
    return {
        "mean": fmean(finite),
        "se": pstdev(finite) * math.sqrt(len(finite) / (len(finite) - 1)) / math.sqrt(len(finite)),
        "countries": len(finite),
        "positive": sum(v > 0 for v in finite),
    }


def ccf_country(p: Series, o: Series, horizons: int, minimum: int) -> dict[int, float | None]:
    """corr(policy_t, outcome_{t+h}) for h in -H..H."""
    out: dict[int, float | None] = {}
    for h in range(-horizons, horizons + 1):
        r, n = corr_lag(p, o, -h)
        out[h] = r if n >= minimum else None
    return out


def haugh(p: Series, o: Series, max_order: int, max_lag: int) -> dict[str, float] | None:
    """Haugh's test: prewhiten each series by its own AR, then n * sum of squared residual CCFs."""
    fp, fo = fit_ar(p, max_order), fit_ar(o, max_order)
    if fp is None or fo is None:
        return None
    wp, wo = ar_filter(p, fp.coefs), ar_filter(o, fo.coefs)
    stat = 0.0
    for h in range(-max_lag, max_lag + 1):
        r, n = corr_lag(wp, wo, -h)
        if r is None or n < 10:
            return None
        stat += n * r * r
    dof = 2 * max_lag + 1
    return {"statistic": stat, "dof": dof, "p": chi2_sf(stat, dof)}


def prewhiten_pair(p: Series, o: Series, max_order: int) -> tuple[Series, Series] | None:
    fit = fit_ar(p, max_order)
    if fit is None:
        return None
    return ar_filter(p, fit.coefs), ar_filter(o, fit.coefs)


# ---------------------------------------------------------------------------
# Granger: Dumitrescu and Hurlin


def granger_country(
    x: Series, y: Series, k: int, z: Series | None = None
) -> tuple[float, int, float] | None:
    """Wald statistic (K times F) for x not Granger-causing y, residual dof and F p-value.

    With z, both regressions also include K lags of z (a conditional Granger test).
    """
    rows_u: list[list[float]] = []
    rows_r: list[list[float]] = []
    target: list[float] = []
    for t in range(k, len(y)):
        lags_y = [y[t - j] for j in range(1, k + 1)]
        lags_x = [x[t - j] for j in range(1, k + 1)]
        lags_z = [z[t - j] for j in range(1, k + 1)] if z is not None else []
        if y[t] is None or any(v is None for v in lags_y + lags_x + lags_z):
            continue
        ly = [cast(float, v) for v in lags_y]
        lx = [cast(float, v) for v in lags_x]
        lz = [cast(float, v) for v in lags_z]
        rows_u.append([1.0, *ly, *lz, *lx])
        rows_r.append([1.0, *ly, *lz])
        target.append(cast(float, y[t]))
    n = len(target)
    if not rows_u:
        return None
    dof = n - len(rows_u[0])
    if dof < 6:
        return None
    fu, fr = ols(rows_u, target), ols(rows_r, target)
    if fu is None or fr is None:
        return None
    rss_u = sum(e * e for e in fu[1])
    rss_r = sum(e * e for e in fr[1])
    if rss_u <= 0:
        return None
    f = ((rss_r - rss_u) / k) / (rss_u / dof)
    return k * f, dof, f_sf(f, k, dof)


def dumitrescu_hurlin(
    panel_x: Mapping[str, Series],
    panel_y: Mapping[str, Series],
    countries: Sequence[str],
    k: int,
    panel_z: Mapping[str, Series] | None = None,
) -> dict[str, Any]:
    """Dumitrescu-Hurlin Z-tilde with exact moments of K times F(K, d) for each country's d."""
    stats: list[tuple[float, int, float]] = []
    for c in countries:
        result = granger_country(
            panel_x[c], panel_y[c], k, panel_z[c] if panel_z is not None else None
        )
        if result is not None:
            stats.append(result)
    n = len(stats)
    w_bar = fmean(w for w, _, _ in stats)
    expect = fmean(k * d / (d - 2) for _, d, _ in stats)
    variance = fmean(2 * k * d * d * (k + d - 2) / ((d - 2) ** 2 * (d - 4)) for _, d, _ in stats)
    z_tilde = math.sqrt(n) * (w_bar - expect) / math.sqrt(variance)
    return {
        "w_bar": w_bar,
        "z_tilde": z_tilde,
        "p": normal_two_sided(z_tilde),
        "countries": n,
        "countries_reject_5pc": sum(p < 0.05 for _, _, p in stats),
    }


# ---------------------------------------------------------------------------
# Local projections with two-way fixed effects and country-clustered errors


def two_way_demean(
    columns: list[list[float]], units: Sequence[str], periods: Sequence[int], year_effects: bool
) -> list[list[float]]:
    """Alternating projections onto unit and period means for an unbalanced sample."""
    out = [col[:] for col in columns]
    for col in out:
        for _ in range(2000):
            change = 0.0
            for groups in [units] + ([periods] if year_effects else []):
                sums: dict[Any, float] = defaultdict(float)
                counts: dict[Any, int] = defaultdict(int)
                for g, v in zip(groups, col, strict=True):
                    sums[g] += v
                    counts[g] += 1
                for i, g in enumerate(groups):
                    m = sums[g] / counts[g]
                    col[i] -= m
                    change = max(change, abs(m))
            if change < 1e-11 or not year_effects:
                break
    return out


def local_projection(
    x: Mapping[str, Series],
    y_level: Mapping[str, Series],
    dy: Mapping[str, Series],
    countries: Sequence[str],
    horizons: int,
    lags: int,
    *,
    year_effects: bool = True,
    controls: bool = True,
) -> list[dict[str, float | int]]:
    """beta_h from (Y_{t+h} - Y_{t-1}) on x_t, lagged x and dy, country and year fixed effects."""
    results: list[dict[str, float | int]] = []
    for h in range(horizons + 1):
        units: list[str] = []
        periods: list[int] = []
        target: list[float] = []
        regs: list[list[float]] = []
        for c in countries:
            xs, ys, ds = x[c], y_level[c], dy[c]
            n = len(xs)
            for t in range(max(lags, 1), n - h):
                needed = [xs[t], ys[t + h], ys[t - 1]]
                if controls:
                    needed += [xs[t - j] for j in range(1, lags + 1)]
                    needed += [ds[t - j] for j in range(1, lags + 1)]
                if any(v is None for v in needed):
                    continue
                row = [cast(float, xs[t])]
                if controls:
                    row += [cast(float, xs[t - j]) for j in range(1, lags + 1)]
                    row += [cast(float, ds[t - j]) for j in range(1, lags + 1)]
                units.append(c)
                periods.append(t)
                target.append(cast(float, ys[t + h]) - cast(float, ys[t - 1]))
                regs.append(row)
        k = len(regs[0])
        cols = [[r[j] for r in regs] for j in range(k)]
        demeaned = two_way_demean([target, *cols], units, periods, year_effects)
        yd, xd = demeaned[0], demeaned[1:]
        rows = [[xd[j][i] for j in range(k)] for i in range(len(yd))]
        fit = ols(rows, yd)
        if fit is None:
            continue
        beta, resid = fit
        xtx = [[sum(r[a] * r[b] for r in rows) for b in range(k)] for a in range(k)]
        inv = invert(xtx)
        if inv is None:
            continue
        meat = [[0.0] * k for _ in range(k)]
        by_unit: dict[str, list[float]] = defaultdict(lambda width=k: [0.0] * width)
        for r, e, u in zip(rows, resid, units, strict=True):
            score = by_unit[u]
            for a in range(k):
                score[a] += r[a] * e
        for score in by_unit.values():
            for a in range(k):
                for b in range(k):
                    meat[a][b] += score[a] * score[b]
        g = len(by_unit)
        nobs = len(yd)
        absorbed = g + (len(set(periods)) - 1 if year_effects else 0)
        scale = g / (g - 1) * (nobs - 1) / (nobs - k - absorbed)
        v00 = sum(inv[0][a] * meat[a][b] * inv[b][0] for a in range(k) for b in range(k)) * scale
        se = math.sqrt(max(v00, 0.0))
        tcrit = t_quantile(0.975, g - 1)
        results.append(
            {
                "h": h,
                "beta": beta[0],
                "se": se,
                "lower": beta[0] - tcrit * se,
                "upper": beta[0] + tcrit * se,
                "nobs": nobs,
                "clusters": g,
            }
        )
    return results


def cumulative_log_gdp(growth: Mapping[str, Series]) -> dict[str, Series]:
    """100 times the cumulative log real GDP index; differences give cumulative growth."""
    out: dict[str, Series] = {}
    for c, g in growth.items():
        level: Series = [None] * len(g)
        acc: float | None = None
        for t, v in enumerate(g):
            if v is None:
                acc = None
                continue
            acc = (acc if acc is not None else 0.0) + 100.0 * math.log1p(v / 100.0)
            level[t] = acc
        # The index is anchored at the year before the first observed growth rate.
        first = next((t for t, v in enumerate(g) if v is not None), None)
        if first is not None and first > 0:
            level[first - 1] = 0.0
        out[c] = level
    return out


def cumulative_sum(rates: Mapping[str, Series]) -> dict[str, Series]:
    out: dict[str, Series] = {}
    for c, g in rates.items():
        level: Series = [None] * len(g)
        acc: float | None = None
        for t, v in enumerate(g):
            if v is None:
                acc = None
                continue
            acc = (acc if acc is not None else 0.0) + v
            level[t] = acc
        first = next((t for t, v in enumerate(g) if v is not None), None)
        if first is not None and first > 0:
            level[first - 1] = 0.0
        out[c] = level
    return out


# ---------------------------------------------------------------------------
# Panel correlations for the debt and growth pair


def pooled_corr(
    pairs: Sequence[tuple[str, int, float, float]], mode: str
) -> tuple[float | None, int]:
    """Pooled, within-country or two-way demeaned correlation of (country, year, x, y) records."""
    units = [u for u, _, _, _ in pairs]
    periods = [t for _, t, _, _ in pairs]
    xs = [x for _, _, x, _ in pairs]
    ys = [y for _, _, _, y in pairs]
    if mode == "within":
        xs, ys = two_way_demean([xs, ys], units, periods, False)
    elif mode == "two_way":
        xs, ys = two_way_demean([xs, ys], units, periods, True)
    return pearson_idx(cast(Series, xs), cast(Series, ys), [(i, i) for i in range(len(xs))]), len(
        xs
    )


# ---------------------------------------------------------------------------
# Main analysis


def run(config: Mapping[str, Any], data: Data, seed: int) -> dict[str, Any]:
    order = data.order
    nvar = len(order)
    countries = data.countries
    variables = cast(Mapping[str, Mapping[str, Any]], config["variables"])
    lags = [int(k) for k in config["matrix_lags"]]
    dash_lags = [int(k) for k in config["dashboard_lags"]]
    strong = float(config["strong_threshold"])
    cells = unique_cells(nvar, lags)
    bins = int(config["histogram_bins"])
    results: dict[str, Any] = {
        "variables": {
            k: {"label": variables[k]["label"], "side": variables[k]["side"]} for k in order
        },
        "countries": countries,
        "years": [data.years[0], data.years[-1]],
        "unique_cells_per_country": len(cells),
    }

    # Coverage.
    coverage: dict[str, Any] = {}
    for key in order:
        counts = [sum(v is not None for v in data.levels[key][c]) for c in countries]
        coverage[key] = {
            "min_years": min(counts),
            "max_years": max(counts),
            "observations": sum(counts),
        }
    results["coverage"] = coverage
    results["unemployment_break_flags"] = {
        "total": sum(len(v) for v in data.breaks.values()),
        "by_year": {
            str(y): sum(y in v for v in data.breaks.values())
            for y in sorted({y for v in data.breaks.values() for y in v})
        },
    }

    transforms = ["levels", "detrended", "changes"]
    panels = {kind: transform_panel(data, config, kind) for kind in transforms}

    # 1-2. Persistence by variable and transformation.
    persistence: dict[str, Any] = {}
    for kind in transforms:
        persistence[kind] = {}
        for key in order:
            values = [lag1(panels[kind][key][c]) for c in countries]
            finite = sorted(v for v in values if v is not None)
            persistence[kind][key] = {
                "median": median(finite),
                "q25": finite[len(finite) // 4],
                "q75": finite[(3 * len(finite)) // 4],
                "min": finite[0],
                "max": finite[-1],
            }
    results["persistence"] = persistence

    # 1, 3, 5. Matrices, summaries and inference for each transformation.
    matrices: dict[str, Any] = {}
    histograms: dict[str, Any] = {}
    example: dict[str, Any] = {}
    observed_store: dict[str, dict[str, dict[Cell, float | None]]] = {}
    for kind in transforms:
        tallies: dict[str, InferenceTally] = {}
        summaries: dict[str, Any] = {}
        hist_obs = [0] * bins
        hist_null = [0] * bins
        observed_store[kind] = {}
        for c in countries:
            rng = Random(f"{seed}-{kind}-{c}")
            series = country_view(panels[kind], order, c)
            observed, tally, _ = country_inference(series, cells, config, rng, hist_obs, hist_null)
            observed_store[kind][c] = observed
            tallies[c] = tally
            summaries[c] = matrix_summary(observed, nvar, lags, strong)
        total = InferenceTally()
        for t in tallies.values():
            for field in ("cells", "naive", "strong", "bartlett", "surrogate", "bh", "max_t"):
                setattr(total, field, getattr(total, field) + getattr(t, field))
        shares = {
            field: getattr(total, field) / total.cells
            for field in ("naive", "strong", "bartlett", "surrogate", "bh", "max_t")
        }
        by_lag: dict[str, Any] = {}
        for k in lags:
            med = [summaries[c]["by_lag"][str(k)]["median_abs"] for c in countries]
            shr = [summaries[c]["by_lag"][str(k)]["share_strong"] for c in countries]
            sim = [summaries[c]["by_lag"][str(k)]["similarity_to_lag0"] for c in countries]
            sim_f = sorted(v for v in sim if v is not None)
            by_lag[str(k)] = {
                "median_abs_median": median(v for v in med if v is not None),
                "share_strong_mean": fmean(v for v in shr if v is not None),
                "similarity_median": median(sim_f) if sim_f else None,
                "similarity_q25": sim_f[len(sim_f) // 4] if sim_f else None,
                "similarity_q75": sim_f[(3 * len(sim_f)) // 4] if sim_f else None,
            }
        argmax: dict[str, int] = defaultdict(int)
        for c in countries:
            for key, value in summaries[c]["argmax_abs_lag"].items():
                argmax[key] += value
        matrices[kind] = {
            "cells_tested": total.cells,
            "flag_counts": {
                f: getattr(total, f)
                for f in ("naive", "strong", "bartlett", "surrogate", "bh", "max_t")
            },
            "flag_shares": shares,
            "by_lag": by_lag,
            "argmax_abs_lag": dict(argmax),
            "countries_with_any_max_t": sum(t.max_t > 0 for t in tallies.values()),
            "countries_with_any_bh": sum(t.bh > 0 for t in tallies.values()),
            "per_country_flag_shares": {
                c: {
                    f: getattr(t, f) / t.cells if t.cells else None
                    for f in ("naive", "strong", "bartlett", "surrogate", "bh", "max_t")
                }
                for c, t in tallies.items()
            },
        }
        histograms[kind] = {"observed": hist_obs, "null": hist_null}
        ex = config["example_country"]
        example[kind] = {
            "summary": summaries[ex],
            "matrix": {
                str(k): [
                    [
                        1.0
                        if i == j and k == 0
                        else (
                            corr_lag(panels[kind][order[i]][ex], panels[kind][order[i]][ex], k)[0]
                            if i == j
                            else ordered_value(observed_store[kind][ex], i, j, k)
                        )
                        for j in range(nvar)
                    ]
                    for i in range(nvar)
                ]
                for k in dash_lags
            },
        }
    results["matrices"] = matrices
    results["histograms"] = histograms
    results["example_country"] = {"country": config["example_country"], **example}

    # 3. Over-differencing: differencing two rates manufactures -c/2 at lags +/-1.
    over: dict[str, Any] = {}
    od_policy, od_outcome = config["over_differencing_pair"]
    base_changes = panels["changes"]
    for label, transform in (("changes", lambda s: s), ("differenced_again", difference)):
        values: dict[str, list[float | None]] = {"-1": [], "0": [], "1": []}
        for c in countries:
            p = transform(base_changes[od_policy][c])
            o = transform(base_changes[od_outcome][c])
            for h in (-1, 0, 1):
                r, n = corr_lag(p, o, -h)
                values[str(h)].append(r if n >= 15 else None)
        over[label] = {h: mean_group(v) for h, v in values.items()}
    results["over_differencing"] = over

    # 4. Prewhitening and cross-correlation functions for the focal pairs.
    changes = panels["changes"]
    demeaned = {key: year_demean(changes[key]) for key in order}
    horizons = int(config["ccf_horizons"])
    ccf_min = int(config["ccf_minimum_pairs"])
    max_order = int(config["ar_max_order"])
    focal: dict[str, Any] = {}
    for pair in config["focal_pairs"]:
        pkey, okey = pair["policy"], pair["outcome"]
        versions: dict[str, dict[str, dict[int, float | None]]] = {
            "levels": {},
            "changes": {},
            "prewhitened": {},
            "prewhitened_year_demeaned": {},
        }
        haugh_raw: list[dict[str, float]] = []
        haugh_dm: list[dict[str, float]] = []
        for c in countries:
            versions["levels"][c] = ccf_country(
                data.levels[pkey][c], data.levels[okey][c], horizons, ccf_min
            )
            p, o = changes[pkey][c], changes[okey][c]
            versions["changes"][c] = ccf_country(p, o, horizons, ccf_min)
            pw = prewhiten_pair(p, o, max_order)
            if pw is not None:
                versions["prewhitened"][c] = ccf_country(pw[0], pw[1], horizons, ccf_min)
            pd, od = demeaned[pkey][c], demeaned[okey][c]
            pwd = prewhiten_pair(pd, od, max_order)
            if pwd is not None:
                versions["prewhitened_year_demeaned"][c] = ccf_country(
                    pwd[0], pwd[1], horizons, ccf_min
                )
            hr = haugh(p, o, max_order, int(config["haugh_max_lag"]))
            if hr is not None:
                haugh_raw.append(hr)
            hd = haugh(pd, od, max_order, int(config["haugh_max_lag"]))
            if hd is not None:
                haugh_dm.append(hd)
        summary: dict[str, Any] = {"label": pair["label"], "policy": pkey, "outcome": okey}
        for name, per_country in versions.items():
            summary[name] = {
                str(h): mean_group([per_country[c][h] for c in per_country])
                for h in range(-horizons, horizons + 1)
            }
        for name, rows in (("haugh_changes", haugh_raw), ("haugh_year_demeaned", haugh_dm)):
            total = sum(r["statistic"] for r in rows)
            dof = sum(r["dof"] for r in rows)
            summary[name] = {
                "countries": len(rows),
                "countries_reject_5pc": sum(r["p"] < 0.05 for r in rows),
                "panel_statistic": total,
                "panel_dof": dof,
                "panel_p": chi2_sf(total, dof),
            }
        focal[pair["id"]] = summary
    results["focal_pairs"] = focal

    # 6a. Debt level and growth: pooled, within, two-way, mean-group, past versus future growth.
    debt_growth: dict[str, Any] = {}
    records: list[tuple[str, int, float, float]] = []
    future: list[tuple[str, int, float, float]] = []
    past: list[tuple[str, int, float, float]] = []
    per_country: list[float | None] = []
    for c in countries:
        d, g = data.levels["debt"][c], data.levels["gdp"][c]
        for t in range(len(d)):
            if d[t] is not None and g[t] is not None:
                records.append((c, t, cast(float, d[t]), cast(float, g[t])))
            ahead = [g[t + s] for s in (1, 2, 3) if t + s < len(g)]
            if d[t] is not None and len(ahead) == 3 and all(v is not None for v in ahead):
                future.append((c, t, cast(float, d[t]), fmean(cast(list[float], ahead))))
            behind = [g[t - s] for s in (1, 2, 3) if t - s >= 0]
            if d[t] is not None and len(behind) == 3 and all(v is not None for v in behind):
                past.append((c, t, cast(float, d[t]), fmean(cast(list[float], behind))))
        per_country.append(corr_lag(d, g, 0)[0])
    for mode in ("pooled", "within", "two_way"):
        r, n = pooled_corr(records, mode)
        rf, nf = pooled_corr(future, mode)
        rp, np_ = pooled_corr(past, mode)
        debt_growth[mode] = {
            "same_year": r,
            "n": n,
            "future_3y_growth": rf,
            "n_future": nf,
            "past_3y_growth": rp,
            "n_past": np_,
        }
    debt_growth["mean_group_same_year"] = mean_group(per_country)
    results["debt_growth_levels"] = debt_growth

    # 6b. Cross-sectional dependence of each changed series.
    csd: dict[str, Any] = {}
    for key in order:
        rhos: list[tuple[float, int]] = []
        for a in range(len(countries)):
            for b in range(a + 1, len(countries)):
                r, n = corr_lag(changes[key][countries[a]], changes[key][countries[b]], 0)
                if r is not None and n >= 10:
                    rhos.append((r, n))
        cd = math.sqrt(2.0 / (len(countries) * (len(countries) - 1))) * sum(
            math.sqrt(n) * r for r, n in rhos
        )
        csd[key] = {"mean_pairwise_corr": fmean(r for r, _ in rhos), "cd": cd, "pairs": len(rhos)}
    results["cross_sectional_dependence"] = csd
    shock_years: dict[str, Any] = {}
    for year in config["shock_years"]:
        t = year - data.years[0]
        spend = [data.levels["rexp"][c][t] for c in countries]
        growth = [data.levels["gdp"][c][t] for c in countries]
        shock_years[str(year)] = {
            "real_spending_up": sum(v is not None and v > 0 for v in spend),
            "gdp_down": sum(v is not None and v < 0 for v in growth),
            "countries": sum(v is not None for v in growth),
        }
    results["shock_years"] = shock_years

    # 6c. Leave-one-year-out influence on mean-group correlations at h = 0 and 1.
    loyo: dict[str, Any] = {}
    first_year = data.years[0]
    for pair in config["focal_pairs"]:
        pkey, okey = pair["policy"], pair["outcome"]
        entry: dict[str, Any] = {}
        for h in (0, 1):

            def mg(drop: set[int], h: int = h, pkey: str = pkey, okey: str = okey) -> float | None:
                vals: list[float | None] = []
                for c in countries:
                    p, o = changes[pkey][c], changes[okey][c]
                    idx = [
                        (t, s)
                        for t, s in lag_index(p, o, -h)
                        if first_year + t not in drop and first_year + s not in drop
                    ]
                    vals.append(pearson_idx(p, o, idx) if len(idx) >= ccf_min else None)
                return cast(float | None, mean_group(vals)["mean"])

            base = mg(set())
            singles = {str(y): mg({y}) for y in data.years[1:]}
            shifts = {
                y: cast(float, v) - cast(float, base) for y, v in singles.items() if v is not None
            }
            worst = max(shifts, key=lambda y: abs(shifts[y]))
            entry[str(h)] = {
                "baseline": base,
                "drop_each_year": singles,
                "largest_shift_year": int(worst),
                "largest_shift": shifts[worst],
                "named_drops": {
                    "+".join(str(y) for y in drop): mg(set(drop)) for drop in config["loyo_drops"]
                },
            }
        loyo[pair["id"]] = entry
    results["leave_one_year_out"] = loyo

    # Unemployment breaks: the benefits-unemployment CCF without changes across a flagged break.
    une_clean = {
        c: [
            None if (first_year + t) in data.breaks[c] else v
            for t, v in enumerate(changes["une"][c])
        ]
        for c in countries
    }
    ben_break: dict[str, Any] = {}
    for label, panel_une in (("all_years", changes["une"]), ("without_break_years", une_clean)):
        ben_break[label] = {
            str(h): mean_group(
                [ccf_country(changes["ben"][c], panel_une[c], 1, ccf_min)[h] for c in countries]
            )
            for h in (-1, 0, 1)
        }
    results["unemployment_breaks_robustness"] = ben_break

    # 7. Dumitrescu-Hurlin in both directions, changes and year-demeaned changes.
    k = int(config["granger_lags"])
    granger: dict[str, Any] = {}
    for pair in config["focal_pairs"]:
        pkey, okey = pair["policy"], pair["outcome"]
        granger[pair["id"]] = {
            "policy_to_outcome": dumitrescu_hurlin(changes[pkey], changes[okey], countries, k),
            "outcome_to_policy": dumitrescu_hurlin(changes[okey], changes[pkey], countries, k),
            "policy_to_outcome_year_demeaned": dumitrescu_hurlin(
                demeaned[pkey], demeaned[okey], countries, k
            ),
            "outcome_to_policy_year_demeaned": dumitrescu_hurlin(
                demeaned[okey], demeaned[pkey], countries, k
            ),
        }
    results["granger"] = granger

    # Common driver: leads from fiscal ratios to unemployment, raw and conditional on GDP growth.
    driver = config["common_driver"]
    zkey = driver["variable"]
    conditional: dict[str, Any] = {}
    for pkey in driver["policies"]:
        okey = driver["outcome"]
        entry = {}
        for label, panel in (("changes", changes), ("year_demeaned", demeaned)):
            raw: list[float | None] = []
            part: list[float | None] = []
            for c in countries:
                p, o, z = panel[pkey][c], panel[okey][c], panel[zkey][c]
                rows: list[list[float]] = []
                pv: list[float] = []
                ov: list[float] = []
                for t in range(1, len(p) - 1):
                    vals = [p[t], o[t + 1], z[t - 1], z[t], z[t + 1]]
                    if any(v is None for v in vals):
                        continue
                    pv.append(cast(float, p[t]))
                    ov.append(cast(float, o[t + 1]))
                    rows.append(
                        [1.0, cast(float, z[t - 1]), cast(float, z[t]), cast(float, z[t + 1])]
                    )
                if len(pv) < ccf_min:
                    raw.append(None)
                    part.append(None)
                    continue
                ident = [(i, i) for i in range(len(pv))]
                raw.append(pearson_idx(cast(Series, pv), cast(Series, ov), ident))
                fp, fo = ols(rows, pv), ols(rows, ov)
                if fp is None or fo is None:
                    part.append(None)
                    continue
                part.append(pearson_idx(cast(Series, fp[1]), cast(Series, fo[1]), ident))
            entry[label] = {
                "lead_one_year": mean_group(raw),
                "partial_on_driver": mean_group(part),
                "granger": dumitrescu_hurlin(panel[pkey], panel[okey], countries, k),
                "granger_conditional": dumitrescu_hurlin(
                    panel[pkey], panel[okey], countries, k, panel[zkey]
                ),
            }
        conditional[pkey] = entry
    results["common_driver"] = {
        "variable": zkey,
        "outcome": driver["outcome"],
        "pairs": conditional,
    }
    okun = []
    for c in countries:
        okun.append(ccf_country(changes[zkey][c], changes[driver["outcome"]][c], 1, ccf_min))
    results["common_driver"]["driver_to_outcome_ccf"] = {
        str(h): mean_group([v[h] for v in okun]) for h in (-1, 0, 1)
    }

    # 8. Local projections, both directions, three specifications.
    gdp_level = cumulative_log_gdp(data.levels["gdp"])
    rexp_level = cumulative_sum(data.levels["rexp"])
    lp_h, lp_l = int(config["lp_horizons"]), int(config["lp_lags"])

    def level_of(key: str) -> tuple[Mapping[str, Series], Mapping[str, Series]]:
        """Level whose t+h minus t-1 difference is the cumulative response, and its change."""
        if key == "gdp":
            return gdp_level, data.levels["gdp"]
        if key == "rexp":
            return rexp_level, data.levels["rexp"]
        return data.levels[key], changes[key]

    lp: dict[str, Any] = {}
    for pair in config["focal_pairs"]:
        pkey, okey = pair["policy"], pair["outcome"]
        if pkey == "exp":
            continue
        entry = {}
        for direction, shock, response in (
            ("policy_to_outcome", pkey, okey),
            ("outcome_to_policy", okey, pkey),
        ):
            y_level, dy = level_of(response)
            x = changes[shock]
            entry[direction] = {
                "baseline": local_projection(x, y_level, dy, countries, lp_h, lp_l),
                "no_year_effects": local_projection(
                    x, y_level, dy, countries, lp_h, lp_l, year_effects=False
                ),
                "no_lagged_controls": local_projection(
                    x, y_level, dy, countries, lp_h, lp_l, controls=False
                ),
            }
        lp[pair["id"]] = entry
    results["local_projections"] = lp

    # Leave-one-country-out influence on the pooled projections at a middle horizon.
    loco_h = int(config["lp_loco_horizon"])
    loco: dict[str, Any] = {}
    for pid, direction in config["lp_loco_pairs"]:
        pair = next(p for p in config["focal_pairs"] if p["id"] == pid)
        shock, response = (
            (pair["policy"], pair["outcome"])
            if direction == "policy_to_outcome"
            else (pair["outcome"], pair["policy"])
        )
        y_level, dy = level_of(response)
        entry = {}
        for spec, kwargs in (
            ("baseline", {}),
            ("no_year_effects", {"year_effects": False}),
            ("no_lagged_controls", {"controls": False}),
        ):
            full = cast(float, lp[pid][direction][spec][loco_h]["beta"])
            without = {}
            for c in countries:
                rows = local_projection(
                    changes[shock],
                    y_level,
                    dy,
                    [x for x in countries if x != c],
                    loco_h,
                    lp_l,
                    **cast(dict[str, bool], kwargs),
                )
                without[c] = rows[loco_h]["beta"]
            worst = max(without, key=lambda c: abs(cast(float, without[c]) - full))
            entry[spec] = {
                "horizon": loco_h,
                "all_countries": full,
                "most_influential_country": worst,
                "without_most_influential": without[worst],
                "range_without_one": [min(without.values()), max(without.values())],
            }
        loco[f"{pid}:{direction}"] = entry
    results["local_projection_leave_one_country_out"] = loco

    # 9. What survives: prewhitened, year-demeaned changes, mean-group r, Stouffer z and BH.
    final_order = int(config["final_ar_max_order"])
    surviving: dict[str, Any] = {}
    for label, source in (
        ("levels_raw", panels["levels"]),
        ("changes_raw", changes),
        ("final", demeaned),
    ):
        per_cell: dict[Cell, list[tuple[float, int]]] = defaultdict(list)
        for c in countries:
            series = country_view(source, order, c)
            if label == "final":
                white: list[Series] = []
                for s in series:
                    fit = fit_ar(s, final_order)
                    white.append(ar_filter(s, fit.coefs) if fit is not None else [None] * len(s))
                series = white
            for cell in cells:
                r, n = corr_lag(series[cell[0]], series[cell[1]], cell[2])
                if r is not None and n >= int(config["minimum_pairs"]):
                    per_cell[cell].append((r, n))
        rows = []
        for cell in cells:
            entries = per_cell.get(cell, [])
            if len(entries) < 5:
                continue
            z = sum(math.sqrt(n) * r for r, n in entries) / math.sqrt(len(entries))
            rows.append(
                {
                    "row": order[cell[0]],
                    "column": order[cell[1]],
                    "lag": cell[2],
                    "mean_r": fmean(r for r, _ in entries),
                    "z": z,
                    "p": normal_two_sided(z),
                    "countries": len(entries),
                    "same_sign": max(
                        sum(r > 0 for r, _ in entries), sum(r < 0 for r, _ in entries)
                    ),
                }
            )
        keep = bh([r["p"] for r in rows], float(config["fdr_q"]))
        for r, kept in zip(rows, keep, strict=True):
            r["significant"] = kept
            r["reading"] = reading(r["row"], r["column"], r["lag"], variables)
        sig = [r for r in rows if r["significant"]]
        by_reading: dict[str, int] = defaultdict(int)
        for r in sig:
            by_reading[r["reading"]] += 1
        surviving[label] = {
            "cells": len(rows),
            "significant": len(sig),
            "by_reading": dict(by_reading),
            "cells_detail": rows,
        }
    results["surviving"] = surviving
    return results


def reading(row: str, column: str, lag: int, variables: Mapping[str, Mapping[str, Any]]) -> str:
    """Direction of a cell: row at t against column at t - lag."""
    sr, sc = variables[row]["side"], variables[column]["side"]
    if sr == sc:
        return f"within {sr} block"
    if lag == 0:
        return "same year"
    column_earlier = lag > 0
    leader = sc if column_earlier else sr
    return "policy leads outcome" if leader == "policy" else "outcome leads policy"


# ---------------------------------------------------------------------------
# Figures

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, MUTED, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
SHORT_PAIRS = {
    "debt-gdp": "Debt ratio and growth",
    "bal-gdp": "Budget balance and growth",
    "ben-une": "Benefits and unemployment",
    "inv-gdp": "Public investment and growth",
    "exp-gdp": "Expenditure ratio and growth",
    "rexp-gdp": "Real spending and growth",
}
SOURCE = (
    "Eurostat (gov_10a_main, nama_10_gdp, prc_hicp_aind, lfsa_urgan, gov_10dd_edpt1), "
    "own calculations."
)


def _axes_style(axes: Any, profile: Any, grid: str = "y") -> None:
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
    colors_module = import_module("matplotlib.colors")
    diverging = colors_module.LinearSegmentedColormap.from_list(
        "blue-grey-red", ["#0e3d7e", "#519ced", "#efefef", "#f08a8a", "#9b2324"]
    )
    figures = output / "figures"
    figures.mkdir(exist_ok=True)
    order = list(config["order"])
    variables = cast(Mapping[str, Mapping[str, Any]], config["variables"])
    short = [str(variables[k]["short"]) for k in order]
    transforms = (
        ("levels", "Levels", BLUE),
        ("detrended", "Linear detrending", ORANGE),
        ("changes", "Changes", AQUA),
    )

    def new_figure(profile: FigureProfile) -> Any:
        return figure_module.Figure(
            figsize=(profile.width_inches, profile.height_inches),
            layout="constrained",
            facecolor="white",
        )

    def title(figure: Any, profile: FigureProfile, text: str) -> None:
        if profile.show_title:
            figure.suptitle(text, fontsize=profile.font_points + 2, color=INK, x=0.01, ha="left")

    # 1. The dashboard design on Portugal: levels at lag 0 and lag 3.
    ex = results["example_country"]
    meta = FigureMetadata(
        figure_id="dashboard-matrix-portugal",
        title="The dashboard design on Portugal: levels, no lag and three-year lag",
        caption=(
            "Pearson correlations between ten indicators in levels for Portugal, 1995-2025, "
            "pairwise-complete years. Row at year t, column at year t - k. The diagonal at k = 3 "
            "is each series' own three-year autocorrelation."
        ),
        alt_text=(
            "Two ten by ten heatmaps of correlations for Portugal, one with no lag and one with a "
            "three-year lag, with broadly similar colour patterns."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw_dashboard(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 2)
        image = None
        for ax, k in zip(axes, ("0", "3"), strict=True):
            m = ex["levels"]["matrix"][k]
            grid = [[(v if v is not None else float("nan")) for v in row] for row in m]
            image = ax.imshow(grid, cmap=diverging, vmin=-1, vmax=1)
            for i, row in enumerate(m):
                for j, v in enumerate(row):
                    if v is None:
                        continue
                    ax.text(
                        j,
                        i,
                        f"{v:.2f}".replace("0.", ".").replace("-.", "-."),
                        ha="center",
                        va="center",
                        fontsize=profile.font_points - 4,
                        color="white" if abs(v) >= 0.6 else INK,
                    )
            ax.set_xticks(range(len(short)), short, rotation=90, fontsize=profile.font_points - 2)
            ax.set_yticks(range(len(short)), short, fontsize=profile.font_points - 2)
            ax.tick_params(length=0, colors=MUTED)
            for spine in ax.spines.values():
                spine.set_visible(False)
            label = "No lag (k = 0)" if k == "0" else "Column three years earlier (k = 3)"
            ax.set_title(label, fontsize=profile.font_points, color=INK)
        bar = figure.colorbar(image, ax=list(axes), shrink=0.7, pad=0.02)
        bar.ax.tick_params(labelsize=profile.font_points - 2, colors=MUTED)
        bar.outline.set_visible(False)
        title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_dashboard, height_ratio=0.56)

    # 2. How much the lag changes the matrix.
    matrices = results["matrices"]
    meta = FigureMetadata(
        figure_id="lag-similarity",
        title="How much does the lag change the matrix?",
        caption=(
            "Correlation, across all ordered pairs of indicators, between the lag-0 matrix and the "
            "lag-k matrix of the same country. Line: median over 27 member states. Band: "
            "interquartile range. A value near 1 means the lagged matrix repeats the unlagged one."
        ),
        alt_text=(
            "Three lines falling with the lag. Levels stay high, near 0.85 at one year; changes "
            "fall to about 0.1 at one year."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw_similarity(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        ax = figure.subplots(1, 1)
        ks = [1, 2, 3]
        for key, label, colour in transforms:
            by = matrices[key]["by_lag"]
            med = [by[str(k)]["similarity_median"] for k in ks]
            lo = [by[str(k)]["similarity_q25"] for k in ks]
            hi = [by[str(k)]["similarity_q75"] for k in ks]
            ax.fill_between(ks, lo, hi, color=colour, alpha=0.15, lw=0)
            ax.plot(ks, med, color=colour, lw=2, marker="o", ms=6)
            ax.annotate(
                label,
                (ks[-1], med[-1]),
                xytext=(8, 0),
                textcoords="offset points",
                va="center",
                fontsize=profile.font_points - 1,
                color=INK,
            )
        ax.axhline(0, color=AXIS, lw=0.8)
        ax.set_xticks(ks, ["1 year", "2 years", "3 years"])
        ax.set_xlim(0.8, 3.9)
        ax.set_ylabel("Similarity to the lag-0 matrix")
        _axes_style(ax, profile)
        title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_similarity, height_ratio=0.5)

    # 3. Persistence by variable.
    pers = results["persistence"]
    meta = FigureMetadata(
        figure_id="persistence-by-variable",
        title="Lag-1 autocorrelation of each indicator, levels and changes",
        caption=(
            "Median over 27 member states (dot) and interquartile range (line) of the lag-1 "
            "autocorrelation, 1995-2025. Growth, inflation and real expenditure growth are rates, "
            "so they are the same series in both rows."
        ),
        alt_text=(
            "Dot plot: in levels, debt, unemployment, social benefits and revenue have "
            "autocorrelations near 0.8; in changes most fall near zero."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw_persistence(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        ax = figure.subplots(1, 1)
        ranked = sorted(order, key=lambda k: pers["levels"][k]["median"])
        for offset, (key, label, colour) in zip(
            (0.17, -0.17), (transforms[0], transforms[2]), strict=True
        ):
            for y, var in enumerate(ranked):
                p = pers[key][var]
                ax.plot([p["q25"], p["q75"]], [y + offset] * 2, color=colour, lw=2)
                ax.plot(
                    p["median"],
                    y + offset,
                    "o",
                    color=colour,
                    ms=7,
                    label=label if y == 0 else None,
                )
        ax.set_yticks(range(len(ranked)), [variables[v]["label"] for v in ranked])
        ax.axvline(0, color=AXIS, lw=0.8)
        ax.set_xlabel("Lag-1 autocorrelation")
        ax.legend(frameon=False, loc="lower right")
        _axes_style(ax, profile, grid="x")
        title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_persistence, height_ratio=0.62)

    # 4. Observed |r| against the persistence-matched null.
    hist = results["histograms"]
    bins = int(config["histogram_bins"])
    meta = FigureMetadata(
        figure_id="null-calibration",
        title="Observed correlations against unrelated series with the same persistence",
        caption=(
            "Distribution of |r| over all 315 unique cells (ten indicators, lags -3 to 3) and 27 "
            "member states, against the same cells computed on AR-sieve surrogates: each series "
            "regenerated independently with its own fitted autoregression, 499 times."
        ),
        alt_text=(
            "Two panels of overlaid distributions. The null is wider in levels than in changes; in "
            "both panels the observed distribution has more mass above |r| = 0.4 than the null."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw_null(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 2, sharey=True)
        centres = [(i + 0.5) / bins for i in range(bins)]
        for ax, key, label in zip(axes, ("levels", "changes"), ("Levels", "Changes"), strict=True):
            for series, colour, name in (
                (hist[key]["null"], MUTED, "Unrelated series (null)"),
                (hist[key]["observed"], BLUE, "Observed"),
            ):
                total = sum(series)
                dens = [v / total * bins for v in series]
                ax.step(centres, dens, where="mid", color=colour, lw=2, label=name)
            ax.set_title(label, fontsize=profile.font_points, color=INK)
            ax.set_xlabel("|r|")
            ax.set_xlim(0, 1)
            _axes_style(ax, profile)
        axes[0].set_ylabel("Density")
        axes[1].legend(frameon=False)
        title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_null, height_ratio=0.45)

    # 5. Share of cells flagged under six rules.
    rules = (
        ("naive", "Naive 5% rule, 1.96/√n"),
        ("strong", "|r| ≥ 0.7 highlight"),
        ("bartlett", "Bartlett AR(1) 5% rule"),
        ("surrogate", "Surrogate, pointwise 5%"),
        ("bh", "Benjamini-Hochberg, 5% FDR"),
        ("max_t", "Surrogate max-|r|, family-wise"),
    )
    meta = FigureMetadata(
        figure_id="flag-shares",
        title="Share of matrix cells declared 'significant', by rule and transformation",
        caption=(
            "Share of the 8,505 country-cells (27 member states, 315 unique cells each) flagged "
            "by each rule. The naive and Bartlett rules use normal critical values; the surrogate "
            "rules use 499 AR-sieve surrogates per country; Benjamini-Hochberg is applied within "
            "each country to p-values from surrogate standard deviations."
        ),
        alt_text=(
            "Grouped horizontal bars: the naive rule flags about a third of level cells; "
            "family-wise and false-discovery rules flag one to three per cent."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw_flags(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        ax = figure.subplots(1, 1)
        height = 0.26
        for offset, (key, label, colour) in zip((height, 0.0, -height), transforms, strict=True):
            shares = matrices[key]["flag_shares"]
            ys = [len(rules) - 1 - i + offset for i in range(len(rules))]
            ax.barh(
                ys,
                [100 * shares[r] for r, _ in rules],
                height=height * 0.9,
                color=colour,
                label=label,
            )
        ax.set_yticks([len(rules) - 1 - i for i in range(len(rules))], [lab for _, lab in rules])
        ax.axvline(5, color=MUTED, lw=1, ls=":")
        ax.text(5.3, len(rules) - 0.45, "5%", color=MUTED, fontsize=profile.font_points - 2)
        ax.set_xlabel("Cells flagged (%)")
        ax.legend(frameon=False, loc="lower right")
        _axes_style(ax, profile, grid="x")
        title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_flags, height_ratio=0.62)

    # 6. Cross-correlation functions for the focal pairs.
    focal = results["focal_pairs"]
    horizons = list(range(-int(config["ccf_horizons"]), int(config["ccf_horizons"]) + 1))
    meta = FigureMetadata(
        figure_id="ccf-focal-pairs",
        title="Cross-correlation functions, mean over 27 member states",
        caption=(
            "Mean over member states of corr(policy at t, outcome at t + h). Positive h: the "
            "policy series moves first. Changes: first differences of ratios, growth and inflation "
            "rates as they are. Prewhitened: both series filtered by the policy series' own AR "
            "model. Band: ±1.96 standard errors across countries for the last version."
        ),
        alt_text=(
            "Six small panels of lines across horizons -5 to 5. Most peaks sit at h = 0; removing "
            "year means shrinks the balance and growth peak most."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw_ccf(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(2, 3, sharex=True, sharey=True)
        versions = (
            ("changes", "Changes", BLUE),
            ("prewhitened", "Prewhitened", ORANGE),
            ("prewhitened_year_demeaned", "Prewhitened, year means removed", AQUA),
        )
        for ax, pair in zip(axes.flat, config["focal_pairs"], strict=True):
            f = focal[pair["id"]]
            for key, label, colour in versions:
                ys = [f[key][str(h)]["mean"] for h in horizons]
                ax.plot(horizons, ys, color=colour, lw=1.8, marker="o", ms=3, label=label)
            last = f["prewhitened_year_demeaned"]
            lo = [last[str(h)]["mean"] - 1.96 * last[str(h)]["se"] for h in horizons]
            hi = [last[str(h)]["mean"] + 1.96 * last[str(h)]["se"] for h in horizons]
            ax.fill_between(horizons, lo, hi, color=AQUA, alpha=0.15, lw=0)
            ax.axhline(0, color=AXIS, lw=0.8)
            ax.axvline(0, color=AXIS, lw=0.6, ls=":")
            ax.set_title(SHORT_PAIRS[pair["id"]], fontsize=profile.font_points - 1, color=INK)
            _axes_style(ax, profile)
        for ax in axes[1]:
            ax.set_xlabel("h (policy leads if h > 0)")
        for ax in axes[:, 0]:
            ax.set_ylabel("Mean correlation")
        handles, labels = axes[0, 0].get_legend_handles_labels()
        figure.legend(
            handles,
            labels,
            loc="outside lower center",
            ncol=3,
            frameon=False,
            fontsize=profile.font_points - 1,
        )
        title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_ccf, height_ratio=0.72)

    # 7. Common shocks: cross-sectional dependence and single-year influence.
    csd = results["cross_sectional_dependence"]
    loyo = results["leave_one_year_out"]
    meta = FigureMetadata(
        figure_id="common-shocks",
        title="Common European shocks and single influential years",
        caption=(
            "Left: mean pairwise correlation across member states of each indicator's changes. "
            "Right: mean-group same-year correlation of four pairs when each year from 1996 to "
            "2025 is dropped in turn (grey dots), with 2009 and 2020 marked; vertical line: all "
            "years."
        ),
        alt_text=(
            "Left: bars showing inflation and growth changes correlate across countries at about "
            "0.6. Right: dots per pair; dropping 2020 moves the balance and growth correlation "
            "most."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw_common(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        left, right = figure.subplots(1, 2, gridspec_kw={"width_ratios": [1, 1.2]})
        ranked = sorted(order, key=lambda k: csd[k]["mean_pairwise_corr"])
        left.barh(
            range(len(ranked)),
            [csd[k]["mean_pairwise_corr"] for k in ranked],
            color=BLUE,
            height=0.7,
        )
        left.set_yticks(range(len(ranked)), [variables[k]["label"] for k in ranked])
        left.set_xlabel("Mean correlation across countries")
        _axes_style(left, profile, grid="x")
        pairs = ["bal-gdp", "debt-gdp", "exp-gdp", "ben-une"]
        for y, pid in enumerate(pairs):
            e = loyo[pid]["0"]
            vals = [v for v in e["drop_each_year"].values() if v is not None]
            right.scatter(vals, [y] * len(vals), color=AXIS, s=18, zorder=2)
            right.plot([e["baseline"]] * 2, [y - 0.3, y + 0.3], color=INK, lw=1.5)
            for year, colour, marker in (("2009", BLUE, "s"), ("2020", ORANGE, "D")):
                right.scatter(
                    [e["drop_each_year"][year]],
                    [y],
                    color=colour,
                    s=48,
                    marker=marker,
                    zorder=3,
                    label=f"Without {year}" if y == 0 else None,
                )
        right.set_yticks(range(len(pairs)), [SHORT_PAIRS[p] for p in pairs])
        right.axvline(0, color=AXIS, lw=0.8)
        right.set_xlabel("Mean same-year r, changes")
        right.legend(frameon=False, loc="center")
        _axes_style(right, profile, grid="x")
        title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_common, height_ratio=0.5)

    # 8. Debt and growth: past and future growth.
    dg = results["debt_growth_levels"]
    meta = FigureMetadata(
        figure_id="debt-growth-direction",
        title="Debt ratios move with past growth, not with future growth",
        caption=(
            "Correlation between the gross debt ratio in year t and average real GDP growth over "
            "t - 3 to t - 1, in year t, and over t + 1 to t + 3, across all country-years "
            "(pooled), after removing country means (within) and after removing country and year "
            "means (two-way)."
        ),
        alt_text=(
            "Grouped bars. Past growth correlates near -0.4 to -0.5 with the debt ratio in all "
            "three versions; future growth correlates near zero once country means are removed."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw_debt(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        ax = figure.subplots(1, 1)
        modes = (
            ("pooled", "Pooled"),
            ("within", "Within country"),
            ("two_way", "Country and year"),
        )
        series = (
            ("past_3y_growth", "Growth over t-3 to t-1", BLUE),
            ("same_year", "Growth in t", ORANGE),
            ("future_3y_growth", "Growth over t+1 to t+3", AQUA),
        )
        width = 0.26
        for offset, (key, label, colour) in zip((-width, 0, width), series, strict=True):
            vals = [dg[m][key] for m, _ in modes]
            bars = ax.bar(
                [i + offset for i in range(len(modes))],
                vals,
                width=width * 0.9,
                color=colour,
                label=label,
            )
            for b, v in zip(bars, vals, strict=True):
                ax.annotate(
                    f"{v:+.2f}",
                    (b.get_x() + b.get_width() / 2, v),
                    xytext=(0, -12 if v < 0 else 3),
                    textcoords="offset points",
                    ha="center",
                    fontsize=profile.font_points - 2,
                    color=INK,
                )
        ax.axhline(0, color=AXIS, lw=0.8)
        ax.set_xticks(range(len(modes)), [m for _, m in modes])
        ax.set_ylabel("Correlation with debt ratio in t")
        figure.legend(
            loc="outside lower center", ncol=3, frameon=False, fontsize=profile.font_points - 1
        )
        _axes_style(ax, profile)
        title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_debt, height_ratio=0.5)

    # 9. Granger tests in both directions.
    gr = results["granger"]
    meta = FigureMetadata(
        figure_id="granger-both-directions",
        title="Dumitrescu-Hurlin Granger statistics in both directions",
        caption=(
            "Z-tilde statistics with two lags on changes with year means removed, 27 member "
            "states. Dashed lines at ±1.96. Each pair is tested from policy to outcome and from "
            "outcome to policy."
        ),
        alt_text=(
            "Dumbbell chart of six pairs; growth to real expenditure growth and both directions "
            "for debt exceed 1.96, benefits to unemployment also does."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw_granger(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        ax = figure.subplots(1, 1)
        pairs = [p["id"] for p in config["focal_pairs"]]
        for y, pid in enumerate(pairs):
            a = gr[pid]["policy_to_outcome_year_demeaned"]["z_tilde"]
            b = gr[pid]["outcome_to_policy_year_demeaned"]["z_tilde"]
            ax.plot([a, b], [y, y], color=AXIS, lw=2, zorder=1)
            ax.scatter(
                [a], [y], color=BLUE, s=60, zorder=2, label="Policy → outcome" if y == 0 else None
            )
            ax.scatter(
                [b],
                [y],
                color=ORANGE,
                s=60,
                zorder=2,
                marker="D",
                label="Outcome → policy" if y == 0 else None,
            )
        for x in (-1.96, 1.96):
            ax.axvline(x, color=MUTED, lw=1, ls="--")
        ax.axvline(0, color=AXIS, lw=0.8)
        ax.set_yticks(range(len(pairs)), [SHORT_PAIRS[p] for p in pairs])
        ax.set_xlabel("Z-tilde (standard normal under no Granger causality)")
        ax.set_xlim(-2.6, 6.6)
        figure.legend(
            loc="outside lower center", ncol=2, frameon=False, fontsize=profile.font_points - 1
        )
        _axes_style(ax, profile, grid="x")
        title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_granger, height_ratio=0.5)

    # 10. Local projections.
    lp = results["local_projections"]
    panels = (
        ("bal-gdp", "policy_to_outcome", "Budget balance change → cumulative GDP growth (pp)"),
        ("ben-une", "policy_to_outcome", "Benefits ratio change → unemployment (pp)"),
        ("debt-gdp", "policy_to_outcome", "Debt ratio change → cumulative GDP growth (pp)"),
        ("rexp-gdp", "outcome_to_policy", "GDP growth → cumulative real spending growth (pp)"),
    )
    meta = FigureMetadata(
        figure_id="local-projections",
        title="Local projections: three specifications, four relationships",
        caption=(
            "Cumulative response from t - 1 to t + h to a one-unit change at t. Baseline: country "
            "and year fixed effects, two lags of the shock and of the response's change, 95% "
            "intervals from country-clustered errors with t(26) critical values. Conditional "
            "associations, not policy effects."
        ),
        alt_text=(
            "Four panels of response paths over five years with three lines each; dropping "
            "lagged controls erases the debt and growth response, dropping year effects inflates "
            "the balance and growth response."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw_lp(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(2, 2, sharex=True)
        specs = (
            ("baseline", "Baseline", BLUE, "-"),
            ("no_year_effects", "No year effects", ORANGE, "--"),
            ("no_lagged_controls", "No lagged controls", AQUA, ":"),
        )
        for ax, (pid, direction, label) in zip(axes.flat, panels, strict=True):
            block = lp[pid][direction]
            for key, name, colour, style in specs:
                rows = block[key]
                hs = [r["h"] for r in rows]
                ax.plot(
                    hs,
                    [r["beta"] for r in rows],
                    color=colour,
                    lw=2,
                    ls=style,
                    marker="o",
                    ms=3,
                    label=name,
                )
                if key == "baseline":
                    ax.fill_between(
                        hs,
                        [r["lower"] for r in rows],
                        [r["upper"] for r in rows],
                        color=colour,
                        alpha=0.15,
                        lw=0,
                    )
            ax.axhline(0, color=AXIS, lw=0.8)
            ax.set_xticks(range(int(config["lp_horizons"]) + 1))
            ax.set_title(label, fontsize=profile.font_points - 1, color=INK)
            _axes_style(ax, profile)
        for ax in axes[1]:
            ax.set_xlabel("Horizon h (years)")
        handles, labels = axes[0, 0].get_legend_handles_labels()
        figure.legend(
            handles,
            labels,
            loc="outside lower center",
            ncol=3,
            frameon=False,
            fontsize=profile.font_points - 1,
        )
        title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_lp, height_ratio=0.72)

    # 11. What survives.
    final = results["surviving"]["final"]["cells_detail"]
    policies = [k for k in order if variables[k]["side"] == "policy"]
    outcomes = [k for k in order if variables[k]["side"] == "outcome"]
    hs = list(range(-3, 4))
    meta = FigureMetadata(
        figure_id="surviving-cells",
        title="What survives: policy and outcome cells after every correction",
        caption=(
            "Mean over member states of corr(policy at t, outcome at t + h) after taking changes, "
            "removing year means and prewhitening each series by its own AR model. Numbers shown "
            "only where the panel z statistic passes Benjamini-Hochberg at 5% across all 315 "
            "cells. Positive h: policy moves first."
        ),
        alt_text=(
            "Heatmap with 21 policy-outcome pairs as rows and horizons -3 to 3 as columns; the "
            "largest surviving values sit at h = 0, others at negative h and at h = 1 for "
            "unemployment."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw_survivors(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        ax = figure.subplots(1, 1)
        lookup = {(r["row"], r["column"], r["lag"]): r for r in final}
        rows = [(p, o) for o in outcomes for p in policies]
        grid: list[list[float]] = []
        for p, o in rows:
            line = []
            for h in hs:
                cell = lookup.get((p, o, -h))
                line.append(cell["mean_r"] if cell and cell["significant"] else float("nan"))
            grid.append(line)
        image = ax.imshow(grid, cmap=diverging, vmin=-0.5, vmax=0.5, aspect="auto")
        for i, (p, o) in enumerate(rows):
            for j, h in enumerate(hs):
                cell = lookup.get((p, o, -h))
                if cell and cell["significant"]:
                    v = cell["mean_r"]
                    ax.text(
                        j,
                        i,
                        f"{v:+.2f}",
                        ha="center",
                        va="center",
                        fontsize=profile.font_points - 3,
                        color="white" if abs(v) > 0.3 else INK,
                    )
        ax.set_xticks(range(len(hs)), [f"{h:+d}" if h else "0" for h in hs])
        ax.set_yticks(
            range(len(rows)),
            [f"{variables[p]['short']} & {variables[o]['short']}" for p, o in rows],
            fontsize=profile.font_points - 2,
        )
        for boundary in (len(policies) - 0.5, 2 * len(policies) - 0.5):
            ax.axhline(boundary, color="white", lw=3)
        ax.set_xlabel("h (years; policy leads if h > 0)")
        ax.tick_params(length=0, colors=MUTED)
        for spine in ax.spines.values():
            spine.set_visible(False)
        bar = figure.colorbar(image, ax=ax, shrink=0.6, pad=0.02)
        bar.ax.tick_params(labelsize=profile.font_points - 2, colors=MUTED)
        bar.outline.set_visible(False)
        title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_survivors, height_ratio=0.95)


# ---------------------------------------------------------------------------
# Entry point


def main(
    argv: Sequence[str] | None = None,
    *,
    with_figures: bool = True,
    draw: Callable[[Path, Mapping[str, Any], Mapping[str, Any]], None] | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--registry-root", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20261208)
    parser.add_argument("--no-figures", action="store_true")
    args = parser.parse_args(argv)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    paths = verified_inputs(args.registry_root, config)
    data = load_data(config, paths)
    results = run(config, data, args.seed)
    results["inputs"] = {
        f"{dataset}/{name}": digest
        for dataset, files in config["registry_files"].items()
        for name, digest in files.items()
    }
    results["seed"] = args.seed
    output: Path = args.output_dir
    (output / "results").mkdir(parents=True, exist_ok=True)
    (output / "results" / "estimates.json").write_text(
        json.dumps(results, indent=2, sort_keys=True, default=_json_default) + "\n",
        encoding="utf-8",
    )
    with (output / "results" / "surviving_cells.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "version",
                "row",
                "column",
                "lag",
                "mean_r",
                "z",
                "p",
                "countries",
                "same_sign",
                "significant",
                "reading",
            ]
        )
        for version, block in results["surviving"].items():
            for r in block["cells_detail"]:
                writer.writerow(
                    [
                        version,
                        r["row"],
                        r["column"],
                        r["lag"],
                        f"{r['mean_r']:.6f}",
                        f"{r['z']:.6f}",
                        f"{r['p']:.6g}",
                        r["countries"],
                        r["same_sign"],
                        r["significant"],
                        r["reading"],
                    ]
                )
    if with_figures and not args.no_figures:
        (draw or draw_figures)(output, results, config)
    return 0


def _json_default(value: Any) -> Any:
    if isinstance(value, set):
        return sorted(value)
    raise TypeError(type(value))


if __name__ == "__main__":
    raise SystemExit(main())
