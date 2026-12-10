"""Part 5: the 2025 rise in French property transfer duties, staggered across départements.

From 1 April 2025 each département could raise its registration duty on sales of
existing buildings from 4.50 % to 5 % (article 116 of the 2025 finance act), with
first-time buyers exempt. The rises took effect on 1 April, 1 May or 1 June 2025,
on 1 January 2026, or not at all. The analysis reads the registry's DVF aggregate
(single-dwelling sales by département, deed month, nature and type), either as the
curated platform table named in the runner's offline report (``--inputs``) or as the
registry CSV after its SHA-256 check (``--registry-root``), and runs the design
recorded in the study README: cohort-by-month differences against never-treated and
not-yet-treated départements, each outcome taken relative to its own
département-and-calendar-month mean over 2023 and 2024, with a cluster bootstrap over
départements.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import math
import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Any, cast

Panel = dict[str, dict[str, float]]
Sample = Mapping[str, Sequence[str]]
Rows = list[dict[str, str]]

#: Name of the curated DVF table in ``article-data.json`` and the runner's report.
INPUT_NAME = "dvf_aggregate"


# ---------------------------------------------------------------------------
# Calendar


def month_range(first: str, last: str) -> list[str]:
    """Inclusive list of months written YYYY-MM."""
    year, month = int(first[:4]), int(first[5:])
    end = (int(last[:4]), int(last[5:]))
    result: list[str] = []
    while (year, month) <= end:
        result.append(f"{year}-{month:02d}")
        month += 1
        if month == 13:
            year, month = year + 1, 1
    return result


def shift(month: str, k: int) -> str:
    """Month ``k`` months after ``month`` (negative for earlier)."""
    index = int(month[:4]) * 12 + int(month[5:]) - 1 + k
    return f"{index // 12}-{index % 12 + 1:02d}"


def months_between(start: str, end: str) -> int:
    """Number of months from ``start`` to ``end``."""
    return (int(end[:4]) - int(start[:4])) * 12 + int(end[5:]) - int(start[5:])


# ---------------------------------------------------------------------------
# Inputs


def verified_aggregate(path: Path, expected: str) -> list[dict[str, str]]:
    """Rows of the DVF aggregate, refused if its SHA-256 differs from the pin."""
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != expected:
        raise ValueError(f"{path.name}: SHA-256 {digest} differs from pinned {expected}")
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def registry_aggregate(registry_root: Path, config: Mapping[str, Any]) -> Rows:
    """Rows of the registry's DVF aggregate, after the SHA-256 check."""
    path = (
        registry_root
        / "datasets"
        / str(config["aggregate_dataset"])
        / "derived"
        / str(config["aggregate_file"])
    )
    return verified_aggregate(path, str(config["aggregate_sha256"]))


def as_csv_text(value: object) -> str:
    """Write a curated cell as the aggregate CSV's reader sees it: blank for null."""
    if value is None:
        return ""
    if isinstance(value, float):
        return repr(value)
    return str(value)


def read_parquet_rows(path: Path, columns: Sequence[str]) -> Rows:
    """Rows of the curated DVF table, in the shape of the aggregate CSV's rows.

    Every cell becomes text, nulls (suppressed statistics) become blanks, and
    numbers are written so that ``float`` reads back the stored value exactly.
    """
    parquet = import_module("pyarrow.parquet")
    table = parquet.read_table(path, columns=list(columns))
    return [
        {name: as_csv_text(value) for name, value in record.items()} for record in table.to_pylist()
    ]


def platform_aggregate(report_path: Path) -> Rows:
    """Read the verified Parquet file named in the runner's offline SDK report."""
    report = json.loads(report_path.read_text(encoding="utf-8"))
    datasets = cast(Mapping[str, Mapping[str, Any]], report["datasets"])
    if set(datasets) != {INPUT_NAME}:
        raise ValueError(f"Expected platform input {INPUT_NAME!r}, got {sorted(datasets)}")
    entry = datasets[INPUT_NAME]
    return read_parquet_rows(
        Path(str(entry["path"])), cast(Sequence[str], entry["selected_columns"])
    )


def count_panel(rows: Sequence[Mapping[str, str]], nature: str, types: Sequence[str]) -> Panel:
    """Number of sales by département and month, summed over ``types``."""
    panel: Panel = {}
    for row in rows:
        if row["nature"] == nature and row["type"] in types:
            cell = panel.setdefault(row["departement"], {})
            cell[row["month"]] = cell.get(row["month"], 0.0) + float(row["sales"])
    return panel


def price_panel(rows: Sequence[Mapping[str, str]], nature: str, dwelling_type: str) -> Panel:
    """Median price per m² by département and month (cells with a published median)."""
    panel: Panel = {}
    for row in rows:
        if row["nature"] == nature and row["type"] == dwelling_type and row["median_price_m2"]:
            panel.setdefault(row["departement"], {})[row["month"]] = float(row["median_price_m2"])
    return panel


