"""Part 2: how much of each EU product tax change reached consumer prices.

The analysis reads monthly HICP and HICP at constant tax rates for 95 COICOP
classes, EU-27, 2002 to 2025, either from the canonical Eurostat snapshot after
checking each file's SHA-256 (--registry-root) or from the curated platform
tables resolved offline from the part's article-data contract (--inputs). It
derives the monthly mechanical tax shock as the difference
between the log changes of the two indices, and runs the stacked event study
recorded in the study README before the data were acquired.
"""

import argparse
import csv
import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from random import Random
from statistics import median
from typing import Any, cast

Key = tuple[str, str]  # (geo, coicop class)


# ---------------------------------------------------------------------------
# Inputs


def read_jsonstat(path: Path) -> list[dict[str, Any]]:
    """Return JSON-stat 2.0 observations as rows keyed by dimension identifier."""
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
    rows: list[dict[str, Any]] = []
    for key, value in document["value"].items():
        offset = int(key)
        row: dict[str, Any] = {
            dim: cats[(offset // stride) % len(cats)]
            for dim, stride, cats in zip(ids, strides, categories, strict=True)
        }
        row["value"] = value
        rows.append(row)
    return rows


def verified_inputs(registry_root: Path, config: Mapping[str, Any]) -> dict[str, Path]:
    """Locate the registry files and refuse any whose SHA-256 differs from the pin."""
    folder = registry_root / "datasets" / str(config["registry_dataset"]) / "raw"
    paths: dict[str, Path] = {}
    for name, expected in cast(Mapping[str, str], config["registry_files"]).items():
        path = folder / name
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != expected:
            raise ValueError(f"{name}: SHA-256 {digest} differs from pinned {expected}")
        paths[name] = path
    return paths


# The contract names of the platform inputs. The prices and constant-tax tables
# each append the three registry files of one index, in file order.
INPUT_NAMES = ("prices", "constant_tax", "weights")
Rows = list[dict[str, Any]]


def read_parquet_rows(path: Path, columns: Sequence[str]) -> Rows:
    """Return curated Silver rows in the shape read_jsonstat returns.

    Only cells with a value are returned, as in read_jsonstat, and years become strings.
    """
    parquet = import_module("pyarrow.parquet")
    table = parquet.read_table(path, columns=[c for c in columns if c != "status"])
    rows: Rows = []
    for record in table.to_pylist():
        if record.get("value") is None:
            continue
        record["time"] = str(record["time"])
        rows.append(record)
    return rows


def platform_rows(report_path: Path) -> dict[str, list[Rows]]:
    """Read the verified Parquet files named in the runner's offline SDK report."""
    report = json.loads(report_path.read_text(encoding="utf-8"))
    datasets = cast(Mapping[str, Mapping[str, Any]], report["datasets"])
    if set(datasets) != set(INPUT_NAMES):
        raise ValueError(f"Expected platform inputs {sorted(INPUT_NAMES)}, got {sorted(datasets)}")
    return {
        name: [
            read_parquet_rows(
                Path(str(entry["path"])), cast(Sequence[str], entry["selected_columns"])
            )
        ]
        for name, entry in datasets.items()
    }


def registry_rows(registry_root: Path, config: Mapping[str, Any]) -> dict[str, list[Rows]]:
    """Read the pinned registry files, after their SHA-256 check."""
    paths = verified_inputs(registry_root, config)
    return {
        "prices": [read_jsonstat(paths[n]) for n in config["index_files"]],
        "constant_tax": [read_jsonstat(paths[n]) for n in config["constant_tax_files"]],
        "weights": [read_jsonstat(paths[str(config["weights_file"])])],
    }


def input_rows(
    config: Mapping[str, Any], registry_root: Path | None, inputs: Path | None
) -> dict[str, list[Rows]]:
    """The rows of each input, from the platform report or from the registry."""
    if (registry_root is None) == (inputs is None):
        raise ValueError("Select exactly one of --registry-root and --inputs")
    return platform_rows(inputs) if inputs is not None else registry_rows(registry_root, config)


def provenance(config: Mapping[str, Any], inputs: Path | None) -> dict[str, Any]:
    """The input description recorded in estimates.json."""
    if inputs is not None:
        return {"platform_inputs": sorted(INPUT_NAMES)}
    return {
        "registry_dataset": config["registry_dataset"],
        "registry_files": config["registry_files"],
    }


def month_range(first: str, last: str) -> list[str]:
    """Inclusive list of months written as YYYY-MM."""
    year, month = int(first[:4]), int(first[5:])
    end = (int(last[:4]), int(last[5:]))
    result: list[str] = []
    while (year, month) <= end:
        result.append(f"{year}-{month:02d}")
        month += 1
        if month == 13:
            year, month = year + 1, 1
    return result


def load_logs(paths: Sequence[Path], months: Sequence[str]) -> dict[Key, list[float | None]]:
    """Log index by (geo, class), aligned to `months`, None where missing or non-positive."""
    return logs_from_rows([read_jsonstat(path) for path in paths], months)


def logs_from_rows(
    groups: Sequence[Sequence[Mapping[str, Any]]], months: Sequence[str]
) -> dict[Key, list[float | None]]:
    """Log index by (geo, class) from row groups, as load_logs."""
    position = {m: i for i, m in enumerate(months)}
    result: dict[Key, list[float | None]] = {}
    for rows in groups:
        for row in rows:
            value = row["value"]
            if value is None or row["time"] not in position:
                continue
            series = result.setdefault((row["geo"], row["coicop"]), [None] * len(months))
            if float(value) > 0:
                series[position[row["time"]]] = math.log(float(value))
    return result


def load_weights(path: Path) -> dict[tuple[str, str, str], float]:
    return weights_from_rows(read_jsonstat(path))


def weights_from_rows(rows: Sequence[Mapping[str, Any]]) -> dict[tuple[str, str, str], float]:
    weights: dict[tuple[str, str, str], float] = {}
    for row in rows:
        if row["value"] is not None:
            weights[(row["geo"], row["coicop"], row["time"])] = float(row["value"])
    return weights


# ---------------------------------------------------------------------------
# Shocks and events


def shocks(
    price: Mapping[Key, Sequence[float | None]], constant: Mapping[Key, Sequence[float | None]]
) -> dict[Key, list[float | None]]:
    """Mechanical tax shock per month: change in log HICP minus change in log HICP-CT."""
    result: dict[Key, list[float | None]] = {}
    for key, p in price.items():
        c = constant.get(key)
        if c is None:
            continue
        series: list[float | None] = [None] * len(p)
        for t in range(1, len(p)):
            p0, p1, c0, c1 = p[t - 1], p[t], c[t - 1], c[t]
            if p0 is not None and p1 is not None and c0 is not None and c1 is not None:
                series[t] = (p1 - p0) - (c1 - c0)
        result[key] = series
    return result


@dataclass(frozen=True, slots=True)
class Event:
    geo: str
    coicop: str
    month: int
    shock: float
    controls: int
    path: tuple[float, ...]  # D(e, h) for h = -pre..post

    @property
    def episode(self) -> tuple[str, int]:
        return (self.geo, self.month)


def quiet(
    series: Sequence[float | None], start: int, stop: int, skip: int | None, limit: float
) -> bool:
    """True if every month in [start, stop] has a known shock below `limit`, except `skip`."""
    if start < 1 or stop >= len(series):
        return False
    for t in range(start, stop + 1):
        if t == skip:
            continue
        value = series[t]
        if value is None or abs(value) >= limit:
            return False
    return True


def complete(series: Sequence[float | None], start: int, stop: int) -> bool:
    return (
        start >= 0
        and stop < len(series)
        and all(series[t] is not None for t in range(start, stop + 1))
    )


def find_events(
    price: Mapping[Key, Sequence[float | None]],
    shock: Mapping[Key, Sequence[float | None]],
    classes: set[str],
    *,
    threshold: float,
    other: float,
    window: int,
    pre: int,
    post: int,
    minimum_controls: int,
    median_controls: bool = False,
    seasonal: bool = False,
) -> list[Event]:
    """Stacked events with clean windows and same-class controls from other member states.

    With `seasonal`, every change is measured against the same unit's change over the same
    calendar months one year earlier, which removes country-specific seasonal patterns
    (sales periods, for example). The clean window then also covers the year-earlier months.
    """
    lag = 12 if seasonal else 0
    if seasonal and post >= 12:
        raise ValueError("Seasonal differencing needs post-horizons below 12 months")
    by_class: dict[str, list[str]] = defaultdict(list)
    for geo, coicop in shock:
        by_class[coicop].append(geo)
    events: list[Event] = []
    for (geo, coicop), series in sorted(shock.items()):
        if coicop not in classes:
            continue
        p = price[(geo, coicop)]
        for t0, value in enumerate(series):
            if value is None or abs(value) < threshold:
                continue
            if not quiet(series, t0 - max(window, pre + lag), t0 + window, t0, other):
                continue
            if not complete(p, t0 - 1 - pre - lag, t0 + post):
                continue
            control_geos = [
                g
                for g in sorted(by_class[coicop])
                if g != geo
                and quiet(shock[(g, coicop)], t0 - max(window, pre + lag), t0 + window, None, other)
                and complete(price[(g, coicop)], t0 - 1 - pre - lag, t0 + post)
            ]
            if len(control_geos) < minimum_controls:
                continue
            base = t0 - 1
            path: list[float] = []

            def change(
                series: Sequence[float | None], h: int, t0: int = t0, base: int = base
            ) -> float:
                now = cast(float, series[t0 + h]) - cast(float, series[base])
                if lag:
                    now -= cast(float, series[t0 + h - lag]) - cast(float, series[base - lag])
                return now

            for h in range(-pre, post + 1):
                own = change(p, h)
                diffs = [change(price[(g, coicop)], h) for g in control_geos]
                reference = median(diffs) if median_controls else math.fsum(diffs) / len(diffs)
                path.append(own - reference)
            events.append(Event(geo, coicop, t0, value, len(control_geos), tuple(path)))
    return events


# ---------------------------------------------------------------------------
# Estimation


def pass_through(events: Sequence[Event], horizons: int) -> list[float]:
    """rho(h) = sum s D(h) / sum s^2 for each horizon index."""
    denominator = math.fsum(e.shock * e.shock for e in events)
    if denominator == 0:
        return [math.nan] * horizons
    return [math.fsum(e.shock * e.path[i] for e in events) / denominator for i in range(horizons)]


def quantile(values: Sequence[float], probability: float) -> float:
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    lower, upper = math.floor(position), math.ceil(position)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


@dataclass(frozen=True, slots=True)
class Bootstrap:
    lower: dict[str, list[float]]
    upper: dict[str, list[float]]


def bootstrap(
    events: Sequence[Event], horizons: int, replications: int, seed: int, interval: Sequence[float]
) -> Bootstrap:
    """Percentile intervals from resampling reform episodes (geo, month) with replacement.

    Keys: "increase", "decrease", "pooled" and "difference" (increase minus decrease).
    """
    episodes: dict[tuple[str, int], list[Event]] = defaultdict(list)
    for event in events:
        episodes[event.episode].append(event)
    keys = sorted(episodes)
    # Per episode and sign: sum of s^2 and sum of s D(h).
    sums: dict[tuple[str, int], dict[str, tuple[float, list[float]]]] = {}
    for key in keys:
        entry: dict[str, tuple[float, list[float]]] = {}
        for sign, members in (
            ("increase", [e for e in episodes[key] if e.shock > 0]),
            ("decrease", [e for e in episodes[key] if e.shock < 0]),
        ):
            entry[sign] = (
                math.fsum(e.shock * e.shock for e in members),
                [math.fsum(e.shock * e.path[i] for e in members) for i in range(horizons)],
            )
        sums[key] = entry
    rng = Random(seed)
    draws: dict[str, list[list[float]]] = {
        k: [] for k in ("increase", "decrease", "pooled", "difference")
    }
    for _ in range(replications):
        sample = [keys[rng.randrange(len(keys))] for _ in keys]
        totals = {}
        for sign in ("increase", "decrease"):
            denominator = math.fsum(sums[k][sign][0] for k in sample)
            numerators = [math.fsum(sums[k][sign][1][i] for k in sample) for i in range(horizons)]
            totals[sign] = (denominator, numerators)
        rho = {
            sign: [n / d if d > 0 else math.nan for n in totals[sign][1]]
            for sign, (d, _) in ((s, totals[s]) for s in ("increase", "decrease"))
        }
        pooled_d = totals["increase"][0] + totals["decrease"][0]
        rho["pooled"] = [
            (totals["increase"][1][i] + totals["decrease"][1][i]) / pooled_d
            if pooled_d > 0
            else math.nan
            for i in range(horizons)
        ]
        rho["difference"] = [rho["increase"][i] - rho["decrease"][i] for i in range(horizons)]
        for name, values in rho.items():
            draws[name].append(values)
    lower: dict[str, list[float]] = {}
    upper: dict[str, list[float]] = {}
    for name, rows in draws.items():
        lower[name], upper[name] = [], []
        for i in range(horizons):
            column = [row[i] for row in rows if not math.isnan(row[i])]
            lower[name].append(quantile(column, interval[0]) if column else math.nan)
            upper[name].append(quantile(column, interval[1]) if column else math.nan)
    return Bootstrap(lower, upper)


def summarise(events: Sequence[Event], horizons: int) -> dict[str, Any]:
    increases = [e for e in events if e.shock > 0]
    decreases = [e for e in events if e.shock < 0]
    return {
        "events": len(events),
        "increases": len(increases),
        "decreases": len(decreases),
        "episodes": len({e.episode for e in events}),
        "episodes_increase": len({e.episode for e in increases}),
        "episodes_decrease": len({e.episode for e in decreases}),
        "rho_increase": pass_through(increases, horizons),
        "rho_decrease": pass_through(decreases, horizons),
        "rho_pooled": pass_through(events, horizons),
        "median_controls": median(e.controls for e in events) if events else math.nan,
        "mean_abs_shock": math.fsum(abs(e.shock) for e in events) / len(events)
        if events
        else math.nan,
    }


def within_country_adjusted(
    events: Sequence[Event],
    price: Mapping[Key, Sequence[float | None]],
    shock: Mapping[Key, Sequence[float | None]],
    classes: set[str],
    *,
    other: float,
    window: int,
    pre: int,
    post: int,
    minimum_controls: int,
) -> list[Event]:
    """Post-hoc triple difference: subtract the same country's untaxed classes.

    For each event, every other class of the same country with a clean window gets its own
    same-class, other-country difference; the mean of those differences is subtracted from
    the event's path. This removes shocks common to all prices in the country in that month,
    such as a recession that coincides with a VAT increase. Events with fewer than
    `minimum_controls` such classes are dropped.
    """
    geos = sorted({g for g, _ in shock})
    cache: dict[tuple[str, str, int], list[float] | None] = {}

    def difference(geo: str, coicop: str, t0: int) -> list[float] | None:
        key = (geo, coicop, t0)
        if key in cache:
            return cache[key]
        result: list[float] | None = None
        own = price[(geo, coicop)]
        if quiet(shock[(geo, coicop)], t0 - window, t0 + window, None, other) and complete(
            own, t0 - 1 - pre, t0 + post
        ):
            controls = [
                g
                for g in geos
                if g != geo
                and (g, coicop) in shock
                and quiet(shock[(g, coicop)], t0 - window, t0 + window, None, other)
                and complete(price[(g, coicop)], t0 - 1 - pre, t0 + post)
            ]
            if len(controls) >= minimum_controls:
                base = t0 - 1
                result = [
                    cast(float, own[t0 + h])
                    - cast(float, own[base])
                    - math.fsum(
                        cast(float, price[(g, coicop)][t0 + h])
                        - cast(float, price[(g, coicop)][base])
                        for g in controls
                    )
                    / len(controls)
                    for h in range(-pre, post + 1)
                ]
        cache[key] = result
        return result

    adjusted: list[Event] = []
    for event in events:
        paths = [
            difference(event.geo, coicop, event.month)
            for coicop in sorted(classes)
            if coicop != event.coicop and (event.geo, coicop) in shock
        ]
        usable = [path for path in paths if path is not None]
        if len(usable) < minimum_controls:
            continue
        mean_path = [
            math.fsum(path[i] for path in usable) / len(usable) for i in range(pre + post + 1)
        ]
        adjusted.append(
            Event(
                event.geo,
                event.coicop,
                event.month,
                event.shock,
                len(usable),
                tuple(d - c for d, c in zip(event.path, mean_path, strict=True)),
            )
        )
    return adjusted


# ---------------------------------------------------------------------------
# Germany 2020


def germany_case(
    price: Mapping[Key, Sequence[float | None]],
    shock: Mapping[Key, Sequence[float | None]],
    weights: Mapping[tuple[str, str, str], float],
    months: Sequence[str],
    config: Mapping[str, Any],
    classes: set[str],
) -> dict[str, Any]:
    case = cast(Mapping[str, Any], config["germany"])
    geo = str(case["geo"])
    cut, rev = months.index(str(case["cut_month"])), months.index(str(case["reversal_month"]))
    start, stop = months.index(str(case["window_start"])), months.index(str(case["window_end"]))
    other = float(config["other_event_threshold"])
    threshold = float(config["event_threshold"])
    separate = set(cast(Sequence[str], case["separate_classes"]))
    rows: list[dict[str, Any]] = []
    for (g, coicop), series in sorted(shock.items()):
        if g != geo or coicop not in classes:
            continue
        s_cut, s_rev = series[cut], series[rev]
        if s_cut is None or s_rev is None or s_cut > -threshold or s_rev < threshold:
            continue
        own = price[(g, coicop)]
        if not complete(own, start, stop):
            continue
        controls = [
            g2
            for (g2, c2) in shock
            if c2 == coicop
            and g2 != geo
            and quiet(shock[(g2, c2)], start, stop, None, other)
            and complete(price[(g2, c2)], start, stop)
        ]
        if len(controls) < int(config["minimum_controls"]):
            continue

        def gap(
            t: int,
            base: int,
            own: Sequence[float | None] = own,
            controls: list[str] = controls,
            coicop: str = coicop,
        ) -> float:
            mine = cast(float, own[t]) - cast(float, own[base])
            theirs = math.fsum(
                cast(float, price[(c, coicop)][t]) - cast(float, price[(c, coicop)][base])
                for c in controls
            ) / len(controls)
            return mine - theirs

        rows.append(
            {
                "coicop": coicop,
                "separate": coicop in separate,
                "shock_cut": s_cut,
                "shock_reversal": s_rev,
                "weight": weights.get((geo, coicop, str(case["weights_year"])), 0.0),
                "controls": len(controls),
                "gap_from_june": {months[t]: gap(t, cut - 1) for t in range(start, stop + 1)},
                "gap_from_december": {months[t]: gap(t, rev - 1) for t in range(rev, stop + 1)},
            }
        )

    def aggregate(selected: Sequence[dict[str, Any]], weighted: bool) -> dict[str, Any]:
        def w(row: dict[str, Any]) -> float:
            return float(row["weight"]) if weighted else 1.0

        cut_months = months[cut:rev]
        rev_months = months[rev : stop + 1]
        d_cut = math.fsum(w(r) * r["shock_cut"] ** 2 for r in selected)
        d_rev = math.fsum(w(r) * r["shock_reversal"] ** 2 for r in selected)
        return {
            "classes": len(selected),
            "weight_share_per_mille": math.fsum(float(r["weight"]) for r in selected),
            "mean_shock_cut": math.fsum(w(r) * r["shock_cut"] for r in selected)
            / math.fsum(w(r) for r in selected),
            "mean_shock_reversal": math.fsum(w(r) * r["shock_reversal"] for r in selected)
            / math.fsum(w(r) for r in selected),
            "rho_cut": {
                m: math.fsum(w(r) * r["shock_cut"] * r["gap_from_june"][m] for r in selected)
                / d_cut
                for m in cut_months
            },
            "rho_reversal": {
                m: math.fsum(
                    w(r) * r["shock_reversal"] * r["gap_from_december"][m] for r in selected
                )
                / d_rev
                for m in rev_months
            },
            "mean_gap_from_june": {
                m: math.fsum(w(r) * r["gap_from_june"][m] for r in selected)
                / math.fsum(w(r) for r in selected)
                for m in months[start : stop + 1]
            },
            "mean_cumulative_tax_path": {
                m: math.fsum(
                    w(r)
                    * (
                        (r["shock_cut"] if months.index(m) >= cut else 0.0)
                        + (r["shock_reversal"] if months.index(m) >= rev else 0.0)
                    )
                    for r in selected
                )
                / math.fsum(w(r) for r in selected)
                for m in months[start : stop + 1]
            },
        }

    main = [r for r in rows if not r["separate"]]
    return {
        "unweighted": aggregate(main, weighted=False) if main else {},
        "weighted": aggregate(main, weighted=True) if main else {},
        "separate": [
            {k: r[k] for k in ("coicop", "shock_cut", "shock_reversal", "controls")}
            | {
                "gap_2020_12": r["gap_from_june"][months[rev - 1]],
                "gap_2021_06": r["gap_from_june"][months[stop]],
            }
            for r in rows
            if r["separate"]
        ],
        "classes": [
            {k: r[k] for k in ("coicop", "shock_cut", "shock_reversal", "weight", "controls")}
            for r in main
        ],
    }


# ---------------------------------------------------------------------------
# Figures


def draw_figures(
    output: Path,
    summary: Mapping[str, Any],
    bands: Bootstrap,
    by_year: Mapping[int, tuple[int, int]],
    germany: Mapping[str, Any],
    divisions: Sequence[dict[str, Any]],
    pre: int,
    post: int,
) -> None:
    from medium_research.visualisation import FigureMetadata, FigureProfile, export_pair

    figure_module = import_module("matplotlib.figure")
    figures = output / "figures"
    figures.mkdir(exist_ok=True)
    horizons = list(range(-pre, post + 1))
    blue, red, grey = "#1f4e79", "#b5402a", "#7a7a7a"

    def new_figure(profile: FigureProfile) -> Any:
        return figure_module.Figure(
            figsize=(profile.width_inches, profile.height_inches), layout="constrained"
        )

    meta = FigureMetadata(
        figure_id="pass-through-by-horizon",
        title="Cumulative VAT pass-through, EU 2007-2025",
        caption=(
            "Share of the mechanical tax change visible in the price of the same COICOP class, "
            "relative to the same class in member states without a tax change, by month since the "
            "change. Shaded "
            "bands are 90% bootstrap intervals over reform episodes."
        ),
        alt_text="Two lines by month since a VAT change, for increases and decreases, with bands.",
        source="Eurostat prc_hicp_midx and prc_hicp_cind, own calculations.",
        data_kind="empirical",
    )

    def draw_horizons(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        for key, colour, label in (("increase", red, "Increases"), ("decrease", blue, "Decreases")):
            axes.fill_between(
                horizons, bands.lower[key], bands.upper[key], color=colour, alpha=0.15, lw=0
            )
            axes.plot(
                horizons, summary[f"rho_{key}"], color=colour, lw=2, marker="o", ms=3, label=label
            )
        axes.axhline(1, color="#444444", lw=0.8)
        axes.axhline(0, color="#444444", lw=0.6)
        axes.axvline(-0.5, color="#444444", lw=0.8, ls=":")
        axes.set_xticks(list(range(-pre, post + 1, 2)))
        axes.set_xlabel("Months since the tax change")
        axes.set_ylabel("Cumulative pass-through (1 = full)")
        axes.legend(frameon=False, fontsize=profile.font_points)
        axes.grid(alpha=0.25)
        if profile.show_title:
            axes.set_title(meta.title, fontsize=profile.font_points + 2)
        return figure

    export_pair(figures, meta, draw_horizons, height_ratio=0.55)

    meta_years = FigureMetadata(
        figure_id="events-by-year",
        title="Product tax changes in the event sample, by year",
        caption=(
            "Number of country-by-class tax changes of at least one log point that meet the "
            "clean-window "
            "and control rules, by year and direction."
        ),
        alt_text="Bar chart of increases above and decreases below zero, by year, 2007 to 2025.",
        source="Eurostat prc_hicp_midx and prc_hicp_cind, own calculations.",
        data_kind="empirical",
    )

    def draw_years(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        years = sorted(by_year)
        axes.bar(years, [by_year[y][0] for y in years], color=red, label="Increases")
        axes.bar(years, [-by_year[y][1] for y in years], color=blue, label="Decreases")
        axes.axhline(0, color="#444444", lw=0.6)
        axes.set_xticks(years[::2])
        axes.set_xlabel("Year")
        axes.set_ylabel("Events (decreases below zero)")
        axes.legend(frameon=False, fontsize=profile.font_points)
        axes.grid(axis="y", alpha=0.25)
        if profile.show_title:
            axes.set_title(meta_years.title, fontsize=profile.font_points + 2)
        return figure

    export_pair(figures, meta_years, draw_years, height_ratio=0.45)

    weighted = germany["weighted"]
    months = list(weighted["mean_gap_from_june"])
    meta_de = FigureMetadata(
        figure_id="germany-2020",
        title="Germany 2020: the VAT cut and its reversal in consumer prices",
        caption=(
            "Expenditure-weighted mean over the COICOP classes that had both the July 2020 cut "
            "and the January 2021 reversal: price relative to the same classes in member states "
            "without tax changes, and the price path that full and immediate pass-through would "
            "produce, both in log "
            "points relative to June 2020."
        ),
        alt_text="Step line for the tax path and a line for observed relative prices, 2020-2021.",
        source="Eurostat prc_hicp_midx, prc_hicp_cind and prc_hicp_inw, own calculations.",
        data_kind="empirical",
    )

    def draw_germany(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        xs = list(range(len(months)))
        axes.step(
            xs,
            [100 * weighted["mean_cumulative_tax_path"][m] for m in months],
            where="mid",
            color=grey,
            lw=1.6,
            ls="--",
            label="Full and immediate pass-through",
        )
        axes.plot(
            xs,
            [100 * weighted["mean_gap_from_june"][m] for m in months],
            color=blue,
            lw=2,
            marker="o",
            ms=3,
            label="Observed, relative to controls",
        )
        axes.axhline(0, color="#444444", lw=0.6)
        axes.set_xticks(xs[::3])
        axes.set_xticklabels([m for m in months][::3], fontsize=profile.font_points - 1)
        axes.set_ylabel("Change since June 2020 (log points, %)")
        axes.legend(frameon=False, fontsize=profile.font_points)
        axes.grid(alpha=0.25)
        if profile.show_title:
            axes.set_title(meta_de.title, fontsize=profile.font_points + 2)
        return figure

    export_pair(figures, meta_de, draw_germany, height_ratio=0.5)

    meta_div = FigureMetadata(
        figure_id="pass-through-by-division",
        title="Pass-through six months after the change, by COICOP division",
        caption=(
            "Cumulative pass-through at six months, pooling increases and decreases, for "
            "divisions with at "
            "least 20 events; bars are 90% bootstrap intervals over reform episodes."
        ),
        alt_text="Dot plot of pass-through by spending division with interval bars.",
        source="Eurostat prc_hicp_midx and prc_hicp_cind, own calculations.",
        data_kind="empirical",
    )

    def draw_divisions(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        ordered = sorted(divisions, key=lambda d: d["rho"])
        ys = list(range(len(ordered)))
        for y, item in zip(ys, ordered, strict=True):
            axes.plot(
                [item["lower"], item["upper"]],
                [y, y],
                color="#c9c9c9",
                lw=4,
                solid_capstyle="round",
            )
            axes.plot([item["rho"]], [y], "o", color=blue, ms=5)
        axes.set_yticks(ys)
        axes.set_yticklabels(
            [f"{d['label']} ({d['events']})" for d in ordered], fontsize=profile.font_points - 1
        )
        axes.axvline(1, color="#444444", lw=0.8)
        axes.axvline(0, color=red, lw=0.8, ls="--")
        axes.set_xlabel("Cumulative pass-through at six months (1 = full)")
        axes.grid(axis="x", alpha=0.25)
        if profile.show_title:
            axes.set_title(meta_div.title, fontsize=profile.font_points + 2)
        return figure

    export_pair(figures, meta_div, draw_divisions, height_ratio=0.6)


# ---------------------------------------------------------------------------
# Main


DIVISIONS = {
    "CP01": "Food and non-alcoholic beverages",
    "CP02": "Alcohol and tobacco",
    "CP03": "Clothing and footwear",
    "CP04": "Housing, water and energy",
    "CP05": "Furnishings and household goods",
    "CP06": "Health",
    "CP07": "Transport",
    "CP08": "Communications",
    "CP09": "Recreation and culture",
    "CP10": "Education",
    "CP11": "Restaurants and hotels",
    "CP12": "Miscellaneous goods and services",
}


def rounded(value: object) -> object:
    if isinstance(value, float):
        return None if math.isnan(value) else round(value, 6)
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [rounded(v) for v in value]
    return value


def main(argv: Sequence[str] | None = None, *, with_figures: bool = True) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--registry-root", type=Path)
    source.add_argument("--inputs", type=Path, help="Offline SDK report written by the runner")
    parser.add_argument("--seed", type=int, default=20261208)
    args = parser.parse_args(argv)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    rows = input_rows(config, args.registry_root, args.inputs)
    months = month_range(str(config["first_month"]), str(config["last_month"]))
    price = logs_from_rows(rows["prices"], months)
    constant = logs_from_rows(rows["constant_tax"], months)
    weights = weights_from_rows(rows["weights"][0])
    shock = shocks(price, constant)
    output: Path = args.output_dir
    (output / "results").mkdir(parents=True, exist_ok=True)

    all_classes = {coicop for _, coicop in shock}
    primary_classes = all_classes - set(config["excluded_classes"])
    pre, post = int(config["pre_horizon"]), int(config["post_horizon"])
    horizons = pre + post + 1
    index_of = {h: h + pre for h in range(-pre, post + 1)}

    def run(classes: set[str], **overrides: Any) -> list[Event]:
        settings = {
            "threshold": float(config["event_threshold"]),
            "other": float(config["other_event_threshold"]),
            "window": int(config["clean_window"]),
            "pre": pre,
            "post": post,
            "minimum_controls": int(config["minimum_controls"]),
        } | overrides
        return find_events(price, shock, classes, **settings)

    events = run(primary_classes)
    summary = summarise(events, horizons)
    bands = bootstrap(
        events,
        horizons,
        int(config["bootstrap_replications"]),
        args.seed,
        cast(Sequence[float], config["bootstrap_interval"]),
    )
    h6 = index_of[int(config["primary_horizon"])]
    primary = {
        "rho6_increase": summary["rho_increase"][h6],
        "rho6_increase_interval": [bands.lower["increase"][h6], bands.upper["increase"][h6]],
        "rho6_decrease": summary["rho_decrease"][h6],
        "rho6_decrease_interval": [bands.lower["decrease"][h6], bands.upper["decrease"][h6]],
        "rho6_difference": summary["rho_increase"][h6] - summary["rho_decrease"][h6],
        "rho6_difference_interval": [bands.lower["difference"][h6], bands.upper["difference"][h6]],
        "rho6_pooled": summary["rho_pooled"][h6],
        "rho6_pooled_interval": [bands.lower["pooled"][h6], bands.upper["pooled"][h6]],
    }
    secondary = {
        f"h{h}": {
            key: summary[f"rho_{key}"][index_of[h]] for key in ("increase", "decrease", "pooled")
        }
        | {
            f"{key}_interval": [bands.lower[key][index_of[h]], bands.upper[key][index_of[h]]]
            for key in ("increase", "decrease", "difference", "pooled")
        }
        for h in cast(Sequence[int], config["secondary_horizons"])
    }
    pre_trend = {
        f"h{h}": {key: summary[f"rho_{key}"][index_of[h]] for key in ("increase", "decrease")}
        for h in range(-pre, -1)
    }

    # Divisions.
    divisions: list[dict[str, Any]] = []
    for code, label in DIVISIONS.items():
        members = [e for e in events if e.coicop.startswith(code)]
        if len(members) < int(config["division_minimum_events"]):
            continue
        band = bootstrap(
            members,
            horizons,
            int(config["bootstrap_replications"]),
            args.seed,
            cast(Sequence[float], config["bootstrap_interval"]),
        )
        stats = summarise(members, horizons)
        divisions.append(
            {
                "division": code,
                "label": label,
                "events": len(members),
                "increases": stats["increases"],
                "decreases": stats["decreases"],
                "rho": stats["rho_pooled"][h6],
                "lower": band.lower["pooled"][h6],
                "upper": band.upper["pooled"][h6],
                "rho_increase": stats["rho_increase"][h6] if stats["increases"] else math.nan,
                "rho_decrease": stats["rho_decrease"][h6] if stats["decreases"] else math.nan,
            }
        )

    # Robustness.
    robustness: list[dict[str, Any]] = []

    def record(name: str, sample: list[Event]) -> None:
        stats = summarise(sample, horizons)
        robustness.append(
            {
                "variant": name,
                "events": stats["events"],
                "increases": stats["increases"],
                "decreases": stats["decreases"],
                "rho6_increase": stats["rho_increase"][h6],
                "rho6_decrease": stats["rho_decrease"][h6],
                "rho6_pooled": stats["rho_pooled"][h6],
                "rho12_increase": stats["rho_increase"][index_of[12]],
                "rho12_decrease": stats["rho_decrease"][index_of[12]],
            }
        )

    record("primary", events)
    for value in cast(Mapping[str, Any], config["robustness"])["event_thresholds"]:
        record(f"event threshold {value}", run(primary_classes, threshold=float(value)))
    record(
        "clean window 6 months",
        run(primary_classes, window=int(config["robustness"]["clean_window_short"])),
    )
    record("median of controls", run(primary_classes, median_controls=True))
    record("all 95 classes", run(all_classes))

    # Post-hoc estimators added after the episode checks (recorded as deviations in the README).
    post_hoc: dict[str, Any] = {}
    seasonal_post = min(post, 11)
    seasonal = run(primary_classes, seasonal=True, post=seasonal_post)
    seasonal_stats = summarise(seasonal, pre + seasonal_post + 1)
    post_hoc["seasonal_difference"] = {
        "events": seasonal_stats["events"],
        "increases": seasonal_stats["increases"],
        "decreases": seasonal_stats["decreases"],
        "rho_increase": {str(h): seasonal_stats["rho_increase"][h + pre] for h in (0, 3, 6, 11)},
        "rho_decrease": {str(h): seasonal_stats["rho_decrease"][h + pre] for h in (0, 3, 6, 11)},
        "rho_pooled": {str(h): seasonal_stats["rho_pooled"][h + pre] for h in (0, 3, 6, 11)},
    }
    triple = within_country_adjusted(
        events,
        price,
        shock,
        primary_classes,
        other=float(config["other_event_threshold"]),
        window=int(config["clean_window"]),
        pre=pre,
        post=post,
        minimum_controls=int(config["minimum_controls"]),
    )
    triple_stats = summarise(triple, horizons)
    triple_bands = bootstrap(
        triple,
        horizons,
        int(config["bootstrap_replications"]),
        args.seed,
        cast(Sequence[float], config["bootstrap_interval"]),
    )
    post_hoc["within_country"] = {
        "events": triple_stats["events"],
        "increases": triple_stats["increases"],
        "decreases": triple_stats["decreases"],
        "rho_increase": {str(h): triple_stats["rho_increase"][index_of[h]] for h in (0, 3, 6, 12)},
        "rho_decrease": {str(h): triple_stats["rho_decrease"][index_of[h]] for h in (0, 3, 6, 12)},
        "rho_pooled": {str(h): triple_stats["rho_pooled"][index_of[h]] for h in (0, 3, 6, 12)},
        "interval_increase": {
            str(h): [
                triple_bands.lower["increase"][index_of[h]],
                triple_bands.upper["increase"][index_of[h]],
            ]
            for h in (0, 6, 12)
        },
        "interval_decrease": {
            str(h): [
                triple_bands.lower["decrease"][index_of[h]],
                triple_bands.upper["decrease"][index_of[h]],
            ]
            for h in (0, 6, 12)
        },
        "interval_difference": {
            str(h): [
                triple_bands.lower["difference"][index_of[h]],
                triple_bands.upper["difference"][index_of[h]],
            ]
            for h in (0, 6, 12)
        },
    }
    episodes: dict[tuple[str, int], list[Event]] = defaultdict(list)
    for e in events:
        episodes[e.episode].append(e)
    post_hoc["largest_episodes"] = [
        {
            "geo": geo,
            "month": months[t0],
            "classes": len(members),
            "mean_shock": math.fsum(e.shock for e in members) / len(members),
            "rho0": pass_through(members, horizons)[index_of[0]],
            "rho6": pass_through(members, horizons)[index_of[6]],
            "rho12": pass_through(members, horizons)[index_of[12]],
        }
        for (geo, t0), members in sorted(
            episodes.items(), key=lambda item: (-len(item[1]), item[0])
        )[:15]
    ]

    # The same episodes under the two post-hoc estimators, for the episode-level checks.
    seasonal_episodes: dict[tuple[str, int], list[Event]] = defaultdict(list)
    for e in seasonal:
        seasonal_episodes[e.episode].append(e)
    triple_episodes: dict[tuple[str, int], list[Event]] = defaultdict(list)
    for e in triple:
        triple_episodes[e.episode].append(e)
    seasonal_horizons = pre + seasonal_post + 1
    comparison: list[dict[str, Any]] = []
    for item in post_hoc["largest_episodes"]:
        key = (str(item["geo"]), months.index(str(item["month"])))
        row: dict[str, Any] = {"geo": key[0], "month": item["month"]}
        row |= {f"primary_rho{h}": item[f"rho{h}"] for h in (0, 6, 12)}
        members = seasonal_episodes.get(key, [])
        path = pass_through(members, seasonal_horizons) if members else None
        row["seasonal_classes"] = len(members)
        for h in (0, 6, seasonal_post):
            row[f"seasonal_rho{h}"] = path[h + pre] if path else math.nan
        members = triple_episodes.get(key, [])
        path = pass_through(members, horizons) if members else None
        row["within_classes"] = len(members)
        row["within_untaxed_classes_median"] = (
            float(median(e.controls for e in members)) if members else math.nan
        )
        for h in (0, 6, 12):
            row[f"within_rho{h}"] = path[index_of[h]] if path else math.nan
        comparison.append(row)
    post_hoc["episode_comparison"] = comparison

    # Germany 2020, all classes and food only (COICOP group 01.1).
    germany = germany_case(price, shock, weights, months, config, all_classes)
    food = {c for c in all_classes if c.startswith("CP011")}
    germany_food = germany_case(price, shock, weights, months, config, food)
    germany["food_weighted"] = {
        key: germany_food["weighted"][key]
        for key in ("classes", "weight_share_per_mille", "rho_cut", "rho_reversal")
    }

    # One event in full, as a worked example.
    example = cast(Mapping[str, str], config["example_event"])
    example_month = months.index(example["month"])
    worked = next(
        e
        for e in events
        if e.geo == example["geo"] and e.coicop == example["coicop"] and e.month == example_month
    )
    example_event = {
        "geo": worked.geo,
        "coicop": worked.coicop,
        "month": example["month"],
        "shock": worked.shock,
        "controls": worked.controls,
        "difference_by_horizon": {str(h): worked.path[index_of[h]] for h in range(-pre, post + 1)},
    }

    # Events by year.
    by_year: dict[int, tuple[int, int]] = {}
    for e in events:
        year = int(months[e.month][:4])
        up, down = by_year.get(year, (0, 0))
        by_year[year] = (up + (e.shock > 0), down + (e.shock < 0))

    # Outputs.
    with (output / "results" / "events.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(
            [
                "geo",
                "coicop",
                "month",
                "shock",
                "controls",
                *[f"d_{h}" for h in range(-pre, post + 1)],
            ]
        )
        for e in events:
            writer.writerow(
                [
                    e.geo,
                    e.coicop,
                    months[e.month],
                    round(e.shock, 6),
                    e.controls,
                    *[round(v, 6) for v in e.path],
                ]
            )
    with (output / "results" / "robustness.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(list(robustness[0]))
        for row in robustness:
            writer.writerow([rounded(v) for v in row.values()])
    estimates = {
        "study_id": "eu-tax-incidence",
        "analysis_id": "vat-pass-through",
        **provenance(config, args.inputs),
        "seed": args.seed,
        "primary_classes": sorted(primary_classes),
        "sample": {
            k: summary[k]
            for k in (
                "events",
                "increases",
                "decreases",
                "episodes",
                "episodes_increase",
                "episodes_decrease",
                "median_controls",
                "mean_abs_shock",
            )
        },
        "countries_with_events": sorted({e.geo for e in events}),
        "primary": primary,
        "secondary": secondary,
        "pre_trend": pre_trend,
        "rho_by_horizon": {
            key: {str(h): summary[f"rho_{key}"][index_of[h]] for h in range(-pre, post + 1)}
            for key in ("increase", "decrease", "pooled")
        },
        "bands_by_horizon": {
            key: {
                str(h): [bands.lower[key][index_of[h]], bands.upper[key][index_of[h]]]
                for h in range(-pre, post + 1)
            }
            for key in ("increase", "decrease", "difference", "pooled")
        },
        "divisions": divisions,
        "events_by_year": {
            str(y): {"increases": v[0], "decreases": v[1]} for y, v in sorted(by_year.items())
        },
        "germany_2020": germany,
        "example_event": example_event,
        "post_hoc": post_hoc,
    }
    (output / "results" / "estimates.json").write_text(
        json.dumps(rounded(estimates), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    if with_figures:
        draw_figures(output, summary, bands, by_year, germany, divisions, pre, post)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
