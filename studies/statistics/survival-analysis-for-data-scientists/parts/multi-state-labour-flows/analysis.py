"""Part 7: multi-state models, on moves between work, unemployment and inactivity.

python analysis.py --registry /path/to/data --output /path/to/new-dir

Reads two registry datasets pinned in inputs.json:

- cps-linked-labour-flows-2026-12-16: counts of US adults linked across months
  in the Current Population Survey public-use files (US public domain),
  January 2024 to September 2026, by labour force state: employed (E),
  unemployed (U) or not in the labour force (N). One-month links, three-month
  links, complete four-month paths, stocks and linkage rates.
- eurostat-lfsi-long-q-2026-12-16: Eurostat's quarter-on-quarter flows between
  the same three states from the EU Labour Force Survey.

The analysis covers ages 16 to 74. It estimates the monthly transition matrix
of a three-state Markov chain and its generator, tests the Chapman-Kolmogorov
prediction of three-month transitions and the first-order Markov property on
the four-month paths, fits a mover-stayer model and a mixture of two Markov
chains by the EM algorithm, measures how the chance of leaving unemployment
depends on its duration, and sets three-month US transitions against the EU's
quarterly flows. Standard library only. Every number goes to results.json.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
STATES = ("E", "U", "N")
AGES = ("16-19", "20-24", "25-54", "55-64", "65-74")
DURATIONS = ("00-04", "05-14", "15-26", "27-52", "53+")
PATHS = tuple(a + b + c + d for a in STATES for b in STATES for c in STATES for d in STATES)
EU_GEOS = ("EU27_2020", "DE", "FR", "IT", "ES", "PL", "NL", "SE")
EU_QUARTERS = tuple(f"{y}-Q{q}" for y in (2024, 2025, 2026) for q in (1, 2, 3, 4))[1:11]
EU_CODES = {"E": "EMP", "U": "UNE", "N": "INAC"}
EM_ITERATIONS = 100_000
EM_TOLERANCE = 1e-10
Z = 1.959963984540054

Matrix = list[list[float]]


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


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def kept(rows: Iterable[dict[str, str]]) -> list[dict[str, str]]:
    return [row for row in rows if row["age_band"] in AGES]


# ---------------------------------------------------------------- matrices


def identity() -> Matrix:
    return [[1.0 if i == j else 0.0 for j in range(3)] for i in range(3)]


def multiply(a: Matrix, b: Matrix) -> Matrix:
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def power(a: Matrix, n: int) -> Matrix:
    out = identity()
    for _ in range(n):
        out = multiply(out, a)
    return out


def logm(p: Matrix, terms: int = 400) -> Matrix:
    """Matrix logarithm by the series log(I + A), A = P - I.

    The series converges when every eigenvalue of A lies inside the unit disc.
    """
    a = [[p[i][j] - (1.0 if i == j else 0.0) for j in range(3)] for i in range(3)]
    out = [[0.0] * 3 for _ in range(3)]
    term = identity()
    for k in range(1, terms + 1):
        term = multiply(term, a)
        sign = 1.0 if k % 2 else -1.0
        for i in range(3):
            for j in range(3):
                out[i][j] += sign * term[i][j] / k
    return out


def expm(q: Matrix, terms: int = 60) -> Matrix:
    out = identity()
    term = identity()
    for k in range(1, terms + 1):
        term = [
            [sum(term[i][m] * q[m][j] for m in range(3)) / k for j in range(3)] for i in range(3)
        ]
        for i in range(3):
            for j in range(3):
                out[i][j] += term[i][j]
    return out


def stationary(p: Matrix) -> list[float]:
    """Stationary distribution of an irreducible three-state chain, by the power method."""
    pi = [1 / 3] * 3
    for _ in range(100_000):
        new = [sum(pi[i] * p[i][j] for i in range(3)) for j in range(3)]
        if max(abs(a - b) for a, b in zip(new, pi, strict=True)) < 1e-15:
            return new
        pi = new
    return pi


def normalise(counts: Mapping[tuple[str, str], float]) -> Matrix:
    out = []
    for a in STATES:
        total = sum(counts.get((a, b), 0.0) for b in STATES)
        out.append([counts.get((a, b), 0.0) / total if total else 0.0 for b in STATES])
    return out


def as_dict(m: Matrix, digits: int = 6) -> dict[str, dict[str, float]]:
    return {
        a: {b: round(m[i][j], digits) for j, b in enumerate(STATES)} for i, a in enumerate(STATES)
    }


def proportion(k: float, n: float) -> dict[str, float]:
    """Wilson 95% interval for k successes out of n."""
    if n <= 0:
        return {"share": float("nan"), "low": float("nan"), "high": float("nan"), "n": 0}
    p = k / n
    denominator = 1 + Z * Z / n
    centre = (p + Z * Z / (2 * n)) / denominator
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / denominator
    return {"share": p, "low": centre - half, "high": centre + half, "n": n}


def chi2_sf(x: float, df: int) -> float:
    """Upper tail of the chi-squared distribution (regularised upper incomplete gamma)."""
    a, z = df / 2.0, x / 2.0
    if z <= 0:
        return 1.0
    log_prefix = -z + a * math.log(z) - math.lgamma(a)
    if log_prefix < -745:
        return 0.0
    if z < a + 1:
        term = total = 1.0 / a
        n = a
        for _ in range(10_000):
            n += 1
            term *= z / n
            total += term
            if abs(term) < abs(total) * 1e-15:
                break
        return max(0.0, 1.0 - total * math.exp(log_prefix))
    b = z + 1 - a
    c = 1 / 1e-300
    d = 1 / b
    h = d
    for i in range(1, 10_000):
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
    return math.exp(log_prefix) * h


# ---------------------------------------------------------------- stocks and monthly flows


def stock_summary(stocks: list[dict[str, str]], flows: list[dict[str, str]]) -> dict[str, Any]:
    by_month: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    persons: dict[str, int] = defaultdict(int)
    for row in stocks:
        by_month[row["month"]][row["state"]] += float(row["weight_composite"])
        persons[row["month"]] += int(row["persons"])
    months = sorted(by_month)
    rates = {}
    for month in months:
        e, u, n = (by_month[month][s] for s in STATES)
        rates[month] = {
            "unemployment_rate": u / (e + u),
            "participation_rate": (e + u) / (e + u + n),
            "employment_share": e / (e + u + n),
            "persons": persons[month],
            "population_millions": (e + u + n) / 1e6,
        }
    pooled = {s: sum(by_month[m][s] for m in months) for s in STATES}
    total = sum(pooled.values())
    # Selection by linkage: unemployment rate of persons with a consistent one-month link,
    # against all eligible persons in the months in sample that can be linked.
    next_month = {m for m in months}
    linkable: dict[str, float] = defaultdict(float)
    for row in stocks:
        month, mis = row["month"], int(row["mis"])
        year, mo = int(month[:4]), int(month[5:])
        following = f"{year + mo // 12:04d}-{mo % 12 + 1:02d}"
        if mis in (4, 8) or following not in next_month:
            continue
        linkable[row["state"]] += float(row["weight_composite"])
    linked: dict[str, float] = defaultdict(float)
    for row in flows:
        linked[row["from_state"]] += float(row["weight_composite"])
    return {
        "months": len(months),
        "first_month": months[0],
        "last_month": months[-1],
        "by_month": rates,
        "pooled": {
            "shares": {s: pooled[s] / total for s in STATES},
            "unemployment_rate": pooled["U"] / (pooled["E"] + pooled["U"]),
            "participation_rate": (pooled["E"] + pooled["U"]) / total,
        },
        "unemployment_rate_range": [
            min(r["unemployment_rate"] for r in rates.values()),
            max(r["unemployment_rate"] for r in rates.values()),
        ],
        "linkage_selection": {
            "linkable_unemployment_rate": linkable["U"] / (linkable["E"] + linkable["U"]),
            "linked_unemployment_rate": linked["U"] / (linked["E"] + linked["U"]),
            "linkable_inactive_share": linkable["N"] / sum(linkable.values()),
            "linked_inactive_share": linked["N"] / sum(linked.values()),
        },
    }


def flow_counts(rows: Iterable[dict[str, str]], column: str | None) -> dict[tuple[str, str], float]:
    counts: dict[tuple[str, str], float] = defaultdict(float)
    for row in rows:
        value = float(row[column]) if column else float(row["persons"])
        counts[(row["from_state"], row["to_state"])] += value
    return counts


def monthly_matrix(flows: list[dict[str, str]]) -> dict[str, Any]:
    weighted = normalise(flow_counts(flows, "weight_composite"))
    longitudinal = normalise(flow_counts(flows, "weight_longitudinal"))
    counts = flow_counts(flows, None)
    unweighted = normalise(counts)
    totals = {a: sum(counts[(a, b)] for b in STATES) for a in STATES}
    intervals = {a: {b: proportion(counts[(a, b)], totals[a]) for b in STATES} for a in STATES}
    generator = logm(weighted)
    embeddable = all(generator[i][j] >= 0 for i in range(3) for j in range(3) if i != j)
    back = expm(generator)
    by_month: dict[str, dict[tuple[str, str], float]] = defaultdict(lambda: defaultdict(float))
    for row in flows:
        by_month[row["month"]][(row["from_state"], row["to_state"])] += float(
            row["weight_composite"]
        )
    series = {month: as_dict(normalise(c)) for month, c in sorted(by_month.items())}
    prime = [row for row in flows if row["age_band"] == "25-54"]
    return {
        "links": int(sum(counts.values())),
        "origin_persons": {a: int(totals[a]) for a in STATES},
        "weighted": as_dict(weighted),
        "longitudinal_weight": as_dict(longitudinal),
        "unweighted": as_dict(unweighted),
        "unweighted_intervals": {
            a: {b: {k: round(v, 6) for k, v in intervals[a][b].items()} for b in STATES}
            for a in STATES
        },
        "prime_age_25_54": as_dict(normalise(flow_counts(prime, "weight_composite"))),
        "stationary_unemployment_rate": (lambda s: s[1] / (s[0] + s[1]))(stationary(weighted)),
        "stationary_shares": dict(zip(STATES, stationary(weighted), strict=True)),
        "generator": {
            "per_month": as_dict(generator),
            "embeddable": embeddable,
            "check_max_abs_error": max(
                abs(back[i][j] - weighted[i][j]) for i in range(3) for j in range(3)
            ),
            "sojourn_months_continuous": {s: -1 / generator[i][i] for i, s in enumerate(STATES)},
            "sojourn_months_discrete": {s: 1 / (1 - weighted[i][i]) for i, s in enumerate(STATES)},
        },
        "series": series,
        "series_range": {
            f"{a}{b}": [
                min(series[m][a][b] for m in series),
                max(series[m][a][b] for m in series),
            ]
            for a, b in (("U", "E"), ("U", "N"), ("E", "U"), ("N", "U"), ("E", "N"), ("N", "E"))
        },
        "_matrix": weighted,
    }


def duration_dependence(flows: list[dict[str, str]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for band in (*DURATIONS, "unknown"):
        rows = [r for r in flows if r["from_state"] == "U" and r["u_duration"] == band]
        weights = flow_counts(rows, "weight_composite")
        counts = flow_counts(rows, None)
        total_w = sum(weights.values())
        total_n = sum(counts.values())
        if not total_n:
            continue
        out[band] = {
            "links": int(total_n),
            "weighted": {b: weights[("U", b)] / total_w for b in STATES},
            "intervals": {b: proportion(counts[("U", b)], total_n) for b in STATES},
        }
    return out


# ---------------------------------------------------------------- four-month paths


def path_counts(rows: Iterable[dict[str, str]]) -> dict[str, float]:
    counts: dict[str, float] = defaultdict(float)
    for row in rows:
        counts[row["path"]] += float(row["persons"])
    return counts


def path_statistics(dist: Mapping[str, float]) -> dict[str, Any]:
    """Monthly, three-month and second-order transitions implied by a distribution of paths."""
    step: dict[tuple[str, str], float] = defaultdict(float)
    span: dict[tuple[str, str], float] = defaultdict(float)
    triple: dict[tuple[str, str, str], float] = defaultdict(float)
    initial: dict[str, float] = defaultdict(float)
    for path, weight in dist.items():
        initial[path[0]] += weight
        for t in range(3):
            step[(path[t], path[t + 1])] += weight
        span[(path[0], path[3])] += weight
        for t in range(2):
            triple[(path[t], path[t + 1], path[t + 2])] += weight
    second = {}
    for h in STATES:
        for i in STATES:
            total = sum(triple[(h, i, j)] for j in STATES)
            second[f"{h}{i}"] = {
                j: (triple[(h, i, j)] / total if total else float("nan")) for j in STATES
            }
    return {
        "monthly": normalise(step),
        "three_month": normalise(span),
        "second_order": second,
        "triples": dict(triple),
        "initial": dict(initial),
    }


def markov_path_probabilities(alpha: Sequence[float], p: Matrix) -> dict[str, float]:
    index = {s: i for i, s in enumerate(STATES)}
    out = {}
    for path in PATHS:
        s = [index[c] for c in path]
        out[path] = alpha[s[0]] * p[s[0]][s[1]] * p[s[1]][s[2]] * p[s[2]][s[3]]
    return out


def mixture_path_probabilities(
    shares: Sequence[float], alphas: Sequence[Sequence[float]], matrices: Sequence[Matrix]
) -> dict[str, float]:
    out: dict[str, float] = defaultdict(float)
    for share, alpha, p in zip(shares, alphas, matrices, strict=True):
        for path, value in markov_path_probabilities(alpha, p).items():
            out[path] += share * value
    return dict(out)


def log_likelihood(counts: Mapping[str, float], probabilities: Mapping[str, float]) -> float:
    return sum(n * math.log(probabilities[path]) for path, n in counts.items() if n > 0)


def fit_mixture(
    counts: Mapping[str, float],
    starts: Sequence[tuple[Sequence[float], Sequence[Matrix]]],
    fixed: Sequence[bool],
) -> dict[str, Any]:
    """EM for a finite mixture of Markov chains on four-month paths.

    Each start gives class shares and transition matrices; a class marked fixed keeps
    its matrix (the identity, for the stayers of a mover-stayer model).
    """
    index = {s: i for i, s in enumerate(STATES)}
    paths = [p for p in PATHS if counts.get(p, 0) > 0]
    total = sum(counts[p] for p in paths)
    initial = [sum(counts[p] for p in paths if p[0] == s) / total for s in STATES]
    best: dict[str, Any] | None = None
    for shares0, matrices0 in starts:
        k = len(shares0)
        shares = list(shares0)
        matrices = [[row[:] for row in m] for m in matrices0]
        alphas = [initial[:] for _ in range(k)]
        previous = -math.inf
        iterations = 0
        while iterations < EM_ITERATIONS:
            iterations += 1
            resp: dict[str, list[float]] = {}
            loglik = 0.0
            for path in paths:
                s = [index[c] for c in path]
                parts = [
                    shares[c]
                    * alphas[c][s[0]]
                    * matrices[c][s[0]][s[1]]
                    * matrices[c][s[1]][s[2]]
                    * matrices[c][s[2]][s[3]]
                    for c in range(k)
                ]
                mass = sum(parts)
                loglik += counts[path] * math.log(mass)
                resp[path] = [part / mass for part in parts]
            if loglik - previous < EM_TOLERANCE:
                break
            previous = loglik
            for c in range(k):
                weight = sum(counts[p] * resp[p][c] for p in paths)
                shares[c] = weight / total
                alphas[c] = [
                    sum(counts[p] * resp[p][c] for p in paths if p[0] == s) / weight for s in STATES
                ]
                if fixed[c]:
                    continue
                moves = [[0.0] * 3 for _ in range(3)]
                for p in paths:
                    r = counts[p] * resp[p][c]
                    for t in range(3):
                        moves[index[p[t]]][index[p[t + 1]]] += r
                matrices[c] = [
                    [
                        moves[i][j] / sum(moves[i]) if sum(moves[i]) else (1.0 if i == j else 0.0)
                        for j in range(3)
                    ]
                    for i in range(3)
                ]
        fit = {
            "loglik": previous,
            "iterations": iterations,
            "shares": shares,
            "alphas": alphas,
            "matrices": matrices,
        }
        if best is None or fit["loglik"] > best["loglik"]:
            best = fit
    assert best is not None
    return best


def model_entry(
    name: str, counts: Mapping[str, float], probabilities: Mapping[str, float], parameters: int
) -> dict[str, Any]:
    total = sum(counts.values())
    loglik = log_likelihood(counts, probabilities)
    saturated = sum(n * math.log(n / total) for n in counts.values() if n > 0)
    g2 = 2 * (saturated - loglik)
    df = len(PATHS) - 1 - parameters
    stats = path_statistics({p: total * probabilities[p] for p in PATHS})
    return {
        "name": name,
        "parameters": parameters,
        "loglik": loglik,
        "aic": -2 * loglik + 2 * parameters,
        "bic": -2 * loglik + parameters * math.log(total),
        "g2_against_saturated": g2,
        "df": df,
        "p_value": chi2_sf(g2, df),
        "three_month": as_dict(stats["three_month"]),
        "monthly": as_dict(stats["monthly"]),
        "second_order": {
            k: {j: round(v, 6) for j, v in row.items()} for k, row in stats["second_order"].items()
        },
    }


def second_order_test(triples: Mapping[tuple[str, str, str], float]) -> dict[str, Any]:
    """Likelihood ratio test of a first-order against a second-order chain on the triples."""
    g2 = 0.0
    for i in STATES:
        pair_total = {j: sum(triples.get((h, i, j), 0.0) for h in STATES) for j in STATES}
        middle = sum(pair_total.values())
        for h in STATES:
            row = sum(triples.get((h, i, j), 0.0) for j in STATES)
            for j in STATES:
                n = triples.get((h, i, j), 0.0)
                if n > 0:
                    g2 += 2 * n * math.log((n / row) / (pair_total[j] / middle))
    df = 3 * 2 * 2
    return {"g2": g2, "df": df, "p_value": chi2_sf(g2, df)}


def path_analysis(rows: list[dict[str, str]]) -> dict[str, Any]:
    counts = path_counts(rows)
    total = sum(counts.values())
    observed = path_statistics(counts)
    triples = observed["triples"]
    p_hat = observed["monthly"]
    initial = [observed["initial"].get(s, 0.0) / total for s in STATES]

    markov = markov_path_probabilities(initial, p_hat)
    near_identity = [[0.9 * (i == j) + 0.1 * p_hat[i][j] for j in range(3)] for i in range(3)]
    spread = [[0.5 * p_hat[i][j] + 0.5 / 3 for j in range(3)] for i in range(3)]
    mover_stayer = fit_mixture(
        counts,
        [((0.5, 0.5), (identity(), p_hat)), ((0.8, 0.2), (identity(), spread))],
        fixed=(True, False),
    )
    two_chain = fit_mixture(
        counts,
        [
            ((0.7, 0.3), (near_identity, spread)),
            ((0.5, 0.5), (near_identity, p_hat)),
            ((0.9, 0.1), (p_hat, spread)),
        ],
        fixed=(False, False),
    )
    three_chain = fit_mixture(
        counts,
        [
            ((0.6, 0.3, 0.1), (near_identity, p_hat, spread)),
            ((0.4, 0.4, 0.2), (identity_mix(0.97, p_hat), identity_mix(0.8, p_hat), spread)),
        ],
        fixed=(False, False, False),
    )
    models = [
        model_entry("Markov chain", counts, markov, 2 + 6),
        model_entry(
            "Mover-stayer",
            counts,
            mixture_path_probabilities(
                mover_stayer["shares"], mover_stayer["alphas"], mover_stayer["matrices"]
            ),
            1 + 2 + 2 + 6,
        ),
        model_entry(
            "Mixture of two Markov chains",
            counts,
            mixture_path_probabilities(
                two_chain["shares"], two_chain["alphas"], two_chain["matrices"]
            ),
            1 + 4 + 12,
        ),
        model_entry(
            "Mixture of three Markov chains",
            counts,
            mixture_path_probabilities(
                three_chain["shares"], three_chain["alphas"], three_chain["matrices"]
            ),
            2 + 6 + 18,
        ),
    ]
    observed_three = observed["three_month"]
    span_counts: dict[tuple[str, str], float] = defaultdict(float)
    for path, n in counts.items():
        span_counts[(path[0], path[3])] += n
    span_intervals = {
        a: {
            b: proportion(span_counts[(a, b)], sum(span_counts[(a, c)] for c in STATES))
            for b in STATES
        }
        for a in STATES
    }
    stayers = {s: counts.get(s * 4, 0.0) for s in STATES}
    reversals = {
        "UNU_given_UN": observed["second_order"]["UN"]["U"],
        "NUN_given_NU": observed["second_order"]["NU"]["N"],
        "EUE_given_EU": observed["second_order"]["EU"]["E"],
        "UEU_given_UE": observed["second_order"]["UE"]["U"],
        "ENE_given_EN": observed["second_order"]["EN"]["E"],
        "NEN_given_NE": observed["second_order"]["NE"]["N"],
    }
    by_age = {}
    for band in AGES:
        subset = path_counts(r for r in rows if r["age_band"] == band)
        stats = path_statistics(subset)
        by_age[band] = {
            "persons": int(sum(subset.values())),
            "observed_three_month": as_dict(stats["three_month"]),
            "markov_three_month": as_dict(power(stats["monthly"], 3)),
        }
    return {
        "persons": int(total),
        "paths_present": sum(1 for p in PATHS if counts.get(p, 0) > 0),
        "initial": dict(zip(STATES, initial, strict=True)),
        "never_moved": {s: stayers[s] / total for s in STATES},
        "never_moved_total": sum(stayers.values()) / total,
        "monthly": as_dict(p_hat),
        "observed_three_month": as_dict(observed_three),
        "observed_three_month_intervals": {
            a: {b: {k: round(v, 6) for k, v in span_intervals[a][b].items()} for b in STATES}
            for a in STATES
        },
        "markov_three_month": as_dict(power(p_hat, 3)),
        "second_order_observed": {
            k: {j: round(v, 6) for j, v in row.items()}
            for k, row in observed["second_order"].items()
        },
        "second_order_counts": {
            f"{h}{i}": int(sum(triples.get((h, i, j), 0.0) for j in STATES))
            for h in STATES
            for i in STATES
        },
        "second_order_test": second_order_test(triples),
        "reversals": reversals,
        "models": models,
        "mover_stayer": describe_fit(mover_stayer, ("Stayers", "Movers")),
        "two_chain": describe_fit(two_chain, ("Slow chain", "Fast chain")),
        "three_chain": describe_fit(three_chain, ("Class 1", "Class 2", "Class 3"), by_share=True),
        "by_age": by_age,
    }


def identity_mix(weight: float, p: Matrix) -> Matrix:
    return [[weight * (i == j) + (1 - weight) * p[i][j] for j in range(3)] for i in range(3)]


def describe_fit(
    fit: Mapping[str, Any], names: Sequence[str], by_share: bool = False
) -> dict[str, Any]:
    if by_share:
        order = sorted(range(len(fit["shares"])), key=lambda c: -fit["shares"][c])
    else:
        order = sorted(
            range(len(fit["shares"])),
            key=lambda c: -sum(fit["matrices"][c][i][i] for i in range(3)),
        )
    classes = []
    for name, c in zip(names, order, strict=True):
        classes.append(
            {
                "name": name,
                "share": fit["shares"][c],
                "initial": dict(zip(STATES, fit["alphas"][c], strict=True)),
                "matrix": as_dict(fit["matrices"][c]),
            }
        )
    return {
        "loglik": fit["loglik"],
        "iterations": fit["iterations"],
        "converged": fit["iterations"] < EM_ITERATIONS,
        "classes": classes,
    }


# ---------------------------------------------------------------- US against EU


def quarterly_us(rows: list[dict[str, str]], monthly: Matrix) -> dict[str, Any]:
    weighted = normalise(flow_counts(rows, "weight_composite"))
    counts = flow_counts(rows, None)
    pi = stationary(weighted)
    origin = {
        a: sum(float(r["weight_composite"]) for r in rows if r["from_state"] == a) for a in STATES
    }
    return {
        "links": int(sum(counts.values())),
        "first_origin_month": min(r["month"] for r in rows),
        "last_origin_month": max(r["month"] for r in rows),
        "matrix": as_dict(weighted),
        "monthly_cubed": as_dict(power(monthly, 3)),
        "stationary_unemployment_rate": pi[1] / (pi[0] + pi[1]),
        "origin_unemployment_rate": origin["U"] / (origin["E"] + origin["U"]),
        "expected_unemployment_months": 3 / (1 - weighted[1][1]),
    }


def eurostat(path: Path) -> dict[str, Any]:
    document = json.loads(path.read_text(encoding="utf-8"))
    ids, size = document["id"], document["size"]
    index = {k: document["dimension"][k]["category"]["index"] for k in ids}
    values = document["value"]
    status = document.get("status", {})

    def cell(**key: str) -> tuple[float | None, str]:
        position = 0
        for name, extent in zip(ids, size, strict=True):
            position = position * extent + index[name][key[name]]
        value = values.get(str(position))
        return (None if value is None else float(value)), status.get(str(position), "")

    out: dict[str, Any] = {
        "updated": document.get("updated"),
        "quarters": list(EU_QUARTERS),
        "geos": {},
    }
    for geo in EU_GEOS:
        flows: dict[tuple[str, str], float] = defaultdict(float)
        missing = 0
        flags: set[str] = set()
        for quarter in EU_QUARTERS:
            for a in STATES:
                for b in STATES:
                    value, flag = cell(
                        freq="Q",
                        unit="THS_PER",
                        s_adj="SA",
                        wstatus=f"{EU_CODES[a]}_{EU_CODES[b]}",
                        sex="T",
                        geo=geo,
                        time=quarter,
                    )
                    if flag:
                        flags.add(flag)
                    if value is None:
                        missing += 1
                        continue
                    flows[(a, b)] += value
        if missing:
            out["geos"][geo] = {"missing_cells": missing}
            continue
        matrix = normalise(flows)
        pi = stationary(matrix)
        origin = {a: sum(flows[(a, b)] for b in STATES) for a in STATES}
        out["geos"][geo] = {
            "label": document["dimension"]["geo"]["category"]["label"][geo],
            "matrix": as_dict(matrix),
            "stationary_unemployment_rate": pi[1] / (pi[0] + pi[1]),
            "origin_unemployment_rate": origin["U"] / (origin["E"] + origin["U"]),
            "expected_unemployment_months": 3 / (1 - matrix[1][1]),
            "flags": sorted(flags),
        }
    return out


# ---------------------------------------------------------------- linkage


def linkage_summary(rows: list[dict[str, str]]) -> dict[str, Any]:
    out = {}
    for lag in ("1", "3"):
        subset = [r for r in rows if r["lag"] == lag]
        eligible = sum(int(r["eligible"]) for r in subset)
        found = sum(int(r["found"]) for r in subset)
        consistent = sum(int(r["consistent"]) for r in subset)
        out[f"lag_{lag}"] = {
            "eligible": eligible,
            "found": found,
            "consistent": consistent,
            "found_share": found / eligible,
            "consistent_share_of_found": consistent / found,
        }
    return out


def analyse(
    tables: Mapping[str, list[dict[str, str]]], profile: Mapping[str, Any], eu_path: Path
) -> dict[str, Any]:
    monthly_rows = kept(tables["monthly"])
    monthly = monthly_matrix(monthly_rows)
    matrix = monthly.pop("_matrix")
    paths = path_analysis(kept(tables["paths"]))
    quarterly = quarterly_us(kept(tables["quarterly"]), matrix)
    eu = eurostat(eu_path)
    totals = profile["totals"]
    return {
        "data": {
            "files_read": len(profile["files"]),
            "records_read": sum(f["records"] for f in profile["files"]),
            "eligible_person_months_16_plus": totals["eligible_person_months"],
            "not_collected": profile["not_collected"],
            "ages": list(AGES),
        },
        "linkage": linkage_summary(tables["linkage"]),
        "stocks": stock_summary(kept(tables["stocks"]), monthly_rows),
        "monthly": monthly,
        "duration": duration_dependence(monthly_rows),
        "paths": paths,
        "quarterly_us": quarterly,
        "eurostat": eu,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    inputs = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
    files = inputs["files"]

    def read(name: str) -> list[dict[str, str]]:
        return read_rows(verified(args.registry, files[name]))

    tables = {
        "monthly": read("monthly_flows"),
        "quarterly": read("quarterly_flows"),
        "paths": read("four_month_paths"),
        "stocks": read("stocks"),
        "linkage": read("linkage"),
    }
    profile = json.loads(verified(args.registry, files["profile"]).read_text(encoding="utf-8"))
    results = analyse(tables, profile, verified(args.registry, files["eurostat"]))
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
