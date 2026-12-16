"""Backtest time series models against old UN projections of European population; no downloads.

Reads five registry files pinned in inputs.json, checks every digest first, and writes
results.json and two case tables.

    python analysis.py --registry /path/to/data-checkout --output /path/to/new-dir
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import math
import random
import sys
import zipfile
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Any
from xml.etree.ElementTree import iterparse

STUDY = Path(__file__).resolve().parent
sys.path.insert(0, str(STUDY))

import models  # noqa: E402

BORDERS_CHANGED = {"SRB", "MNE", "XKX"}
REVISIONS = (1992, 1994, 1996, 1998, 2000, 2002, 2010, 2012, 2015, 2017, 2019)
LAST_TARGET = 2020
TRUTH_REVISION = 2024
FIRST_YEAR = 1950
STEP = 5
MODELS = ("no_change", "brownian", "last_growth", "damped_growth")
SEED = 20261216
BOOTSTRAP = 2000
PATHS = 100_000
BLOCK = 5
WESTERN_12 = (
    "AUT", "BEL", "CHE", "DEU", "DNK", "FIN", "FRA", "GBR", "ITA", "NLD", "NOR", "SWE",
)  # fmt: skip
LONG_RUN = (
    "AUT", "BEL", "CHE", "DEU", "DNK", "ESP", "FIN", "FRA", "GBR", "GRC", "IRL", "ITA", "NLD",
    "NOR", "PRT", "SWE",
)  # fmt: skip
EU_WITHOUT_CYPRUS = (
    "AUT", "BEL", "BGR", "CZE", "DEU", "DNK", "ESP", "EST", "FIN", "FRA", "GRC", "HRV", "HUN",
    "IRL", "ITA", "LTU", "LUX", "LVA", "MLT", "NLD", "POL", "PRT", "ROU", "SVK", "SVN", "SWE",
)  # fmt: skip
# Growth years in which the Maddison series itself moves to another territory.
BORDER_YEARS = {"AUT": {1919}, "DEU": {1919}, "GBR": {1921}, "IRL": {1921}}

Series = dict[int, float]
Panel = dict[str, Series]


def sha256(path: Path) -> str:
    """Hex digest of a file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verified(root: Path, entry: Mapping[str, str]) -> Path:
    """Path of a pinned registry file, refused if its bytes differ from the pin."""
    path = root / entry["path"]
    if not path.is_file():
        raise FileNotFoundError(f"Missing pinned input: {entry['path']}")
    if sha256(path) != entry["sha256"]:
        raise ValueError(f"Digest mismatch: {entry['path']}")
    return path


# ------------------------------------------------------------------ inputs


def load_revisions(path: Path) -> dict[int, dict[str, Panel]]:
    """revision -> variant -> country -> year -> thousand."""
    table: dict[int, dict[str, Panel]] = defaultdict(lambda: defaultdict(lambda: defaultdict(dict)))
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            series = table[int(row["revision"])][row["variant"]][row["iso3"]]
            series[int(row["year"])] = float(row["population_thousand"])
    return {r: {v: dict(p) for v, p in variants.items()} for r, variants in table.items()}


def load_annual(path: Path) -> dict[str, Panel]:
    """variant -> country -> year -> thousand, WPP 2024."""
    table: dict[str, Panel] = defaultdict(lambda: defaultdict(dict))
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            table[row["variant"]][row["iso3"]][int(row["year"])] = float(row["population_thousand"])
    return {v: dict(p) for v, p in table.items()}


def load_components(path: Path) -> dict[str, dict[int, dict[str, float]]]:
    """country -> year -> component."""
    table: dict[str, dict[int, dict[str, float]]] = defaultdict(dict)
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            table[row["iso3"]][int(row["year"])] = {
                k: float(v) for k, v in row.items() if k not in ("iso3", "year") and v
            }
    return dict(table)


def load_maddison(path: Path, sheet: str = "Full data") -> tuple[Panel, Panel]:
    """Population and GDP per head by country and year, from the workbook's XML."""
    space = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    link = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    with zipfile.ZipFile(path) as book:
        with book.open("xl/sharedStrings.xml") as handle:
            strings = [
                "".join(t.text or "" for t in item.iter(f"{space}t"))
                for _, item in iterparse(handle)
                if item.tag == f"{space}si"
            ]
        with book.open("xl/workbook.xml") as handle:
            ids = {
                item.get("name"): item.get(link)
                for _, item in iterparse(handle)
                if item.tag == f"{space}sheet"
            }
        with book.open("xl/_rels/workbook.xml.rels") as handle:
            targets = {item.get("Id"): item.get("Target") for _, item in iterparse(handle)}
        target = str(targets[ids[sheet]]).lstrip("/")
        name = target if target.startswith("xl/") else f"xl/{target}"
        population: Panel = defaultdict(dict)
        income: Panel = defaultdict(dict)
        header: dict[str, str] = {}
        with book.open(name) as handle:
            for _, row in iterparse(handle):
                if row.tag != f"{space}row":
                    continue
                cells: dict[str, str] = {}
                for cell in row:
                    value = cell.find(f"{space}v")
                    if value is None or value.text is None:
                        continue
                    text = strings[int(value.text)] if cell.get("t") == "s" else value.text
                    cells["".join(x for x in str(cell.get("r")) if x.isalpha())] = text
                if not header:
                    header = {text: column for column, text in cells.items()}
                else:
                    country, year = cells[header["countrycode"]], int(cells[header["year"]])
                    if header["pop"] in cells:
                        population[country][year] = float(cells[header["pop"]])
                    if header["gdppc"] in cells:
                        income[country][year] = float(cells[header["gdppc"]])
                row.clear()
    return dict(population), dict(income)


