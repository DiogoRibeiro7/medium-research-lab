"""Part 6: corporate income tax, an EU event study and Hungary's 2017 cut.

Part A stacks every change of at least 2 points in an EU country's combined
statutory corporate income tax rate (OECD Corporate Tax Statistics) and compares
the country's real compensation per employee, adjusted wage share, investment
and corporate tax revenue (AMECO) with countries whose rate did not move, per
point of cut, against the static benchmark *b*(*θ*) = *θ* R (τ0 - τ1) / τ0 / W.

Part B fits a synthetic control to Hungary's labour cost index for wages and
salaries, and for other labour costs, around the package of November 2016 (flat
9 % corporate tax, employer contribution cut, minimum wage rises), and sets the
gap against the benchmarks of each part of the package. The design is in the
study README.

Inputs are the curated platform tables named in the runner's offline report
(``--inputs``) or the canonical registry files after their SHA-256 check
(``--registry-root``).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import io
import json
import math
import random
import statistics
import sys
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from types import ModuleType
from typing import Any, cast

from medium_research.synthetic_control import placebo_test

PART1_PATH = Path(__file__).resolve().parents[1] / "payroll-contribution-shift" / "analysis.py"
#: Curated tables named in ``article-data.json`` and the runner's report.
INPUT_NAMES = ("cit", "contributions", "ameco", "labour_cost_index", "minimum_wages")
Series = dict[str, dict[int, float]]


def part1() -> ModuleType:
    """The Part 1 module, for its JSON-stat reader and labour cost index panel."""
    spec = importlib.util.spec_from_file_location("eu_tax_incidence_part1", PART1_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(PART1_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------
# Inputs


def verified(registry_root: Path, config: Mapping[str, Any]) -> dict[str, Path]:
    """Every pinned registry file, refused if its SHA-256 differs from the pin."""
    paths: dict[str, Path] = {}
    pins = cast(Mapping[str, Mapping[str, str]], config["registry_files"])
    for dataset, files in pins.items():
        for name, expected in files.items():
            path = registry_root / "datasets" / dataset / "raw" / name
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest != expected:
                raise ValueError(f"{name}: SHA-256 {digest} differs from pinned {expected}")
            paths[name] = path
    return paths


def oecd_series(path: Path, measure: str) -> Series:
    """Annual values by ISO3 country from an OECD SDMX-CSV response."""
    result: Series = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["MEASURE"] != measure or not row["OBS_VALUE"]:
                continue
            result.setdefault(row["REF_AREA"], {})[int(row["TIME_PERIOD"])] = float(
                row["OBS_VALUE"]
            )
    return result


def oecd_series_from_rows(rows: Sequence[Mapping[str, Any]], measure: str) -> Series:
    """The same series from a curated OECD table (SDMX-CSV code columns)."""
    result: Series = {}
    for row in rows:
        if row["MEASURE"] != measure or row["OBS_VALUE"] is None:
            continue
        result.setdefault(str(row["REF_AREA"]), {})[int(row["TIME_PERIOD"])] = float(
            row["OBS_VALUE"]
        )
    return result


def ameco_from_rows(
    rows: Sequence[Mapping[str, Any]], codes: Mapping[str, str], last_year: int
) -> dict[str, Series]:
    """The same AMECO series from the curated AMECO table (one row per value)."""
    wanted = {suffix: name for name, suffix in codes.items()}
    result: dict[str, Series] = {name: {} for name in codes}
    for row in rows:
        name = wanted.get(str(row["variable"]))
        geo = str(row["geo"])
        if name is None or len(geo) != 3 or int(row["year"]) > last_year:
            continue
        iso = "ROU" if geo == "ROM" else geo
        result[name].setdefault(iso, {})[int(row["year"])] = float(row["value"])
    return result


def read_platform(report_path: Path) -> dict[str, list[dict[str, Any]]]:
    """Read the verified Parquet files named in the runner's offline SDK report."""
    report = json.loads(report_path.read_text(encoding="utf-8"))
    datasets = cast(Mapping[str, Mapping[str, Any]], report["datasets"])
    if set(datasets) != set(INPUT_NAMES):
        raise ValueError(f"Expected platform inputs {sorted(INPUT_NAMES)}, got {sorted(datasets)}")
    parquet = import_module("pyarrow.parquet")
    p1 = part1()
    rows: dict[str, list[dict[str, Any]]] = {}
    for name, entry in datasets.items():
        path = Path(str(entry["path"]))
        columns = list(cast(Sequence[str], entry["selected_columns"]))
        if name in {"labour_cost_index", "minimum_wages"}:
            rows[name] = p1.read_parquet_rows(path, columns)  # read_jsonstat's row shape
        else:
            rows[name] = parquet.read_table(path, columns=columns).to_pylist()
    return rows