def mean_log_price_panel(
    rows: Sequence[Mapping[str, str]], nature: str, dwelling_type: str
) -> Panel:
    """Geometric mean price per m² (exp of the mean log) by département and month."""
    panel: Panel = {}
    for row in rows:
        if row["nature"] == nature and row["type"] == dwelling_type and row["mean_log_price_m2"]:
            value = math.exp(float(row["mean_log_price_m2"]))
            panel.setdefault(row["departement"], {})[row["month"]] = value
    return panel


def verify_rate_tables(registry_root: Path, config: Mapping[str, Any]) -> None:
    """Refuse a registry copy of the DGFiP rate tables whose SHA-256 differs from the pin."""
    tables = cast(Mapping[str, Mapping[str, str]], config["rate_tables"]["registry_datasets"])
    for dataset, files in tables.items():
        for name, expected in files.items():
            path = registry_root / "datasets" / dataset / "raw" / name
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest != expected:
                raise ValueError(f"{name}: SHA-256 {digest} differs from pinned {expected}")


# ---------------------------------------------------------------------------
# Outcome


def relative_logs(
    panel: Panel, months: Sequence[str], reference: Sequence[str]
) -> dict[str, dict[str, float]]:
    """Log outcome minus its mean over the reference months of the same calendar month.

    Départements with a missing or zero value in any reference or analysis month are
    left out, so every kept département has a complete series.
    """
    result: dict[str, dict[str, float]] = {}
    needed = sorted(set(months) | set(reference))
    for departement, series in panel.items():
        if any(series.get(m, 0.0) <= 0.0 for m in needed):
            continue
        logs = {m: math.log(series[m]) for m in needed}
        means: dict[str, float] = {}
        for calendar in {m[5:] for m in reference}:
            values = [logs[m] for m in reference if m[5:] == calendar]
            means[calendar] = math.fsum(values) / len(values)
        result[departement] = {m: logs[m] - means[m[5:]] for m in months}
    return result


# ---------------------------------------------------------------------------
# Treatment


@dataclass(frozen=True, slots=True)
class Design:
    """Cohort months, never-treated départements and the control rule."""

    cohort: Mapping[str, str]
    never: frozenset[str]
    clean_lead: int

    def groups(self) -> list[str]:
        return sorted(set(self.cohort.values()))

    def members(self, group: str, available: Mapping[str, Any]) -> list[str]:
        return sorted(d for d, g in self.cohort.items() if g == group and d in available)

    def clean(self, group: str, month: str) -> bool:
        """A cohort is a control in ``month`` up to ``clean_lead`` months before it starts."""
        return months_between(month, group) >= self.clean_lead

    def controls(
        self, month: str, available: Mapping[str, Any], draw: Sample | None = None
    ) -> list[str]:
        """Never treated, plus later cohorts in their clean months."""
        if draw is not None:
            chosen = [d for d in draw["never"] if d in available]
            for g in self.groups():
                if self.clean(g, month):
                    chosen += [d for d in draw[g] if d in available]
            return chosen
        later = [d for d, g in self.cohort.items() if self.clean(g, month) and d in available]
        return sorted([d for d in self.never if d in available] + later)


def design_from_config(config: Mapping[str, Any], shift_months: int = 0) -> Design:
    cohorts = cast(Mapping[str, Sequence[str]], config["cohorts"])
    cohort = {d: shift(g, shift_months) for g, deps in cohorts.items() for d in deps}
    return Design(
        cohort=cohort,
        never=frozenset(cast(Sequence[str], config["never_treated"])),
        clean_lead=int(config["clean_lead_months"]),
    )


# ---------------------------------------------------------------------------
# Estimator


def group_mean(
    outcome: Mapping[str, Mapping[str, float]],
    departements: Sequence[str],
    month: str,
    weights: Mapping[str, float] | None,
) -> float | None:
    if not departements:
        return None
    if weights is None:
        return math.fsum(outcome[d][month] for d in departements) / len(departements)
    total = math.fsum(weights[d] for d in departements)
    return math.fsum(weights[d] * outcome[d][month] for d in departements) / total


def att(
    outcome: Mapping[str, Mapping[str, float]],
    design: Design,
    group: str,
    month: str,
    draw: Sample | None = None,
    weights: Mapping[str, float] | None = None,
) -> float | None:
    """ATT(g, t): cohort mean minus control mean of the relative log outcome."""
    if draw is None:
        treated = design.members(group, outcome)
    else:
        treated = [d for d in draw[group] if d in outcome]
    controls = design.controls(month, outcome, draw)
    a = group_mean(outcome, treated, month, weights)
    b = group_mean(outcome, controls, month, weights)
    return None if a is None or b is None else a - b