def load_eurostat_january(path: Path) -> Series:
    """Population of Portugal on 1 January, persons."""
    cube = json.loads(path.read_text(encoding="utf-8"))
    years = cube["dimension"]["time"]["category"]["index"]
    offset = cube["dimension"]["indic_de"]["category"]["index"]["JAN"] * len(years)
    values = cube["value"]
    return {
        int(y): float(values[str(offset + i)])
        for y, i in years.items()
        if values.get(str(offset + i)) is not None
    }


# ---------------------------------------------------------------- backtest


@dataclass(frozen=True, slots=True)
class Case:
    """One country, one revision, one target year. Changes are logs since the origin."""

    revision: int
    origin: int
    country: str
    target: int
    actual: float
    base_gap: float
    forecast: dict[str, float]
    inside80: dict[str, bool]

    @property
    def horizon(self) -> int:
        return self.target - self.origin

    def error(self, model: str) -> float:
        """Forecast minus observed log change since the origin."""
        return self.forecast[model] - self.actual

    def level_error(self, model: str) -> float:
        """Forecast minus observed log level: adds the later revision of the start."""
        return self.error(model) + self.base_gap


def origin_of(revision: int) -> int:
    """The largest multiple of five not later than the revision year."""
    return revision - revision % STEP


def history(variants: Mapping[str, Panel], country: str, origin: int) -> list[float] | None:
    """Populations every five years from 1950 to the origin, as printed in the revision."""
    series = variants["estimate"].get(country, {})
    years = range(FIRST_YEAR, origin + 1, STEP)
    return [series[y] for y in years] if all(y in series for y in years) else None


def projected(variants: Mapping[str, Panel], country: str, year: int) -> float | None:
    """The medium variant (the 2019 Revision prints 2020 with its estimates)."""
    for variant in ("medium", "estimate"):
        value = variants.get(variant, {}).get(country, {}).get(year)
        if value is not None:
            return value
    return None


def build_cases(table: Mapping[int, Mapping[str, Panel]]) -> tuple[list[Case], dict[str, float]]:
    """Every scored case, and the damping factor estimated at each revision."""
    truth = table[TRUTH_REVISION]["estimate"]
    cases: list[Case] = []
    phis: dict[str, float] = {}
    for revision in REVISIONS:
        variants, origin = table[revision], origin_of(revision)
        past: dict[str, list[float]] = {}
        for country in sorted(variants["estimate"]):
            levels = history(variants, country, origin)
            if country not in BORDERS_CHANGED and levels:
                past[country] = levels
        growth = {c: models.log_growth(levels) for c, levels in past.items()}
        phi = models.pooled_phi(growth)
        phis[str(revision)] = phi
        for country, levels in past.items():
            start = truth[country][origin]
            for target in range(origin + STEP, LAST_TARGET + 1, STEP):
                un = projected(variants, country, target)
                if un is None:
                    raise ValueError(f"{revision} {country} {target}: no UN projection")
                steps = (target - origin) // STEP
                g = growth[country]
                made = {
                    "no_change": models.no_change(g, steps),
                    "brownian": models.brownian(g, steps),
                    "last_growth": models.last_growth(g, steps),
                    "damped_growth": models.damped_growth(g, steps, phi),
                }
                actual = math.log(truth[country][target] / start)
                inside = {}
                for name, forecast in made.items():
                    low, high = forecast.interval(0.80)
                    inside[name] = low <= actual <= high
                low80 = variants.get("lower80", {}).get(country, {}).get(target)
                high80 = variants.get("upper80", {}).get(country, {}).get(target)
                if low80 is not None and high80 is not None:
                    inside["un"] = (
                        math.log(low80 / levels[-1]) <= actual <= math.log(high80 / levels[-1])
                    )
                cases.append(
                    Case(
                        revision,
                        origin,
                        country,
                        target,
                        actual,
                        math.log(levels[-1] / start),
                        {n: f.centre for n, f in made.items()} | {"un": math.log(un / levels[-1])},
                        inside,
                    )
                )
    return cases, phis


ALL = ("un", *MODELS)