def ameco_series(path: Path, codes: Mapping[str, str], last_year: int) -> dict[str, Series]:
    """AMECO series by variable and ISO3 country, years up to ``last_year``.

    ``codes`` maps a variable name to its AMECO code suffix (``1.0.0.0.HWCDW``).
    AMECO writes Romania as ROM, returned here as ROU.
    """
    wanted = {suffix: name for name, suffix in codes.items()}
    result: dict[str, Series] = {name: {} for name in codes}
    with zipfile.ZipFile(path) as archive:
        for member in sorted(archive.namelist()):
            with archive.open(member) as raw:
                lines = io.TextIOWrapper(raw, encoding="latin-1").read().splitlines()
            header = lines[0].rstrip(";").split(";")
            years = {i: int(h) for i, h in enumerate(header) if h.isdigit()}
            for line in lines[1:]:
                fields = line.rstrip(";").split(";")
                country, _, suffix = fields[0].partition(".")
                name = wanted.get(suffix)
                if name is None or len(country) != 3:
                    continue
                iso = "ROU" if country == "ROM" else country
                values = {
                    year: float(fields[i])
                    for i, year in years.items()
                    if year <= last_year and i < len(fields) and fields[i] not in ("NA", "")
                }
                result[name][iso] = values
    return result


# ---------------------------------------------------------------------------
# Part A: events and the stacked estimator


@dataclass(frozen=True, slots=True)
class Event:
    country: str
    year: int
    rate_before: float
    rate_after: float

    @property
    def cut(self) -> float:
        """Size of the cut in points (negative for a rise)."""
        return self.rate_before - self.rate_after


def find_events(rates: Series, threshold: float, first: int, last: int) -> list[Event]:
    """Year-on-year changes of at least ``threshold`` points, first year at the new rate."""
    events = []
    for country, series in sorted(rates.items()):
        for year in range(first, last + 1):
            if year in series and year - 1 in series:
                before, after = series[year - 1], series[year]
                if abs(after - before) >= threshold:
                    events.append(Event(country, year, before, after))
    return events


def stable(rates: Mapping[int, float], first: int, last: int, threshold: float) -> bool:
    """No change of ``threshold`` points or more in any year from ``first`` to ``last``."""
    return all(
        year in rates and year - 1 in rates and abs(rates[year] - rates[year - 1]) < threshold
        for year in range(first, last + 1)
    )


def isolated(event: Event, rates: Series, window: tuple[int, int], threshold: float) -> bool:
    """No other change of ``threshold`` points or more in the event's window."""
    series = rates[event.country]
    return all(
        year == event.year
        or (
            year in series
            and year - 1 in series
            and abs(series[year] - series[year - 1]) < threshold
        )
        for year in range(event.year + window[0], event.year + window[1] + 1)
    )


def controls(
    event: Event, rates: Series, outcome: Series, window: tuple[int, int], threshold: float
) -> list[str]:
    """Countries whose rate moved by less than ``threshold`` in every year of the window."""
    first, last = event.year + window[0], event.year + window[1]
    return sorted(
        c
        for c, series in rates.items()
        if c != event.country
        and stable(series, first, last, threshold)
        and all(y in outcome.get(c, {}) for y in range(first - 1, last + 1))
    )


def event_effects(
    event: Event, outcome: Series, peers: Sequence[str], window: tuple[int, int]
) -> dict[int, float] | None:
    """Change from *e* = -1 in the event country minus the mean change in its controls."""
    own = outcome.get(event.country, {})
    base = event.year - 1
    if not peers or base not in own:
        return None
    effects: dict[int, float] = {}
    for e in range(window[0], window[1] + 1):
        year = event.year + e
        if year not in own:
            return None
        peer_change = statistics.fmean(outcome[c][year] - outcome[c][base] for c in peers)
        effects[e] = (own[year] - own[base]) - peer_change
    return effects


def slope(pairs: Sequence[tuple[float, float]]) -> float | None:
    """Least-squares slope through the origin of effect on cut size."""
    denominator = math.fsum(cut * cut for cut, _ in pairs)
    if denominator == 0:
        return None
    return math.fsum(cut * effect for cut, effect in pairs) / denominator