def event_curve(
    outcome: Mapping[str, Mapping[str, float]],
    design: Design,
    groups: Sequence[str],
    events: Sequence[int],
    months: Sequence[str],
    draw: Sample | None = None,
    weights: Mapping[str, float] | None = None,
) -> dict[int, float]:
    """ATT by event time, cohorts weighted by their number of départements."""
    sizes = {g: len(design.members(g, outcome)) for g in groups}
    curve: dict[int, float] = {}
    for e in events:
        total, weight = 0.0, 0.0
        for g in groups:
            month = shift(g, e)
            if month not in months:
                continue
            value = att(outcome, design, g, month, draw, weights)
            if value is not None:
                total += sizes[g] * value
                weight += sizes[g]
        if weight:
            curve[e] = total / weight
    return curve


def window_mean(curve: Mapping[int, float], first: int, last: int) -> float | None:
    values = [v for e, v in curve.items() if first <= e <= last]
    return math.fsum(values) / len(values) if values else None


def resample(design: Design, rng: random.Random) -> Sample:
    """Départements drawn with replacement within each cohort and within the never treated."""
    draw: dict[str, list[str]] = {}
    for g in design.groups():
        members = sorted(d for d, c in design.cohort.items() if c == g)
        draw[g] = [rng.choice(members) for _ in members]
    never = sorted(design.never)
    draw["never"] = [rng.choice(never) for _ in never]
    return draw


@dataclass(frozen=True, slots=True)
class Interval:
    estimate: float
    standard_error: float
    low: float
    high: float

    def as_json(self, scale: float = 1.0, digits: int = 4) -> dict[str, Any]:
        return {
            "estimate": round(scale * self.estimate, digits),
            "se": round(scale * self.standard_error, digits),
            "ci90": [round(scale * self.low, digits), round(scale * self.high, digits)],
        }