def bootstrap_ratio(
    cases: Sequence[Case], top: str, bottom: str, rng: random.Random
) -> tuple[float, float]:
    """95 per cent interval of a ratio of mean absolute errors, resampling countries."""
    sums: dict[str, tuple[float, float]] = {}
    for case in cases:
        a, b = sums.get(case.country, (0.0, 0.0))
        sums[case.country] = (a + abs(case.error(top)), b + abs(case.error(bottom)))
    values = list(sums.values())
    draws = []
    for _ in range(BOOTSTRAP):
        sample = rng.choices(values, k=len(values))
        draws.append(math.fsum(a for a, _ in sample) / math.fsum(b for _, b in sample))
    draws.sort()
    return draws[int(0.025 * BOOTSTRAP)], draws[int(0.975 * BOOTSTRAP) - 1]


def score(cases: Sequence[Case], rng: random.Random | None = None) -> dict[str, Any]:
    """Errors in per cent (100 times log points) and the comparisons with the UN."""
    result: dict[str, Any] = {"cases": len(cases), "countries": len({c.country for c in cases})}
    un = models.mean([abs(c.error("un")) for c in cases])
    for name in ALL:
        errors = [c.error(name) for c in cases]
        row: dict[str, Any] = {
            "mean_absolute": 100 * models.mean([abs(e) for e in errors]),
            "median_absolute": 100 * median(abs(e) for e in errors),
            "mean_signed": 100 * models.mean(errors),
            "mean_absolute_level": 100 * models.mean([abs(c.level_error(name)) for c in cases]),
            "ratio_to_un": models.mean([abs(e) for e in errors]) / un,
        }
        if name != "no_change":
            row["direction_right"] = models.mean(
                [float((c.forecast[name] > 0) == (c.actual > 0)) for c in cases]
            )
        if name != "un":
            row["beats_un"] = models.mean(
                [float(abs(c.error(name)) < abs(c.error("un"))) for c in cases]
            )
            if rng:
                row["ratio_to_un_95"] = bootstrap_ratio(cases, name, "un", rng)
        covered = [c.inside80[name] for c in cases if name in c.inside80]
        if covered:
            row["coverage80"] = models.mean([float(x) for x in covered])
            row["coverage80_cases"] = len(covered)
        result[name] = row
    return result


def grouped(
    cases: Iterable[Case], key: Callable[[Case], int], rng: random.Random | None = None
) -> dict[str, Any]:
    """Scores for every value of a key."""
    groups: dict[int, list[Case]] = defaultdict(list)
    for case in cases:
        groups[key(case)].append(case)
    return {str(k): score(groups[k], rng) for k in sorted(groups)}


def backtest(cases: Sequence[Case], rng: random.Random) -> dict[str, Any]:
    """The main scores and the sensitivity checks recorded in the design."""
    first_countries = {c.country for c in cases if c.revision == min(REVISIONS)}
    earliest = {min(r for r in REVISIONS if origin_of(r) == origin_of(q)) for q in REVISIONS}
    latest = {max(r for r in REVISIONS if origin_of(r) == origin_of(q)) for q in REVISIONS}
    interval_cases = [c for c in cases if "un" in c.inside80]
    return {
        "all": score(cases, rng),
        "by_horizon": grouped(cases, lambda c: c.horizon, rng),
        "by_revision": grouped(cases, lambda c: c.revision),
        "by_origin": grouped(cases, lambda c: c.origin),
        "balanced_panel_by_horizon": grouped(
            [c for c in cases if c.country in first_countries], lambda c: c.horizon
        ),
        "earliest_revision_per_origin": score([c for c in cases if c.revision in earliest]),
        "latest_revision_per_origin": score([c for c in cases if c.revision in latest]),
        "added_after_design_without_moldova_bosnia": score(
            [c for c in cases if c.country not in {"MDA", "BIH"}]
        ),
        "un_interval_cases": {
            "all": score(interval_cases),
            "by_horizon": grouped(interval_cases, lambda c: c.horizon),
        },
    }


def un_interval_checks(table: Mapping[int, Mapping[str, Panel]]) -> dict[str, Any]:
    """Added after the first run: UN coverage on levels, at 95 per cent, and interval widths."""
    truth = table[TRUTH_REVISION]["estimate"]
    result: dict[str, Any] = {}
    for revision in (2012, 2015, 2017):
        variants, origin = table[revision], origin_of(revision)
        for year in range(origin + STEP, LAST_TARGET + 1, STEP):
            rows = []
            for country in variants["lower80"]:
                if country in BORDERS_CHANGED:
                    continue
                base, actual = variants["estimate"][country][origin], truth[country][year]
                change = actual / truth[country][origin]
                low, high = variants["lower80"][country][year], variants["upper80"][country][year]
                wide = variants["lower95"][country][year], variants["upper95"][country][year]
                rows.append(
                    (
                        low / base <= change <= high / base,
                        low <= actual <= high,
                        wide[0] / base <= change <= wide[1] / base,
                        100 * math.log(high / low),
                    )
                )
            result[f"{revision}-{year}"] = {
                "countries": len(rows),
                "change80": sum(r[0] for r in rows),
                "level80": sum(r[1] for r in rows),
                "change95": sum(r[2] for r in rows),
                "median_width80_percent": median(r[3] for r in rows),
            }
    return result


# ------------------------------------------------------------ 75-year test