@dataclass(frozen=True, slots=True)
class Stack:
    """Effects of each event, by event time, for one outcome."""

    events: tuple[Event, ...]
    effects: tuple[dict[int, float], ...]

    def per_point(self, e: int, keep: Sequence[int] | None = None) -> float | None:
        indices = range(len(self.events)) if keep is None else keep
        return slope([(self.events[i].cut, self.effects[i][e]) for i in indices])

    def per_point_for(self, e: int, keys: Sequence[tuple[str, int]]) -> float | None:
        """Per-point effect for the events named by (country, year), repeats allowed."""
        position = {(ev.country, ev.year): i for i, ev in enumerate(self.events)}
        return self.per_point(e, [position[k] for k in keys if k in position])


def build_stack(
    events: Sequence[Event],
    rates: Series,
    outcome: Series,
    window: tuple[int, int],
    threshold_controls: float,
) -> Stack:
    kept_events, kept_effects = [], []
    for event in events:
        peers = controls(event, rates, outcome, window, threshold_controls)
        effects = event_effects(event, outcome, peers, window)
        if effects is not None:
            kept_events.append(event)
            kept_effects.append(effects)
    return Stack(tuple(kept_events), tuple(kept_effects))


def benchmark_per_point(event: Event, revenue: Series, wages: Series, gdp: Series) -> float | None:
    """*b*(1) per point of cut: R / (τ0 * W), in log points of the wage bill."""
    year = event.year - 1
    try:
        r = revenue[event.country][year] / gdp[event.country][year]
        w = wages[event.country][year] / gdp[event.country][year]
    except KeyError:
        return None
    return r / (event.rate_before * w)


@dataclass(frozen=True, slots=True)
class Interval:
    estimate: float
    standard_error: float
    low: float
    high: float

    def as_json(self, scale: float = 1.0, digits: int = 3) -> dict[str, Any]:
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


def country_bootstrap(
    statistic: Callable[[Sequence[int]], Mapping[str, float | None]],
    events: Sequence[Event],
    replications: int,
    seed: int,
) -> dict[str, Interval]:
    """Resample countries with replacement; all events of a drawn country enter together."""
    by_country: dict[str, list[int]] = {}
    for i, event in enumerate(events):
        by_country.setdefault(event.country, []).append(i)
    countries = sorted(by_country)
    point = statistic(list(range(len(events))))
    rng = random.Random(seed)
    draws: dict[str, list[float]] = {k: [] for k, v in point.items() if v is not None}
    for _ in range(replications):
        chosen = [rng.choice(countries) for _ in countries]
        indices = [i for c in chosen for i in by_country[c]]
        replicate = statistic(indices)
        for key in draws:
            value = replicate.get(key)
            if value is not None:
                draws[key].append(value)
    result = {}
    for key, values in draws.items():
        result[key] = Interval(
            cast(float, point[key]),
            statistics.stdev(values),
            percentile(values, 0.05),
            percentile(values, 0.95),
        )
    return result


def placebo_slopes(
    rates: Series,
    outcome: Series,
    cuts: Sequence[float],
    years: tuple[int, int],
    window: tuple[int, int],
    threshold: float,
    e: int,
    draws: int,
    seed: int,
) -> list[float]:
    """Per-point effects of false events at stable country-years, with real cut sizes."""
    candidates = [
        (c, y)
        for c, series in sorted(rates.items())
        for y in range(years[0], years[1] + 1)
        if stable(series, y + window[0], y + window[1], threshold)
        and all(t in outcome.get(c, {}) for t in range(y + window[0] - 1, y + window[1] + 1))
    ]
    rng = random.Random(seed)
    slopes = []
    for _ in range(draws):
        sample = [rng.choice(candidates) for _ in cuts]
        pairs = []
        for (country, year), cut in zip(sample, cuts, strict=True):
            fake = Event(country, year, cut, 0.0)
            peers = controls(fake, rates, outcome, window, threshold)
            effects = event_effects(fake, outcome, peers, window)
            if effects is not None:
                pairs.append((cut, effects[e]))
        value = slope(pairs)
        if value is not None:
            slopes.append(value)
    return slopes