def percentile(values: Sequence[float], q: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    low = math.floor(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def bootstrap(
    statistic: Callable[[Sample | None], Mapping[str, float | None]],
    design: Design,
    replications: int,
    seed: int,
) -> dict[str, Interval]:
    """Point estimates and percentile intervals for every named statistic."""
    point = statistic(None)
    rng = random.Random(seed)
    draws: dict[str, list[float]] = {k: [] for k, v in point.items() if v is not None}
    for _ in range(replications):
        replicate = statistic(resample(design, rng))
        for key in draws:
            value = replicate.get(key)
            if value is not None:
                draws[key].append(value)
    result: dict[str, Interval] = {}
    for key, values in draws.items():
        mean = math.fsum(values) / len(values)
        sd = math.sqrt(math.fsum((v - mean) ** 2 for v in values) / (len(values) - 1))
        result[key] = Interval(
            cast(float, point[key]), sd, percentile(values, 0.05), percentile(values, 0.95)
        )
    return result


# ---------------------------------------------------------------------------
# Statistics


def benchmark(rates: Mapping[str, float]) -> float:
    """Log change in one plus the total duty rate (rates in percent of the price)."""
    return math.log((1 + rates["after_total"] / 100) / (1 + rates["before_total"] / 100))


def total_rate(departmental: float, communal: float = 1.20, levy_share: float = 0.0237) -> float:
    """Total duty in percent: departmental rate, state levy on it, communal tax."""
    return departmental * (1 + levy_share) + communal


def count_statistics(
    outcome: Mapping[str, Mapping[str, float]],
    counts: Panel,
    design: Design,
    groups: Sequence[str],
    months: Sequence[str],
    events: Sequence[int],
    draw: Sample | None,
    weights: Mapping[str, float] | None = None,
) -> dict[str, float | None]:
    """Event curve of relative log sales, the timing summaries and the sales they imply."""
    curve = event_curve(outcome, design, groups, events, months, draw, weights)
    result: dict[str, float | None] = {f"e{e}": v for e, v in curve.items()}
    result["volume_3_12"] = window_mean(curve, 3, 12)
    result["pre_m12_m3"] = window_mean(curve, -12, -3)
    around = [curve.get(e) for e in range(-2, 3)]
    result["net_share_m2_p2"] = (
        None
        if any(v is None for v in around)
        else math.fsum(math.exp(cast(float, v)) - 1 for v in around)
    )
    # Sales implied by each cohort's ATT in its own months: observed minus counterfactual.
    excess: dict[int, float] = {}
    for g in groups:
        members = design.members(g, outcome)
        for e in range(-2, 3):
            month = shift(g, e)
            value = att(outcome, design, g, month, draw, weights)
            if value is None or month not in months:
                continue
            observed = math.fsum(counts[d][month] for d in members)
            excess[e] = excess.get(e, 0.0) + observed * (1 - math.exp(-value))
    result["excess_sales_m1"] = excess.get(-1)
    result["excess_sales_0"] = excess.get(0)
    result["net_sales_m2_p2"] = math.fsum(excess.values()) if len(excess) == 5 else None
    return result


def price_statistics(
    outcomes: Mapping[str, Mapping[str, Mapping[str, float]]],
    shares: Mapping[str, float],
    design: Design,
    groups: Sequence[str],
    months: Sequence[str],
    events: Sequence[int],
    draw: Sample | None,
    weights: Mapping[str, Mapping[str, float]] | None = None,
) -> dict[str, float | None]:
    """Event curves of relative log median price per m², by type and pooled."""
    result: dict[str, float | None] = {}
    pooled: dict[int, float] = {}
    for dwelling_type, outcome in outcomes.items():
        w = None if weights is None else weights[dwelling_type]
        curve = event_curve(outcome, design, groups, events, months, draw, w)
        for e, v in curve.items():
            result[f"{dwelling_type}_e{e}"] = v
            pooled[e] = pooled.get(e, 0.0) + shares[dwelling_type] * v
        result[f"{dwelling_type}_4_12"] = window_mean(curve, 4, 12)
        result[f"{dwelling_type}_m12_m4"] = window_mean(curve, -12, -4)
        result[f"{dwelling_type}_m6_m3"] = window_mean(curve, -6, -3)
    for e, v in pooled.items():
        result[f"pooled_e{e}"] = v
    result["pooled_4_12"] = window_mean(pooled, 4, 12)
    result["pooled_m12_m4"] = window_mean(pooled, -12, -4)
    result["pooled_m6_m3"] = window_mean(pooled, -6, -3)
    return result


def stagger_statistics(
    outcome: Mapping[str, Mapping[str, float]],
    design: Design,
    pairs: Sequence[tuple[str, str]],
    months: Sequence[str],
    draw: Sample | None,
) -> dict[str, float | None]:
    """Cohort minus cohort, month by month, with no never-treated départements."""
    result: dict[str, float | None] = {}
    for first, second in pairs:
        a = (
            design.members(first, outcome)
            if draw is None
            else [d for d in draw[first] if d in outcome]
        )
        b = (
            design.members(second, outcome)
            if draw is None
            else [d for d in draw[second] if d in outcome]
        )
        for month in months:
            x, y = group_mean(outcome, a, month, None), group_mean(outcome, b, month, None)
            result[f"{first}_minus_{second}_{month}"] = None if x is None or y is None else x - y
    return result


def single_statistic(
    outcome: Mapping[str, Mapping[str, float]],
    counts: Panel,
    design: Design,
    group: str,
    months: Sequence[str],
    events: Sequence[int],
) -> Callable[[Sample | None], Mapping[str, float | None]]:
    """Count statistics of one cohort, as a function of a bootstrap draw."""

    def statistic(draw: Sample | None) -> Mapping[str, float | None]:
        return count_statistics(outcome, counts, design, [group], months, events, draw)

    return statistic


def summarise(
    intervals: Mapping[str, Interval], keys: Sequence[str], scale: float = 100.0, digits: int = 2
) -> dict[str, Any]:
    return {k: intervals[k].as_json(scale, digits) for k in keys if k in intervals}


def curve_json(
    intervals: Mapping[str, Interval], prefix: str, events: Sequence[int]
) -> list[dict[str, Any]]:
    rows = []
    for e in events:
        key = f"{prefix}e{e}"
        if key in intervals:
            rows.append({"event": e, **intervals[key].as_json(100.0, 3)})
    return rows


# ---------------------------------------------------------------------------
# Run


def run(config: Mapping[str, Any], rows: Sequence[Mapping[str, str]]) -> dict[str, Any]:
    months = month_range(*config["analysis_months"])
    reference = month_range(*config["reference_months"])
    events = list(range(config["events"][0], config["events"][1] + 1))
    main_groups = list(config["main_cohorts"])
    boot = config["bootstrap"]
    reps, seed = int(boot["replications"]), int(boot["seed"])
    dose = benchmark(config["rates"])
    design = design_from_config(config)
    never_only = Design(design.cohort, design.never, clean_lead=10**6)

    all_types = ["house", "flat"]
    counts = count_panel(rows, "sale", all_types)
    sales = relative_logs(counts, months, reference)
    by_type = {
        t: relative_logs(count_panel(rows, "sale", [t]), months, reference) for t in all_types
    }
    prices = {t: relative_logs(price_panel(rows, "sale", t), months, reference) for t in all_types}
    year = [m for m in months if m.startswith("2024")]
    weight_sales = {d: math.fsum(counts[d].get(m, 0.0) for m in year) for d in counts}
    type_counts = {t: count_panel(rows, "sale", [t]) for t in all_types}
    weight_type = {
        t: {d: math.fsum(type_counts[t][d].get(m, 0.0) for m in year) for d in type_counts[t]}
        for t in all_types
    }
    national = {t: math.fsum(weight_type[t].values()) for t in all_types}
    shares = {t: national[t] / math.fsum(national.values()) for t in all_types}

    def counts_stat(
        outcome: Mapping[str, Mapping[str, float]],
        d: Design,
        weights: Mapping[str, float] | None = None,
    ) -> Callable[[Sample | None], Mapping[str, float | None]]:
        return lambda draw: count_statistics(
            outcome, counts, d, main_groups, months, events, draw, weights
        )

    timing = bootstrap(counts_stat(sales, design), design, reps, seed)
    timing_never = bootstrap(counts_stat(sales, never_only), never_only, reps, seed)
    timing_weighted = bootstrap(counts_stat(sales, design, weight_sales), design, reps, seed)
    timing_types = {
        t: bootstrap(counts_stat(by_type[t], design), design, reps, seed) for t in all_types
    }
    price = bootstrap(
        lambda draw: price_statistics(prices, shares, design, main_groups, months, events, draw),
        design,
        reps,
        seed,
    )
    price_weighted = bootstrap(
        lambda draw: price_statistics(
            prices, shares, design, main_groups, months, events, draw, weight_type
        ),
        design,
        reps,
        seed,
    )
    ordered = sorted(main_groups)
    pairs = list(itertools.pairwise(ordered))
    if len(ordered) > 2:
        pairs.append((ordered[0], ordered[-1]))
    stagger_months = month_range(shift(ordered[0], -3), shift(ordered[-1], 3))
    stagger = bootstrap(
        lambda draw: stagger_statistics(sales, design, pairs, stagger_months, draw),
        design,
        reps,
        seed,
    )

    # Added after the first run (see the README): prices against never-treated
    # départements only, with the geometric mean instead of the median, and without
    # each never-treated département in turn.
    price_never = bootstrap(
        lambda draw: price_statistics(
            prices, shares, never_only, main_groups, months, events, draw
        ),
        never_only,
        reps,
        seed,
    )
    mean_logs = {
        t: relative_logs(mean_log_price_panel(rows, "sale", t), months, reference)
        for t in all_types
    }
    price_mean_log = bootstrap(
        lambda draw: price_statistics(mean_logs, shares, design, main_groups, months, events, draw),
        design,
        reps,
        seed,
    )
    leave_out: dict[str, float] = {}
    for left in sorted(design.never):
        reduced = Design(design.cohort, design.never - {left}, design.clean_lead)
        reduced_stats = price_statistics(prices, shares, reduced, main_groups, months, events, None)
        leave_out[left] = round(100 * cast(float, reduced_stats["pooled_4_12"]), 3)

    # Monthly means of relative log sales by cohort, for the figure.
    path_months = month_range(shift(ordered[0], -6), shift(ordered[-1], 3))
    paths: dict[str, list[float]] = {}
    for label, members in [
        *[(g, design.members(g, sales)) for g in main_groups],
        ("never treated", sorted(d for d in design.never if d in sales)),
    ]:
        paths[label] = [
            round(100 * math.fsum(sales[d][m] for d in members) / len(members), 3)
            for m in path_months
        ]

    # Placebo in time: every cohort moved back twelve months, outcome relative to 2023 only,
    # evaluated on 2024.
    placebo_months = month_range("2024-01", "2024-12")
    placebo_reference = month_range("2023-01", "2023-12")
    placebo_design = design_from_config(config, shift_months=-12)
    placebo_groups = [shift(g, -12) for g in main_groups]
    placebo_sales = relative_logs(counts, placebo_months, placebo_reference)
    placebo_prices = {
        t: relative_logs(price_panel(rows, "sale", t), placebo_months, placebo_reference)
        for t in all_types
    }
    placebo_timing = bootstrap(
        lambda draw: count_statistics(
            placebo_sales, counts, placebo_design, placebo_groups, placebo_months, events, draw
        ),
        placebo_design,
        reps,
        seed,
    )
    placebo_price = bootstrap(
        lambda draw: price_statistics(
            placebo_prices, shares, placebo_design, placebo_groups, placebo_months, events, draw
        ),
        placebo_design,
        reps,
        seed,
    )

    # VEFA (no change in duty): pooled counts by group, since cells are small.
    vefa = vefa_statistics(rows, design, main_groups, months, reference)

    # Larger dose and later cohorts.
    dose_cases = {}
    for departement, case in cast(Mapping[str, Mapping[str, Any]], config["dose_cases"]).items():
        single = Design({departement: case["cohort"]}, design.never, clean_lead=10**6)
        stats = bootstrap(
            single_statistic(sales, counts, single, str(case["cohort"]), months, events),
            single,
            reps,
            seed,
        )
        before = total_rate(case["rate_before"])
        after = total_rate(case["rate_after"])
        dose_cases[departement] = {
            "cohort": case["cohort"],
            "total_rate_before": round(before, 3),
            "total_rate_after": round(after, 3),
            "dose_log_points": round(100 * math.log((1 + after / 100) / (1 + before / 100)), 3),
            "timing": summarise(
                stats,
                ["e-2", "e-1", "e0", "e1", "e2", "volume_3_12", "net_share_m2_p2", "pre_m12_m3"],
            ),
        }
    later = {}
    for g in config.get("later_cohorts", []):
        stats = bootstrap(
            single_statistic(sales, counts, design, g, months, events),
            design,
            reps,
            seed,
        )
        later[g] = {
            "departements": design.members(g, sales),
            "timing": summarise(stats, ["e-2", "e-1", "e0", "e1", "e2", "pre_m12_m3"]),
        }

    keys_timing = [
        "e-3",
        "e-2",
        "e-1",
        "e0",
        "e1",
        "e2",
        "e3",
        "volume_3_12",
        "net_share_m2_p2",
        "pre_m12_m3",
    ]
    price_keys = [
        f"{t}_{w}" for t in ["house", "flat", "pooled"] for w in ["4_12", "m12_m4", "m6_m3"]
    ]
    se = price["pooled_4_12"].standard_error
    return {
        "benchmark_log_points": round(100 * dose, 4),
        "groups": {g: design.members(g, sales) for g in design.groups()},
        "never_treated_in_sales_outcome": sorted(d for d in design.never if d in sales),
        "departements_in_outcomes": {
            "sales": len(sales),
            **{f"sales_{t}": len(by_type[t]) for t in all_types},
            **{f"price_{t}": len(prices[t]) for t in all_types},
        },
        "type_shares_2024": {t: round(v, 4) for t, v in shares.items()},
        "sales_2024": {t: int(v) for t, v in national.items()},
        "timing": summarise(timing, keys_timing),
        "timing_sales": {
            k: {
                "estimate": round(timing[k].estimate),
                "ci90": [round(timing[k].low), round(timing[k].high)],
            }
            for k in ["excess_sales_m1", "excess_sales_0", "net_sales_m2_p2"]
            if k in timing
        },
        "timing_curve": curve_json(timing, "", events),
        "timing_never_treated_controls": summarise(timing_never, keys_timing),
        "timing_sales_weighted": summarise(timing_weighted, keys_timing),
        "timing_by_type": {t: summarise(v, keys_timing) for t, v in timing_types.items()},
        "stagger": [
            {"pair": f"{a} minus {b}", "month": m, **stagger[f"{a}_minus_{b}_{m}"].as_json(100, 2)}
            for a, b in pairs
            for m in stagger_months
            if f"{a}_minus_{b}_{m}" in stagger
        ],
        "prices": summarise(price, price_keys, 100, 3),
        "price_curves": {
            t: curve_json(price, f"{t}_", events) for t in ["house", "flat", "pooled"]
        },
        "prices_sales_weighted": summarise(price_weighted, price_keys, 100, 3),
        "seller_share": {
            "estimate": round(-price["pooled_4_12"].estimate / dose, 3),
            "ci90": [
                round(-price["pooled_4_12"].high / dose, 3),
                round(-price["pooled_4_12"].low / dose, 3),
            ],
            "minimum_detectable_log_points": round(100 * 2.8 * se, 3),
            "minimum_detectable_seller_share": round(2.8 * se / dose, 3),
        },
        "price_robustness": {
            "never_treated_controls": summarise(price_never, price_keys, 100, 3),
            "never_treated_controls_curve": curve_json(price_never, "pooled_", events),
            "geometric_mean": summarise(price_mean_log, price_keys, 100, 3),
            "pooled_4_12_leaving_out_one_never_treated": leave_out,
        },
        "cohort_paths": {"months": path_months, "series": paths},
        "placebo_2024": {
            "timing": summarise(placebo_timing, keys_timing),
            "prices": summarise(placebo_price, price_keys, 100, 3),
        },
        "vefa": vefa,
        "dose_cases": dose_cases,
        "later_cohorts": later,
        "bootstrap": {"replications": reps, "seed": seed},
    }


def vefa_statistics(
    rows: Sequence[Mapping[str, str]],
    design: Design,
    groups: Sequence[str],
    months: Sequence[str],
    reference: Sequence[str],
) -> dict[str, Any]:
    """VEFA sales summed over each cohort and over the controls, then the same estimator."""
    panel = count_panel(rows, "vefa", ["house", "flat"])
    result: dict[str, Any] = {}
    curve: dict[int, list[float]] = {}
    for g in groups:
        treated = {
            m: math.fsum(panel.get(d, {}).get(m, 0.0) for d, c in design.cohort.items() if c == g)
            for m in set(months) | set(reference)
        }

        def control_sum(m: str) -> float:
            members = [d for d in design.never] + [
                d for d, c in design.cohort.items() if design.clean(c, m)
            ]
            return math.fsum(panel.get(d, {}).get(m, 0.0) for d in members)

        # Controls change with the month, so each month's control total is compared with the
        # same control set's reference-year totals for that calendar month.
        for e in range(-12, 13):
            m = shift(g, e)
            if m not in months:
                continue
            members = [d for d in design.never] + [
                d for d, c in design.cohort.items() if design.clean(c, m)
            ]
            ref = [r for r in reference if r[5:] == m[5:]]
            t_ref = [treated[r] for r in ref]
            c_ref = [math.fsum(panel.get(d, {}).get(r, 0.0) for d in members) for r in ref]
            c_now = control_sum(m)
            if treated[m] <= 0 or c_now <= 0 or min(t_ref) <= 0 or min(c_ref) <= 0:
                continue
            value = (math.log(treated[m]) - math.fsum(math.log(v) for v in t_ref) / len(ref)) - (
                math.log(c_now) - math.fsum(math.log(v) for v in c_ref) / len(ref)
            )
            curve.setdefault(e, []).append(value)
    pooled = {e: math.fsum(v) / len(v) for e, v in curve.items() if len(v) == len(groups)}
    result["curve"] = {str(e): round(100 * v, 2) for e, v in sorted(pooled.items())}
    for e in (-1, 0, 1):
        result[f"e{e}"] = round(100 * pooled[e], 2) if e in pooled else None
    mean_3_12 = window_mean(pooled, 3, 12)
    result["volume_3_12"] = None if mean_3_12 is None else round(100 * mean_3_12, 2)
    pre = window_mean(pooled, -12, -3)
    result["pre_m12_m3"] = None if pre is None else round(100 * pre, 2)
    result["monthly_sales_2024"] = round(
        math.fsum(v for d in panel for m, v in panel[d].items() if m.startswith("2024")) / 12
    )
    return result


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--registry-root", type=Path)
    source.add_argument("--inputs", type=Path, help="Offline SDK report written by the runner")
    parser.add_argument("--seed", type=int, help="Bootstrap seed (default: the config's)")
    parser.add_argument("--no-figures", action="store_true")
    args = parser.parse_args(argv)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    if args.seed is not None:
        config["bootstrap"] = {**config["bootstrap"], "seed": args.seed}
    if args.registry_root is not None:
        verify_rate_tables(args.registry_root, config)
        rows = registry_aggregate(args.registry_root, config)
    else:
        rows = platform_aggregate(args.inputs)
    results = run(config, rows)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    if not args.no_figures:
        draw_figures(args.output_dir, results)


def draw_figures(output: Path, results: Mapping[str, Any]) -> None:
    """Three figures: the sales event study, the one-month stagger and the price test."""
    from medium_research.visualisation import FigureMetadata, FigureProfile, export_pair

    figure_module = import_module("matplotlib.figure")
    figures = output / "figures"
    figures.mkdir(exist_ok=True)
    # Reference categorical slots (validated for colour-vision deficiency); text in neutral inks.
    blue, orange, aqua, yellow = "#257de0", "#f47230", "#00b894", "#f2a600"
    ink, muted = "#191919", "#666666"

    def new_figure(profile: FigureProfile) -> Any:
        return figure_module.Figure(
            figsize=(profile.width_inches, profile.height_inches), layout="constrained"
        )

    def style(axis: Any, profile: FigureProfile) -> None:
        axis.grid(alpha=0.2, color=muted, lw=0.6)
        axis.tick_params(labelsize=profile.font_points - 1, colors=ink)
        for side in ("top", "right"):
            axis.spines[side].set_visible(False)

    curve = results["timing_curve"]
    meta_sales = FigureMetadata(
        figure_id="transfer-duty-sales-event-study",
        title="Sales of existing homes around each département's duty rise",
        caption=(
            "Difference in log sales of existing single dwellings between départements that "
            "raised the duty on 1 April, 1 May or 1 June 2025 and départements not yet or never "
            "treated, by month relative to the rise (0 = first month at the new rate), in log "
            "points, each département relative to its own 2023-2024 average for the same "
            "calendar month. Shaded: 90 % cluster bootstrap interval over départements."
        ),
        alt_text="Line chart flat near zero except a spike of about 22 at month minus one "
        "and a dip of about 19 at month zero.",
        source="DGFiP, Demandes de valeurs foncières (delivery of 12 October 2026) and DMTO "
        "rate tables; own calculations.",
        data_kind="empirical",
    )

    def draw_sales(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axis = figure.subplots(1, 1)
        xs = [c["event"] for c in curve]
        axis.fill_between(
            xs,
            [c["ci90"][0] for c in curve],
            [c["ci90"][1] for c in curve],
            color=blue,
            alpha=0.18,
            lw=0,
        )
        axis.plot(xs, [c["estimate"] for c in curve], color=blue, lw=2, marker="o", ms=4)
        axis.axhline(0, color=muted, lw=0.8)
        axis.axvline(-0.5, color=muted, lw=0.8, ls=":")
        for event in (-1, 0):
            point = next(c for c in curve if c["event"] == event)
            axis.annotate(
                f"{point['estimate']:+.1f}",
                (event, point["estimate"]),
                xytext=(8, 0),
                textcoords="offset points",
                va="center",
                fontsize=profile.font_points - 1,
                color=ink,
            )
        axis.set_xlabel("Months relative to the rise", fontsize=profile.font_points, color=ink)
        axis.set_ylabel("Log points", fontsize=profile.font_points, color=ink)
        axis.set_xticks(range(-12, 13, 3))
        style(axis, profile)
        if profile.show_title:
            axis.set_title(meta_sales.title, fontsize=profile.font_points + 2, color=ink)
        return figure

    export_pair(figures, meta_sales, draw_sales, height_ratio=0.6)

    paths = results["cohort_paths"]
    meta_stagger = FigureMetadata(
        figure_id="transfer-duty-one-month-stagger",
        title="The spike moves with each cohort's start date",
        caption=(
            "Mean log sales of existing single dwellings by month of the deed, relative to "
            "each département's 2023-2024 average for the same calendar month, for the "
            "départements that raised the duty on 1 April, 1 May and 1 June 2025 and for "
            "the eleven that never raised it, in log points."
        ),
        alt_text="Four lines from October 2024 to September 2025; each cohort spikes in the "
        "month before its own rise and dips in the month of the rise.",
        source="DGFiP, Demandes de valeurs foncières and DMTO rate tables; own calculations.",
        data_kind="empirical",
    )
    labels = {
        "2025-04": ("Rise on 1 April", blue),
        "2025-05": ("Rise on 1 May", orange),
        "2025-06": ("Rise on 1 June", aqua),
        "never treated": ("Never raised", yellow),
    }

    def draw_stagger(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axis = figure.subplots(1, 1)
        months = paths["months"]
        xs = list(range(len(months)))
        for key, (label, colour) in labels.items():
            series = paths["series"][key]
            style_kw = {"ls": "--"} if key == "never treated" else {}
            axis.plot(xs, series, color=colour, lw=2, marker="o", ms=4, label=label, **style_kw)
        axis.axhline(0, color=muted, lw=0.8)
        names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        axis.set_xticks(
            xs,
            [
                f"{names[int(m[5:]) - 1]}\n{m[:4]}"
                if k == 0 or m[5:] == "01"
                else names[int(m[5:]) - 1]
                for k, m in enumerate(months)
            ],
        )
        axis.set_ylabel("Log points", fontsize=profile.font_points, color=ink)
        axis.legend(frameon=False, fontsize=profile.font_points - 1, loc="upper left", ncol=2)
        style(axis, profile)
        if profile.show_title:
            axis.set_title(meta_stagger.title, fontsize=profile.font_points + 2, color=ink)
        return figure

    export_pair(figures, meta_stagger, draw_stagger, height_ratio=0.62)

    price_main = results["price_curves"]["pooled"]
    price_never = results["price_robustness"]["never_treated_controls_curve"]
    full = -float(results["benchmark_log_points"])
    meta_price = FigureMetadata(
        figure_id="transfer-duty-price-test",
        title="Prices after the rise, against what full seller incidence would give",
        caption=(
            "Difference in log median price per m² of existing houses and flats (pooled with "
            "2024 sales shares) between départements that raised the duty in spring 2025 and "
            "control départements, by month relative to the rise, in log points. Solid: "
            "not-yet-treated and never-treated controls, with its 90 % interval. Dashed: "
            "never-treated controls only. Dotted line: the fall in price if sellers bore the "
            "whole rise for every buyer (-0.48 log points)."
        ),
        alt_text="Two noisy lines near zero before the rise and between minus one and minus "
        "three after it, with a dotted reference line at minus 0.48.",
        source="DGFiP, Demandes de valeurs foncières and DMTO rate tables; own calculations.",
        data_kind="empirical",
    )

    def draw_price(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axis = figure.subplots(1, 1)
        xs = [c["event"] for c in price_main]
        axis.fill_between(
            xs,
            [c["ci90"][0] for c in price_main],
            [c["ci90"][1] for c in price_main],
            color=blue,
            alpha=0.18,
            lw=0,
        )
        axis.plot(
            xs,
            [c["estimate"] for c in price_main],
            color=blue,
            lw=2,
            marker="o",
            ms=4,
            label="Not-yet and never-treated controls",
        )
        axis.plot(
            [c["event"] for c in price_never],
            [c["estimate"] for c in price_never],
            color=orange,
            lw=2,
            ls="--",
            label="Never-treated controls only",
        )
        axis.axhline(0, color=muted, lw=0.8)
        axis.axhline(full, color=ink, lw=1, ls=":")
        axis.annotate(
            "Full seller incidence",
            (12, full),
            xytext=(0, 4),
            textcoords="offset points",
            ha="right",
            va="bottom",
            fontsize=profile.font_points - 2,
            color=ink,
        )
        axis.axvline(-0.5, color=muted, lw=0.8, ls=":")
        axis.set_xlabel("Months relative to the rise", fontsize=profile.font_points, color=ink)
        axis.set_ylabel("Log points", fontsize=profile.font_points, color=ink)
        axis.set_xticks(range(-12, 13, 3))
        axis.legend(frameon=False, fontsize=profile.font_points - 1, loc="lower left")
        style(axis, profile)
        if profile.show_title:
            axis.set_title(meta_price.title, fontsize=profile.font_points + 2, color=ink)
        return figure

    export_pair(figures, meta_price, draw_price, height_ratio=0.6)


if __name__ == "__main__":
    main()