def long_growth(
    series: Series, country: str, first: int, origin: int, drop_border_years: bool
) -> list[float]:
    """Annual log growth up to the origin."""
    dropped = BORDER_YEARS.get(country, set()) if drop_border_years else set()
    return [
        math.log(series[y] / series[y - 1])
        for y in range(first + 1, origin + 1)
        if y not in dropped
    ]


def long_run(
    population: Panel, first: int, origins: Iterable[int], years: int = 75, border: bool = True
) -> list[dict[str, Any]]:
    """GBM from each origin, scored against the population a number of years later."""
    rows = []
    for origin in origins:
        for country in LONG_RUN:
            series = population[country]
            growth = long_growth(series, country, first, origin, border)
            forecast = models.brownian(growth, years)
            actual = math.log(series[origin + years] / series[origin])
            row: dict[str, Any] = {
                "origin": origin,
                "country": country,
                "start": series[origin],
                "forecast": series[origin] * math.exp(forecast.centre),
                "actual": series[origin + years],
                "error": 100 * (math.exp(forecast.centre - actual) - 1),
                "log_error": forecast.centre - actual,
                "no_change_log_error": -actual,
                "drift": 100 * models.mean(growth),
            }
            for level in (0.80, 0.95):
                low, high = forecast.interval(level)
                label = str(round(100 * level))
                row[f"inside{label}"] = low <= actual <= high
                row[f"low{label}"] = series[origin] * math.exp(low)
                row[f"high{label}"] = series[origin] * math.exp(high)
            rows.append(row)
    return rows