def bundled(event: Event, contributions: Series, threshold: float) -> bool | None:
    """Did the employer contribution rate move by ``threshold`` points in g-1, g or g+1?"""
    series = contributions.get(event.country)
    if series is None:
        return None
    for year in (event.year - 1, event.year, event.year + 1):
        if (
            year in series
            and year - 1 in series
            and abs(series[year] - series[year - 1]) >= threshold
        ):
            return True
    return False


# ---------------------------------------------------------------------------
# Run


def outcomes_from_ameco(ameco: Mapping[str, Series]) -> dict[str, Series]:
    """Log real compensation per employee and three shares of GDP, in points."""
    result: dict[str, Series] = {"real_pay": {}, "wage_share": {}, "investment": {}, "cit": {}}
    for country, pay in ameco["pay"].items():
        deflator = ameco["deflator"].get(country, {})
        result["real_pay"][country] = {
            y: 100 * math.log(v / deflator[y]) for y, v in pay.items() if y in deflator and v > 0
        }
    result["wage_share"] = {c: dict(s) for c, s in ameco["wage_share"].items()}
    for name, numerator in (("investment", "gfcf"), ("cit", "cit_revenue")):
        for country, series in ameco[numerator].items():
            gdp = ameco["gdp"].get(country, {})
            result[name][country] = {y: 100 * v / gdp[y] for y, v in series.items() if gdp.get(y)}
    return result


def run_panel(
    config: Mapping[str, Any],
    rates: Series,
    contributions: Series,
    ameco: Mapping[str, Series],
) -> dict[str, Any]:
    panel = config["panel"]
    window = (int(panel["window"][0]), int(panel["window"][1]))
    threshold = float(panel["event_threshold"])
    control_threshold = float(panel["control_threshold"])
    reps, seed = int(config["bootstrap"]["replications"]), int(config["bootstrap"]["seed"])
    outcomes = outcomes_from_ameco(ameco)
    events = find_events(rates, threshold, int(panel["first_event"]), int(panel["last_event"]))
    stacks = {
        name: build_stack(events, rates, series, window, control_threshold)
        for name, series in outcomes.items()
    }
    pay_stack = stacks["real_pay"]
    bench = [
        benchmark_per_point(ev, ameco["cit_revenue"], ameco["compensation"], ameco["gdp"])
        for ev in pay_stack.events
    ]
    if any(b is None for b in bench):
        raise ValueError("Missing AMECO shares for an event")
    bench_values = [cast(float, b) for b in bench]
    events_e = list(range(window[0], window[1] + 1))
    last = window[1]

    def share(code: str, ev: Event) -> float:
        """Series ``code`` as a percentage of GDP in the year before the event."""
        return 100 * ameco[code][ev.country][ev.year - 1] / ameco["gdp"][ev.country][ev.year - 1]

    shares = [(share("cit_revenue", ev), share("compensation", ev)) for ev in pay_stack.events]
    peer_counts = [
        len(controls(ev, rates, outcomes["real_pay"], window, control_threshold))
        for ev in pay_stack.events
    ]
    last_effects = [effects[last] for effects in pay_stack.effects]

    def statistic(indices: Sequence[int]) -> dict[str, float | None]:
        result: dict[str, float | None] = {}
        keys = [(pay_stack.events[i].country, pay_stack.events[i].year) for i in indices]
        for name, stack in stacks.items():
            for e in events_e:
                result[f"{name}_e{e}"] = stack.per_point_for(e, keys)
        bench_slope = slope(
            [(pay_stack.events[i].cut, pay_stack.events[i].cut * bench_values[i]) for i in indices]
        )
        result["benchmark_per_point"] = bench_slope
        pay = result[f"real_pay_e{last}"]
        result["implied_theta"] = (
            None if pay is None or not bench_slope else pay / (bench_slope * 100)
        )
        return result

    intervals = country_bootstrap(statistic, pay_stack.events, reps, seed)

    def subset(keep: Sequence[int]) -> dict[str, Any]:
        if not keep:
            return {"events": 0}
        sub_events = [pay_stack.events[i] for i in keep]

        def sub_statistic(indices: Sequence[int]) -> dict[str, float | None]:
            return {
                f"real_pay_e{e}": pay_stack.per_point(e, [keep[i] for i in indices])
                for e in events_e
            }

        sub = country_bootstrap(sub_statistic, sub_events, reps, seed)
        return {
            "events": len(keep),
            "real_pay": {k: v.as_json(1, 3) for k, v in sub.items()},
        }

    flags = [
        bundled(ev, contributions, float(panel["bundling_threshold"])) for ev in pay_stack.events
    ]
    cuts_only = [i for i, ev in enumerate(pay_stack.events) if ev.cut > 0]
    unbundled = [i for i, f in enumerate(flags) if f is False]
    isolated_events = [
        i for i, ev in enumerate(pay_stack.events) if isolated(ev, rates, window, control_threshold)
    ]
    se = intervals[f"real_pay_e{last}"].standard_error
    median_bench = statistics.median(bench_values) * 100
    placebo = placebo_slopes(
        rates,
        outcomes["real_pay"],
        [ev.cut for ev in pay_stack.events],
        (int(panel["first_event"]), int(panel["last_event"])),
        window,
        control_threshold,
        last,
        int(panel["placebo_draws"]),
        seed,
    )
    actual = intervals[f"real_pay_e{last}"].estimate
    return {
        "events": [
            {
                "country": ev.country,
                "year": ev.year,
                "rate_before": ev.rate_before,
                "rate_after": ev.rate_after,
                "benchmark_b1_per_point": round(100 * b, 4),
                "bundled": f,
                "effect_real_pay_last": round(pay_stack.effects[i][last], 3),
            }
            for i, (ev, b, f) in enumerate(zip(pay_stack.events, bench_values, flags, strict=True))
        ],
        "events_found": len(events),
        "events_used": len(pay_stack.events),
        "events_by_outcome": {name: len(stack.events) for name, stack in stacks.items()},
        "countries": len({ev.country for ev in pay_stack.events}),
        "cuts": len(cuts_only),
        "per_point": {
            name: [
                {"event": e, **intervals[f"{name}_e{e}"].as_json(1, 3)}
                for e in events_e
                if f"{name}_e{e}" in intervals
            ]
            for name in stacks
        },
        "benchmark_per_point_b1": intervals["benchmark_per_point"].as_json(100, 4),
        "median_benchmark_b1_per_point": round(median_bench, 4),
        "median_cit_revenue_share_gdp": round(statistics.median(s[0] for s in shares), 2),
        "median_compensation_share_gdp": round(statistics.median(s[1] for s in shares), 2),
        "controls_per_event": {
            "min": min(peer_counts),
            "median": statistics.median(peer_counts),
            "max": max(peer_counts),
        },
        "effect_real_pay_last_sd": round(statistics.pstdev(last_effects), 2),
        "implied_theta": intervals["implied_theta"].as_json(1, 2),
        "minimum_detectable_per_point": round(2.8 * se, 3),
        "minimum_detectable_over_b05": round(2.8 * se / (0.5 * median_bench), 1),
        "cuts_only": subset(cuts_only),
        "unbundled_with_contribution_data": subset(unbundled),
        "bundled_events": sum(1 for f in flags if f),
        "unknown_bundling": sum(1 for f in flags if f is None),
        "isolated_events": subset(isolated_events),
        "placebo": {
            "draws": len(placebo),
            "per_point_ci90": [
                round(percentile(placebo, 0.05), 3),
                round(percentile(placebo, 0.95), 3),
            ],
            "share_at_least_as_large": round(
                sum(1 for v in placebo if abs(v) >= abs(actual)) / len(placebo), 3
            ),
        },
    }


# ---------------------------------------------------------------------------
# Part B: Hungary


EUROSTAT = {
    "AUT": "AT",
    "BEL": "BE",
    "BGR": "BG",
    "HRV": "HR",
    "CYP": "CY",
    "CZE": "CZ",
    "DNK": "DK",
    "EST": "EE",
    "FIN": "FI",
    "FRA": "FR",
    "DEU": "DE",
    "GRC": "EL",
    "HUN": "HU",
    "IRL": "IE",
    "ITA": "IT",
    "LVA": "LV",
    "LTU": "LT",
    "LUX": "LU",
    "MLT": "MT",
    "NLD": "NL",
    "POL": "PL",
    "PRT": "PT",
    "ROU": "RO",
    "SVK": "SK",
    "SVN": "SI",
    "ESP": "ES",
    "SWE": "SE",
}


def hungary_donors(config: Mapping[str, Any], rates: Series, contributions: Series) -> list[str]:
    case = config["hungary"]
    first, last = int(case["screen_years"][0]), int(case["screen_years"][1])
    threshold = float(case["screen_threshold"])
    return sorted(
        c
        for c in rates
        if c != "HUN"
        and c in contributions
        and stable(rates[c], first, last, threshold)
        and stable(contributions[c], first, last, threshold)
    )