def long_run_variants(population: Panel, origin: int, years: int = 75) -> dict[str, Any]:
    """Added after the first run: five-year steps and a random walk in growth."""
    result: dict[str, Any] = {}
    for label in ("brownian_annual", "walk_annual", "brownian_five_year", "walk_five_year"):
        rows = []
        for country in LONG_RUN:
            series = population[country]
            if label.endswith("annual"):
                growth = long_growth(series, country, 1870, origin, True)
                steps = years
            else:
                first = origin - STEP * ((origin - 1870) // STEP)
                growth = models.log_growth([series[y] for y in range(first, origin + 1, STEP)])
                steps = years // STEP
            model = models.last_growth if label.startswith("walk") else models.brownian
            low, high = model(growth, steps).interval(0.80)
            actual = math.log(series[origin + years] / series[origin])
            rows.append((low <= actual <= high, math.exp(min(high - low, 50)), country))
        result[label] = {
            "covered": sum(inside for inside, _, _ in rows),
            "countries": len(rows),
            "median_high_over_low": median(width for _, width, _ in rows),
            "portugal_high_over_low": next(w for _, w, c in rows if c == "PRT"),
            "missed": [c for inside, _, c in rows if not inside],
        }
    return result


def long_summary(rows: Sequence[Mapping[str, Any]]) -> dict[str, float]:
    """Coverage and size of the errors over the countries."""
    return {
        "countries": len(rows),
        "coverage80": models.mean([float(r["inside80"]) for r in rows]),
        "coverage95": models.mean([float(r["inside95"]) for r in rows]),
        "mean_absolute": 100 * models.mean([abs(r["log_error"]) for r in rows]),
        "median_absolute": 100 * median(abs(r["log_error"]) for r in rows),
        "no_change_mean_absolute": 100 * models.mean([abs(r["no_change_log_error"]) for r in rows]),
        "forecast_too_low": models.mean([float(r["log_error"] < 0) for r in rows]),
    }


# --------------------------------------------------------------- Portugal


def quantile(ordered: Sequence[float], probability: float) -> float:
    """Linear interpolation between order statistics."""
    position = probability * (len(ordered) - 1)
    low = math.floor(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (position - low) * (ordered[high] - ordered[low])


def simulate(
    growth: Sequence[float], years: int, kind: str, rng: random.Random, paths: int, middle: int
) -> tuple[list[list[float]], list[list[float]]]:
    """Log change at every tenth year for each path, and twelve full paths for the figure."""
    n = len(growth)
    drift = models.mean(growth)
    sigma = math.sqrt(math.fsum((g - drift) ** 2 for g in growth) / (n - 1))
    changes = [b - a for a, b in itertools.pairwise(growth)]
    wobble = math.sqrt(models.mean([c * c for c in changes]))
    marks = sorted({*range(1, years + 1, 1)} & ({middle, years} | set(range(2, years + 1, 5))))
    kept: list[list[float]] = []
    shown: list[list[float]] = []
    gauss = rng.gauss
    for p in range(paths):
        total, values, full = 0.0, [], []
        if kind == "brownian":
            own = gauss(drift, sigma / math.sqrt(n))
            steps = [gauss(own, sigma) for _ in range(years)]
        elif kind == "blocks":
            steps = []
            while len(steps) < years:
                start = rng.randrange(n - BLOCK + 1)
                steps.extend(growth[start : start + BLOCK])
        elif kind == "growth_walk":
            rate, steps = growth[-1], []
            for _ in range(years):
                rate += gauss(0.0, wobble)
                steps.append(rate)
        else:
            raise ValueError(f"Unknown simulation: {kind}")
        wanted = iter(marks)
        mark = next(wanted)
        for i in range(years):
            total += steps[i]
            if p < 12:
                full.append(total)
            if i + 1 == mark:
                values.append(total)
                mark = next(wanted, 0)
        kept.append(values)
        if p < 12:
            shown.append(full)
    return [[float(m) for m in marks], *kept], shown


def portugal_paths(annual: Mapping[str, Panel], rng: random.Random) -> dict[str, Any]:
    """Three ways of simulating Portugal from 2023 to 2100, and the UN's limits."""
    series = annual["estimate"]["PRT"]
    origin, end, middle = max(series), 2100, 2050
    growth = [math.log(series[y] / series[y - 1]) for y in range(1951, origin + 1)]
    start = series[origin]
    result: dict[str, Any] = {
        "origin": origin,
        "start_thousand": start,
        "annual_drift_percent": 100 * models.mean(growth),
        "annual_sd_percent": 100
        * math.sqrt(math.fsum((g - models.mean(growth)) ** 2 for g in growth) / (len(growth) - 1)),
        "lag1_autocorrelation": autocorrelation(growth),
        "paths": PATHS,
    }
    for kind in ("brownian", "blocks", "growth_walk"):
        table, shown = simulate(growth, end - origin, kind, rng, PATHS, middle - origin)
        marks, rows = [int(m) for m in table[0]], table[1:]
        bands = {}
        for i, mark in enumerate(marks):
            ordered = sorted(r[i] for r in rows)
            bands[str(origin + mark)] = [
                start * math.exp(min(quantile(ordered, p), 50))
                for p in (0.025, 0.10, 0.50, 0.90, 0.975)
            ]
        at_middle, at_end = marks.index(middle - origin), marks.index(end - origin)
        result[kind] = {
            "bands": bands,
            "share_below_start_2100": models.mean([float(r[at_end] < 0) for r in rows]),
            "share_crossing_start_between_2050_and_2100": models.mean(
                [float((r[at_middle] < 0) != (r[at_end] < 0)) for r in rows]
            ),
            "example_paths": [[round(start * math.exp(min(v, 50)), 1) for v in p] for p in shown],
        }
    return result


def portugal_five_year(table: Mapping[int, Mapping[str, Panel]]) -> dict[str, Any]:
    """Added after the first run: the two backtested models on Portugal, 2020 to 2100."""
    series = table[TRUTH_REVISION]["estimate"]["PRT"]
    growth = models.log_growth([series[y] for y in range(FIRST_YEAR, LAST_TARGET + 1, STEP)])
    start = series[LAST_TARGET]
    result: dict[str, Any] = {"start_thousand": start, "growth_percent": [100 * g for g in growth]}
    for name, model in (("brownian", models.brownian), ("last_growth", models.last_growth)):
        rows = {}
        for year in range(LAST_TARGET + STEP, 2101, STEP):
            forecast = model(growth, (year - LAST_TARGET) // STEP)
            low, high = forecast.interval(0.80)
            rows[str(year)] = [start * math.exp(v) for v in (low, forecast.centre, high)]
        result[name] = rows
    changes = [b - a for a, b in itertools.pairwise(growth)]
    wobble = math.sqrt(models.mean([c * c for c in changes]))
    rng = random.Random(SEED + 1)
    paths = []
    for _ in range(12):
        rate, total, path = growth[-1], 0.0, [start]
        for _ in range((2100 - LAST_TARGET) // STEP):
            rate += rng.gauss(0.0, wobble)
            total += rate
            path.append(round(start * math.exp(total), 1))
        paths.append(path)
    result["growth_walk_example_paths"] = paths
    return result


def portugal_official(
    january: Series, components: Mapping[str, Mapping[int, Mapping[str, float]]], income: Panel
) -> dict[str, Any]:
    """Added after the first run: the national series, its turns and the migration it implies."""
    years = sorted(january)
    rises = {y: january[y] > january[y - 1] for y in years[1:]}
    turns = [y for y in years[2:] if rises[y] != rises[y - 1]]
    implied: Series = {}
    for year in years[:-1]:
        row = components["PRT"][year]
        natural = row["births_thousand"] - row["deaths_thousand"]
        implied[year] = (january[year + 1] - january[year]) / 1000 - natural
    before_break = [math.log(january[y] / january[y - 1]) for y in range(1961, 2022)]
    matched = [
        (1e6 * implied[y] / january[y], ratio)
        for y in range(1960, 2021)
        if (ratio := relative_income(income, "PRT", y)) is not None
    ]
    return {
        "turns": turns,
        "implied_net_migration_thousand": {str(y): v for y, v in implied.items()},
        "implied_net_migration_sums": {
            f"{a}-{b}": math.fsum(implied[y] for y in range(a, b + 1))
            for a, b in ((1960, 1973), (1974, 1976), (2011, 2016), (2017, 2020))
        },
        "annual_growth_1961_2021_mean_percent": 100 * models.mean(before_break),
        "annual_growth_1961_2021_lag1": autocorrelation(before_break),
        "correlation_implied_migration_relative_income": pearson(
            [a for a, _ in matched], [b for _, b in matched]
        ),
    }


def two_offices(annual: Mapping[str, Panel], eurostat: Mapping[str, float]) -> dict[str, Any]:
    """Added after the first run: change from 2025 to 2100, UN 2024 against Eurostat 2026."""
    medium = annual["medium"]
    un = {c: 100 * (medium[c][2100] / medium[c][2025] - 1) for c in eurostat}
    gaps = {c: eurostat[c] - un[c] for c in eurostat}
    return {
        "rows": {c: {"un": un[c], "eurostat": eurostat[c]} for c in sorted(eurostat)},
        "countries": len(gaps),
        "opposite_signs": sorted(c for c in eurostat if eurostat[c] * un[c] < 0),
        "median_absolute_gap_points": median(abs(g) for g in gaps.values()),
        "eurostat_higher": sum(g > 0 for g in gaps.values()),
    }


def eu_migration(
    components: Mapping[str, Mapping[int, Mapping[str, float]]],
) -> dict[str, float]:
    """Added after the first run: net migration to the EU in the UN medium variant, 2025 to 2099."""
    years = range(2025, 2100)
    return {
        "countries": len(EU_WITHOUT_CYPRUS),
        "net_migration_million": math.fsum(
            components[c][y]["net_migration_thousand"] for c in EU_WITHOUT_CYPRUS for y in years
        )
        / 1000,
        "natural_change_million": math.fsum(
            components[c][y]["births_thousand"] - components[c][y]["deaths_thousand"]
            for c in EU_WITHOUT_CYPRUS
            for y in years
        )
        / 1000,
        "population_2100_million": math.fsum(
            components[c][2100]["population_1jan_thousand"] for c in EU_WITHOUT_CYPRUS
        )
        / 1000,
    }


def autocorrelation(values: Sequence[float]) -> float:
    """Lag-one autocorrelation."""
    centre = models.mean(values)
    top = math.fsum((a - centre) * (b - centre) for a, b in itertools.pairwise(values))
    return top / math.fsum((v - centre) ** 2 for v in values)


# ------------------------------------------------------- revisions of 2100


def moving_target(table: Mapping[int, Mapping[str, Panel]], year: int) -> dict[str, Any]:
    """How the projection for one distant year moved from the 2010 to the 2024 Revision."""
    revisions = (2010, 2012, 2015, 2017, 2019, 2024)
    countries = sorted(c for c in table[2010]["medium"] if c not in BORDERS_CHANGED)
    paths = {c: [table[r]["medium"][c][year] for r in revisions] for c in countries}
    left = [
        c
        for c in countries
        if not table[2012]["lower80"][c][year] <= paths[c][-1] <= table[2012]["upper80"][c][year]
    ]
    steps = {c: [abs(math.log(b / a)) for a, b in itertools.pairwise(p)] for c, p in paths.items()}
    turns = {
        c: sum((p[i] - p[i - 1]) * (p[i + 1] - p[i]) < 0 for i in range(1, len(p) - 1))
        for c, p in paths.items()
    }
    return {
        "revisions": list(revisions),
        "portugal": paths["PRT"],
        "spain": paths["ESP"],
        "germany": paths["DEU"],
        "countries": len(countries),
        "mean_absolute_step": 100 * models.mean([models.mean(s) for s in steps.values()]),
        "portugal_mean_step": 100 * models.mean(steps["PRT"]),
        "median_range": 100 * median(math.log(max(p) / min(p)) for p in paths.values()),
        "mean_turns_of_four": models.mean([float(t) for t in turns.values()]),
        "portugal_turns": turns["PRT"],
        "outside_2012_interval80": left,
    }


def map_signs(annual: Mapping[str, Panel]) -> dict[str, Any]:
    """Change from 2025 to 2100 in WPP 2024 and the sign of its interval limits."""
    rows = {}
    for country in sorted(annual["medium"]):
        start = annual["medium"][country][2025]
        rows[country] = {"start": start} | {
            label: annual[variant][country][2100] - start
            for label, variant in (
                ("medium", "medium"),
                ("low80", "lower_80_pi"),
                ("high80", "upper_80_pi"),
                ("low95", "lower_95_pi"),
                ("high95", "upper_95_pi"),
                ("zero_migration", "zero_migration"),
            )
        }
    return {
        "countries": rows,
        "both_signs_80": sorted(c for c, r in rows.items() if r["low80"] < 0 < r["high80"]),
        "both_signs_95": sorted(c for c, r in rows.items() if r["low95"] < 0 < r["high95"]),
    }


# ------------------------------------------------- migration and the economy


def relative_income(income: Panel, country: str, year: int) -> float | None:
    """GDP per head over the mean of twelve Western European countries."""
    if year not in income.get(country, {}):
        return None
    others = [income[c][year] for c in WESTERN_12 if c != country]
    return income[country][year] / models.mean(others)


def demean_two_ways(
    values: Sequence[float], rows: Sequence[int], columns: Sequence[int], rounds: int = 500
) -> list[float]:
    """Remove row and column means from an unbalanced panel by alternating projections."""
    current = list(values)
    for _ in range(rounds):
        largest = 0.0
        for labels in (rows, columns):
            total: dict[int, float] = defaultdict(float)
            count: dict[int, int] = defaultdict(int)
            for value, label in zip(current, labels, strict=True):
                total[label] += value
                count[label] += 1
            means = {k: total[k] / count[k] for k in total}
            largest = max(largest, *(abs(m) for m in means.values()))
            current = [v - means[k] for v, k in zip(current, labels, strict=True)]
        if largest < 1e-12:
            break
    return current


def two_regressors(
    y: Sequence[float], x1: Sequence[float], x2: Sequence[float], cluster: Sequence[int]
) -> dict[str, float]:
    """Least squares on two demeaned regressors with standard errors clustered by country."""

    def dot(a: Sequence[float], b: Sequence[float]) -> float:
        return math.fsum(p * q for p, q in zip(a, b, strict=True))

    s11, s12, s22 = dot(x1, x1), dot(x1, x2), dot(x2, x2)
    determinant = s11 * s22 - s12 * s12
    inverse = ((s22 / determinant, -s12 / determinant), (-s12 / determinant, s11 / determinant))
    t1, t2 = dot(x1, y), dot(x2, y)
    b1 = inverse[0][0] * t1 + inverse[0][1] * t2
    b2 = inverse[1][0] * t1 + inverse[1][1] * t2
    residual = [v - b1 * p - b2 * q for v, p, q in zip(y, x1, x2, strict=True)]
    scores: dict[int, list[float]] = defaultdict(lambda: [0.0, 0.0])
    for e, p, q, k in zip(residual, x1, x2, cluster, strict=True):
        scores[k][0] += e * p
        scores[k][1] += e * q
    groups = len(scores)
    meat = [[math.fsum(s[i] * s[j] for s in scores.values()) for j in (0, 1)] for i in (0, 1)]
    scale = groups / (groups - 1)

    def variance(i: int) -> float:
        row = inverse[i]
        return scale * math.fsum(row[a] * meat[a][b] * row[b] for a in (0, 1) for b in (0, 1))

    return {
        "relative_income": b1,
        "relative_income_se": math.sqrt(variance(0)),
        "relative_growth": b2,
        "relative_growth_se": math.sqrt(variance(1)),
        "within_r2": 1 - dot(residual, residual) / dot(y, y),
        "observations": len(y),
        "countries": groups,
    }


def migration_panel(
    components: Mapping[str, Mapping[int, Mapping[str, float]]],
    income: Panel,
    countries: Iterable[str],
    first: int,
    last: int,
) -> dict[str, float]:
    """Net migration per thousand on log relative income and its growth, five-year periods."""
    y, x1, x2, rows, columns = [], [], [], [], []
    for k, country in enumerate(sorted(countries)):
        for start in range(first, last + 1, STEP):
            years = range(start, start + STEP)
            begin, end = (
                income.get(country, {}).get(start - 1),
                income.get(country, {}).get(start + 4),
            )
            if begin is None or end is None or any(t not in components[country] for t in years):
                continue
            y.append(
                models.mean(
                    [
                        1000
                        * components[country][t]["net_migration_thousand"]
                        / components[country][t]["population_1jul_thousand"]
                        for t in years
                    ]
                )
            )
            x1.append(math.log(begin))
            x2.append(100 * math.log(end / begin) / STEP)
            rows.append(k)
            columns.append(start)
    demeaned = [demean_two_ways(v, rows, columns) for v in (y, x1, x2)]
    return two_regressors(demeaned[0], demeaned[1], demeaned[2], rows)


def pearson(a: Sequence[float], b: Sequence[float]) -> float:
    """Correlation."""
    ma, mb = models.mean(a), models.mean(b)
    top = math.fsum((x - ma) * (y - mb) for x, y in zip(a, b, strict=True))
    return top / math.sqrt(
        math.fsum((x - ma) ** 2 for x in a) * math.fsum((y - mb) ** 2 for y in b)
    )


def portugal_economy(
    components: Mapping[str, Mapping[int, Mapping[str, float]]], income: Panel
) -> dict[str, Any]:
    """Net migration and relative income of Portugal, annual and by five-year period."""
    annual = {
        str(y): {
            "net_migration_per_thousand": 1000
            * row["net_migration_thousand"]
            / row["population_1jul_thousand"],
            "net_migration_thousand": row["net_migration_thousand"],
            "natural_change_thousand": row["births_thousand"] - row["deaths_thousand"],
            "relative_income": relative_income(income, "PRT", y),
        }
        for y, row in sorted(components["PRT"].items())
        if y <= 2023
    }
    both = [
        (float(r["net_migration_per_thousand"] or 0), float(r["relative_income"]))
        for r in annual.values()
        if r["relative_income"] is not None
    ]
    return {
        "annual": annual,
        "correlation_levels": pearson([a for a, _ in both], [b for _, b in both]),
        "cumulative_net_migration": {
            f"{a}-{b}": math.fsum(
                components["PRT"][y]["net_migration_thousand"] for y in range(a, b + 1)
            )
            for a, b in (
                (1960, 1973),
                (1974, 1976),
                (1977, 1991),
                (1992, 2010),
                (2011, 2016),
                (2017, 2023),
            )
        },
    }


# --------------------------------------------------------------------- run


def write_csv(path: Path, header: Sequence[str], rows: Iterable[Sequence[object]]) -> None:
    """Rows with LF line endings."""
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def rounded(value: Any) -> Any:
    """Six significant digits everywhere, so the output is stable across platforms."""
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, float):
        return float(f"{value:.6g}")
    if isinstance(value, Mapping):
        return {str(k): rounded(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [rounded(v) for v in value]
    return value


def run(registry: Path, output: Path) -> None:
    """The whole study."""
    pins = json.loads((STUDY / "inputs.json").read_text(encoding="utf-8"))["files"]
    paths = {name: verified(registry, entry) for name, entry in pins.items()}
    output.mkdir(parents=True, exist_ok=False)
    rng = random.Random(SEED)
    table = load_revisions(paths["revisions"])
    annual = load_annual(paths["annual"])
    components = load_components(paths["components"])
    population, income = load_maddison(paths["maddison"])
    january = load_eurostat_january(paths["eurostat_portugal"])

    eurostat = json.loads((STUDY / "eurostat-2026-projections.json").read_text(encoding="utf-8"))[
        "percent_change_2025_2100"
    ]

    cases, phis = build_cases(table)
    long_rows = long_run(population, 1870, (1938, 1947))
    rolling = long_run(population, 1820, range(1870, 1948))
    countries = [c for c in components if c not in BORDERS_CHANGED and c in income]
    un_january = {
        str(y): components["PRT"][y]["population_1jan_thousand"] for y in (2024, 2025, 2026)
    }
    results = {
        "backtest": backtest(cases, rng),
        "added_after_design_un_intervals": un_interval_checks(table),
        "damping_factor": phis,
        "long_run": {
            "rows": long_rows,
            "summary": {
                str(o): long_summary([r for r in long_rows if r["origin"] == o])
                for o in (1938, 1947)
            },
            "with_border_years": {
                str(o): long_summary(long_run(population, 1870, (o,), border=False))
                for o in (1938, 1947)
            },
            "added_after_design_variants": {
                str(o): long_run_variants(population, o) for o in (1938, 1947)
            },
            "added_after_design_rolling_from_1820": {
                str(o): long_summary([r for r in rolling if r["origin"] == o])
                for o in range(1870, 1948)
            },
        },
        "portugal": {
            "paths": portugal_paths(annual, rng),
            "un": {
                variant: {str(y): v for y, v in annual[variant]["PRT"].items()}
                for variant in (
                    "estimate",
                    "medium",
                    "lower_80_pi",
                    "upper_80_pi",
                    "lower_95_pi",
                    "upper_95_pi",
                    "zero_migration",
                )
            },
            "eurostat_1_january": {str(y): v / 1000 for y, v in january.items()},
            "un_1_january": un_january,
            "economy": portugal_economy(components, income),
            "medium_by_revision": {
                str(r): {
                    str(y): value
                    for y in range(origin_of(r), 2101, STEP)
                    if (value := projected(table[r], "PRT", y)) is not None
                }
                for r in (*REVISIONS, TRUTH_REVISION)
            },
            "added_after_design_five_year": portugal_five_year(table),
            "added_after_design_official": portugal_official(january, components, income),
        },
        "moving_target_2050": moving_target(table, 2050),
        "moving_target_2100": moving_target(table, 2100),
        "map": map_signs(annual),
        "added_after_design_two_offices": two_offices(annual, eurostat),
        "added_after_design_eu_migration": eu_migration(components),
        "migration_panel": {
            "western_1955_2019": migration_panel(components, income, LONG_RUN, 1955, 2015),
            "all_1990_2019": migration_panel(components, income, countries, 1990, 2015),
        },
    }
    text = json.dumps(rounded(results), indent=1, ensure_ascii=False)
    (output / "results.json").write_text(text + "\n", encoding="utf-8")
    write_csv(
        output / "backtest-cases.csv",
        ["revision", "origin", "country", "target", "actual_log_change", *ALL, "base_gap"],
        (
            [c.revision, c.origin, c.country, c.target, f"{c.actual:.6f}"]
            + [f"{c.forecast[m]:.6f}" for m in ALL]
            + [f"{c.base_gap:.6f}"]
            for c in cases
        ),
    )
    header = list(long_rows[0])
    write_csv(
        output / "seventy-five-years.csv",
        header,
        ([f"{r[h]:.6g}" if isinstance(r[h], float) else r[h] for h in header] for r in long_rows),
    )


def main() -> None:
    """Command line."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    run(arguments.registry, arguments.output)


if __name__ == "__main__":
    main()