def run_hungary(
    config: Mapping[str, Any],
    rates: Series,
    contributions: Series,
    ameco: Mapping[str, Series],
    panel: Any,
    minimum_wages: Mapping[str, Mapping[str, float]],
) -> dict[str, Any]:
    """``panel`` is Part 1's labour cost index panel, ``minimum_wages`` its wages by country."""
    p1 = part1()
    case = config["hungary"]
    quarters = p1.quarter_range(case["first_quarter"], case["last_quarter"])
    pre = quarters.index(case["first_post_quarter"])
    reference = [i for i, q in enumerate(quarters) if q.startswith(str(case["reference_year"]))]
    donors = hungary_donors(config, rates, contributions)
    result: dict[str, Any] = {"donors": donors}
    for component in ("D11", "D12_D4_MD5"):
        series: dict[str, list[float]] = {}
        for country in ["HUN", *donors]:
            values = panel.series(EUROSTAT[country], case["activity"], component, quarters)
            if values is None:
                continue
            logs = [100 * math.log(v) for v in values]
            base = statistics.fmean(logs[i] for i in reference)
            series[country] = [v - base for v in logs]
        test = placebo_test("HUN", series, pre)
        gaps = test.treated.gaps
        by_year = {
            str(year): round(
                statistics.fmean(
                    g for q, g in zip(quarters, gaps, strict=True) if q.startswith(str(year))
                ),
                2,
            )
            for year in range(
                int(case["first_post_quarter"][:4]), int(case["last_quarter"][:4]) + 1
            )
        }
        result[component] = {
            "donors_used": sorted(c for c in series if c != "HUN"),
            "weights": {
                k: round(v, 3) for k, v in sorted(test.treated.weights.items()) if v > 0.001
            },
            "pre_rmspe": round(test.treated.pre_rmspe, 3),
            "mean_gap_by_year": by_year,
            "rank": test.rmspe_ratio_rank,
            "units": len(test.placebos) + 1,
            "p_value": round(test.p_value, 3),
            "quarters": quarters,
            "treated": [round(v, 3) for v in series["HUN"]],
            "synthetic": [round(v, 3) for v in test.treated.synthetic],
        }
    year = int(case["reference_year"])
    r = ameco["cit_revenue"]["HUN"][year] / ameco["gdp"]["HUN"][year]
    w = ameco["compensation"]["HUN"][year] / ameco["gdp"]["HUN"][year]
    tau0, tau1 = float(case["rate_before"]), float(case["rate_after"])
    b1 = 100 * r * (tau0 - tau1) / tau0 / w
    # The top rate overstates the cut for profit taxed at 10 % before 2017. The
    # government's ex ante costing gives the share of revenue the cut was
    # expected to remove, which yields a lower benchmark with the same R and W.
    costing = case["costing"]
    cost_share = float(costing["revenue_cost_huf_bn"]) / float(costing["expected_revenue_huf_bn"])
    b1_costed = 100 * r * cost_share / w
    ssc = contributions["HUN"]
    contribution_steps = {
        str(y): round(100 * math.log((100 + ssc[y - 1]) / (100 + ssc[y])), 2)
        for y in range(year + 1, int(case["last_quarter"][:4]) + 1)
    }
    mw = minimum_wages.get("HU", {})
    result["benchmarks"] = {
        "cit_revenue_share_gdp": round(100 * r, 3),
        "compensation_share_gdp": round(100 * w, 3),
        "b_theta": {str(t): round(t * b1, 2) for t in (0.25, 0.5, 1.0)},
        "top_rate_revenue_share_cut": round(100 * (tau0 - tau1) / tau0, 1),
        "costed_revenue_share_cut": round(100 * cost_share, 1),
        "b_theta_costed": {str(t): round(t * b1_costed, 2) for t in (0.25, 0.5, 1.0)},
        "employer_rate": {
            str(y): ssc[y] for y in range(year - 1, int(case["last_quarter"][:4]) + 1)
        },
        "full_contribution_pass_through": contribution_steps,
        "full_contribution_pass_through_total": round(sum(contribution_steps.values()), 2),
        "minimum_wage_huf": {k: v for k, v in sorted(mw.items()) if "2015" <= k[:4] <= "2019"},
        "cit_revenue_share_gdp_by_year": {
            str(y): round(100 * ameco["cit_revenue"]["HUN"][y] / ameco["gdp"]["HUN"][y], 3)
            for y in range(year - 2, int(case["last_quarter"][:4]) + 1)
        },
    }
    return result


@dataclass(frozen=True, slots=True)
class Inputs:
    """Everything the analysis reads, whichever the source."""

    rates: Series
    contributions: Series
    ameco: dict[str, Series]
    panel: Any
    minimum_wages: Mapping[str, Mapping[str, float]]


def registry_inputs(config: Mapping[str, Any], paths: Mapping[str, Path]) -> Inputs:
    p1 = part1()
    files = cast(Mapping[str, str], config["files"])
    return Inputs(
        oecd_series(paths[files["cit"]], "CIT_C"),
        oecd_series(paths[files["contributions"]], "AV_R_EMPER_SSC"),
        ameco_series(
            paths[files["ameco"]],
            cast(Mapping[str, str], config["ameco_codes"]),
            int(config["last_year"]),
        ),
        p1.load_panel(paths[files["lci"]]),
        p1.minimum_wages(paths[files["minimum_wages"]]),
    )


def platform_inputs(config: Mapping[str, Any], report_path: Path) -> Inputs:
    p1 = part1()
    rows = read_platform(report_path)
    return Inputs(
        oecd_series_from_rows(rows["cit"], "CIT_C"),
        oecd_series_from_rows(rows["contributions"], "AV_R_EMPER_SSC"),
        ameco_from_rows(
            rows["ameco"],
            cast(Mapping[str, str], config["ameco_codes"]),
            int(config["last_year"]),
        ),
        p1.panel_from_rows(rows["labour_cost_index"]),
        p1.minimum_wages_from_rows(rows["minimum_wages"]),
    )


def run(config: Mapping[str, Any], inputs: Inputs) -> dict[str, Any]:
    rates, contributions, ameco = inputs.rates, inputs.contributions, inputs.ameco
    return {
        "panel": run_panel(config, rates, contributions, ameco),
        "secondary_panel": run_panel(
            {**config, "panel": {**config["panel"], **config["secondary_panel"]}},
            rates,
            contributions,
            ameco,
        ),
        "hungary": run_hungary(
            config,
            rates,
            contributions,
            ameco,
            inputs.panel,
            inputs.minimum_wages,
        ),
        "hungary_rates": {str(y): v for y, v in sorted(rates["HUN"].items())},
    }


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--registry-root", type=Path)
    source.add_argument("--inputs", type=Path, help="Offline SDK report written by the runner")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seed", type=int, help="Bootstrap seed (default: the config's)")
    parser.add_argument("--no-figures", action="store_true")
    args = parser.parse_args(argv)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    if args.seed is not None:
        config["bootstrap"] = {**config["bootstrap"], "seed": args.seed}
    if args.registry_root is not None:
        inputs = registry_inputs(config, verified(args.registry_root, config))
    else:
        inputs = platform_inputs(config, args.inputs)
    results = run(config, inputs)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    if not args.no_figures:
        draw_figures(args.output_dir, results)


def draw_figures(output: Path, results: Mapping[str, Any]) -> None:
    """Two figures: the EU panel per point of cut, and Hungary against its synthetic control."""
    from medium_research.visualisation import FigureMetadata, FigureProfile, export_pair

    figure_module = import_module("matplotlib.figure")
    figures = output / "figures"
    figures.mkdir(exist_ok=True)
    blue, orange = "#257de0", "#f47230"
    ink, muted = "#191919", "#666666"
    panel = results["panel"]
    bench = float(panel["benchmark_per_point_b1"]["estimate"])

    def style(axis: Any, profile: FigureProfile) -> None:
        axis.grid(alpha=0.2, color=muted, lw=0.6)
        axis.tick_params(labelsize=profile.font_points - 1, colors=ink)
        for side in ("top", "right"):
            axis.spines[side].set_visible(False)

    meta_panel = FigureMetadata(
        figure_id="corporate-tax-eu-event-study",
        title="EU corporate tax changes, per point of cut",
        caption=(
            "Stacked event study of 45 changes of at least 2 points in the combined statutory "
            "corporate income tax rate of an EU country, 2004 to 2017, against countries whose "
            "rate did not move. Left: log real compensation per employee, in log points per "
            "point of cut. Dotted lines: the static benchmark if workers bore half or all of "
            "the change in corporate tax revenue. Right: corporate tax revenue, in points of "
            "GDP per point of cut. Shaded: 90 % bootstrap interval over countries."
        ),
        alt_text="Left panel: a line near zero with a wide band covering both benchmark lines. "
        "Right panel: a line falling below zero after the change with a narrow band.",
        source="OECD Corporate Tax Statistics; European Commission, AMECO (autumn 2026); "
        "own calculations.",
        data_kind="empirical",
    )

    def draw_panel(profile: FigureProfile) -> Any:
        figure = figure_module.Figure(
            figsize=(profile.width_inches, profile.height_inches), layout="constrained"
        )
        left, right = figure.subplots(1, 2)
        for axis, name, label in (
            (left, "real_pay", "Log points per point of cut"),
            (right, "cit", "Points of GDP per point of cut"),
        ):
            curve = panel["per_point"][name]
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
            axis.set_xlabel("Years relative to the change", fontsize=profile.font_points, color=ink)
            axis.set_ylabel(label, fontsize=profile.font_points, color=ink)
            style(axis, profile)
        for share, text in ((0.5, "Workers bear half"), (1.0, "Workers bear all")):
            left.axhline(share * bench, color=ink, lw=1, ls=":")
            left.annotate(
                text,
                (2, share * bench),
                xytext=(0, 3),
                textcoords="offset points",
                fontsize=profile.font_points - 2,
                color=ink,
                va="bottom",
                ha="right",
            )
        left.set_title("Real compensation per employee", fontsize=profile.font_points, color=ink)
        right.set_title("Corporate tax revenue", fontsize=profile.font_points, color=ink)
        if profile.show_title:
            figure.suptitle(meta_panel.title, fontsize=profile.font_points + 2, color=ink)
        return figure

    export_pair(figures, meta_panel, draw_panel, height_ratio=0.5)

    hungary = results["hungary"]
    meta_hu = FigureMetadata(
        figure_id="corporate-tax-hungary-labour-costs",
        title="Hungary's labour costs after the November 2016 package",
        caption=(
            "Labour cost index of the business economy, seasonally and calendar adjusted, in "
            "log points relative to the 2016 average. Hungary and its synthetic control built "
            "from EU countries whose corporate tax rate and employer contribution rate did not "
            "move by 1 point or more from 2015 to 2019. Left: wages and salaries. Right: other "
            "labour costs, mainly employer contributions."
        ),
        alt_text="Left: Hungary's wages rise faster than the synthetic after 2017. Right: "
        "Hungary's other labour costs drop sharply in early 2017.",
        source="Eurostat, labour cost index (lc_lci_r2_q); OECD; own calculations.",
        data_kind="empirical",
    )

    def draw_hungary(profile: FigureProfile) -> Any:
        figure = figure_module.Figure(
            figsize=(profile.width_inches, profile.height_inches), layout="constrained"
        )
        axes = figure.subplots(1, 2, sharey=True)
        for axis, component, title in (
            (axes[0], "D11", "Wages and salaries"),
            (axes[1], "D12_D4_MD5", "Other labour costs"),
        ):
            data = hungary[component]
            quarters = data["quarters"]
            start = quarters.index("2014-Q1")
            xs = list(range(len(quarters) - start))
            axis.plot(xs, data["treated"][start:], color=blue, lw=2, label="Hungary")
            axis.plot(
                xs,
                data["synthetic"][start:],
                color=orange,
                lw=2,
                ls="--",
                label="Synthetic control",
            )
            axis.axvline(quarters.index("2017-Q1") - start - 0.5, color=muted, lw=0.8, ls=":")
            axis.axhline(0, color=muted, lw=0.8)
            ticks = [i for i, q in enumerate(quarters[start:]) if q.endswith("Q1")]
            axis.set_xticks(ticks, [quarters[start + i][:4] for i in ticks])
            axis.set_title(title, fontsize=profile.font_points, color=ink)
            style(axis, profile)
        axes[0].set_ylabel("Log points, 2016 = 0", fontsize=profile.font_points, color=ink)
        axes[0].legend(frameon=False, fontsize=profile.font_points - 1, loc="upper left")
        if profile.show_title:
            figure.suptitle(meta_hu.title, fontsize=profile.font_points + 2, color=ink)
        return figure

    export_pair(figures, meta_hu, draw_hungary, height_ratio=0.5)


if __name__ == "__main__":
    main()
