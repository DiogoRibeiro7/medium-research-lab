"""Comparative performance in the EU, US and China, from nine pinned offline tables.

All monetary comparisons use the specified source and price basis. This is
descriptive accounting, not causal inference. No provider or registry is queried.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from statistics import median
from typing import cast

from medium_research.visualisation import (
    ExportableFigure,
    FigureMetadata,
    FigureProfile,
    export_pair,
)

Row = Mapping[str, object]
Tables = Mapping[str, Sequence[Row]]
Key = tuple[str, int]
EU = (
    "AUT", "BEL", "BGR", "HRV", "CYP", "CZE", "DNK", "EST", "FIN",
    "FRA", "DEU", "GRC", "HUN", "IRL", "ITA", "LVA", "LTU", "LUX",
    "MLT", "NLD", "POL", "PRT", "ROU", "SVK", "SVN", "ESP", "SWE",
)
EU_SENSITIVITY = tuple(c for c in EU if c not in {"IRL", "LUX"})
PRIMARY = ("EU27", "USA", "CHN", "PRT")
COMPARATORS = (*PRIMARY, "GBR", "JPN", "EU27-ex-ie-lu")
COUNTRIES = tuple(sorted(set(EU) | {"USA", "CHN", "GBR", "JPN"}))
EUROPE = (*EU, "EU27", "ISL", "NOR", "CHE")
GEOGRAPHIES = tuple(sorted(set(COUNTRIES) | set(EUROPE) | {"EU27-ex-ie-lu", "EUU"}))
EUROSTAT_CODES = dict(
    zip(
        (
            "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "EL",
            "HU", "IE", "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK",
            "SI", "ES", "SE", "IS", "NO", "CH", "EU27_2020",
        ),
        (*EU, "ISL", "NOR", "CHE", "EU27"),
        strict=True,
    )
)

# These indicators have fixed meanings in the reviewed WDI release.
WDI = {
    "NY.GDP.MKTP.PP.KD": "real_gdp_ppp",
    "NE.CON.PRVT.PP.KD": "real_consumption_ppp",
    "SL.EMP.TOTL.SP.ZS": "employment_15plus_pct",
    "SP.POP.0014.TO.ZS": "under15_pct",
    "SI.POV.GINI": "survey_gini",
    "SP.DYN.LE00.IN": "wdi_life_expectancy",
}
PRODUCTIVITY = "SL.GDP.PCAP.EM.KD"
UNITS = {
    "population": "persons",
    "real_gdp_ppp": "constant 2021 international dollars",
    "real_consumption_ppp": "constant 2021 international dollars",
    "real_gdp_pc": "constant 2021 international dollars/person",
    "consumption_pc": "constant 2021 international dollars/person",
    "consumption_output_volume_ratio_pct": "PPP consumption/output volume ratio, times 100",
    "real_gdp_2015_usd_pc": "constant 2015 US dollars/person; within-country growth",
    "current_ppp_pc": "current international dollars/person; same-year levels only",
    "maddison_gdp_pc": "Maddison 2023 real GDP/person (source units)",
    "maddison_population": "Maddison 2023 population (source units)",
    "employment_15plus_pct": "percent of population aged 15+",
    "under15_pct": "percent of total population",
    "employment_share": "fraction of all residents; approximate",
    "employment_proxy": "persons; approximate",
    "reported_productivity": "constant 2021 international dollars/employed person",
    "implied_productivity": "constant 2021 international dollars/estimated employed person",
    "identity_residual": "log points: GDP/person minus reported productivity and utilisation",
    "survey_gini": "Gini index (0-100); survey welfare concepts can differ",
    "wdi_life_expectancy": "years",
    "eurostat_gdp_volume": "volume per person, EU27=100",
    "eurostat_aic_volume": "volume per person, EU27=100",
    "eurostat_housing_pli": "price level, EU27=100",
    "median_income": "current purchasing power standards; same-year comparison",
    "life_expectancy": "years",
    "healthy_life_years": "years at birth",
    "life_satisfaction": "mean rating, 0-10",
}
EUROSTAT_METRICS = (
    "eurostat_gdp_volume", "eurostat_aic_volume", "eurostat_housing_pli",
    "median_income", "life_expectancy", "healthy_life_years", "life_satisfaction",
)
ALIASES = {
    "maddison", "national_accounts", "productivity", "comparative_wdi", "ppp",
    "median_income", "life_expectancy", "healthy_life_years", "life_satisfaction",
}
FIGURES = ("real-output", "relative-output", "historical-output", "growth-accounting",
           "household-consumption", "european-welfare")


@dataclass(frozen=True, slots=True)
class Cell:
    """A stored or derived observation; null is never interpreted as zero."""

    value: float | None
    status: str = ""


Series = dict[Key, Cell]
Panel = dict[str, Series]


def number(value: object, *, lower: float = 0.0, upper: float | None = None) -> float | None:
    """Validate a finite numeric value without coercing strings or booleans."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"Expected a numeric observation, got {type(value).__name__}")
    result = float(value)
    if not math.isfinite(result) or result < lower or (upper is not None and result > upper):
        raise ValueError(f"Out-of-range observation: {result}")
    return result


def code(value: object) -> str:
    """Require a categorical code rather than silently stringify nulls."""
    if not isinstance(value, str) or not value:
        raise ValueError("Missing or invalid categorical code")
    return value


def year(value: object) -> int:
    """Curated table year columns must have their declared integer type."""
    if type(value) is not int:
        raise ValueError("Year must be an integer")
    return value


def status(value: object) -> str:
    """Retain the provider flag; empty or observed is not a warning."""
    if value is None or value in ("", "observed"):
        return ""
    return code(value)


def put(series: Series, key: Key, cell: Cell) -> None:
    """Reject duplicate analytical keys, even when their values agree."""
    if key in series:
        raise ValueError(f"Duplicate observation: {key}")
    series[key] = cell


def value(panel: Panel, metric: str, geo: str, period: int) -> float | None:
    cell = panel[metric].get((geo, period))
    return None if cell is None else cell.value


def combine_flags(*cells: Cell) -> str:
    return "|".join(sorted({flag for cell in cells for flag in cell.status.split("|") if flag}))


def ratio(numerator: Cell, denominator: Cell, *, scale: float = 1.0) -> Cell:
    """Compute a ratio only with a positive denominator and available numerator."""
    if numerator.value is None or denominator.value is None or denominator.value <= 0:
        return Cell(None, "missing_or_invalid_denominator")
    return Cell(scale * numerator.value / denominator.value, combine_flags(numerator, denominator))


def sum_complete(series: Series, members: Sequence[str], period: int) -> Cell:
    """Fixed membership: never calculate a partial EU sum."""
    cells = [series.get((member, period), Cell(None)) for member in members]
    if any(cell.value is None for cell in cells):
        return Cell(None, "incomplete_membership")
    return Cell(math.fsum(cast(float, cell.value) for cell in cells), combine_flags(*cells))


def weighted_mean(
    series: Series, weights: Series, members: Sequence[str], period: int
) -> Cell:
    """Use complete member values and strictly positive weights."""
    pairs = [
        (series.get((member, period), Cell(None)), weights.get((member, period), Cell(None)))
        for member in members
    ]
    total = sum_complete(weights, members, period)
    if total.value is None or total.value <= 0:
        return Cell(None, "incomplete_weights")
    if any(v.value is None or w.value is None or w.value <= 0 for v, w in pairs):
        return Cell(None, "incomplete_membership")
    numerator = math.fsum(cast(float, v.value) * cast(float, w.value) for v, w in pairs)
    return Cell(numerator / total.value, combine_flags(*(c for pair in pairs for c in pair)))


def load_panel(tables: Tables, first: int, last: int) -> Panel:
    """Select exact indicator/dimension definitions and preserve observed nulls."""
    if set(tables) != ALIASES:
        raise ValueError("The nine expected contract aliases are required")
    panel: Panel = {metric: {} for metric in UNITS}
    for row in tables["national_accounts"]:
        geo, period = code(row["country_iso3"]), year(row["year"])
        if geo not in COUNTRIES or not first <= period <= last:
            continue
        key = (geo, period)
        population = Cell(number(row["population"]), status(row["population_presence"]))
        real = Cell(number(row["real_gdp_2015_usd"]), status(row["real_gdp_presence"]))
        current = Cell(number(row["gdp_ppp_intl_dollars"]))
        put(panel["population"], key, population)
        put(panel["real_gdp_2015_usd_pc"], key, ratio(real, population))
        put(panel["current_ppp_pc"], key, ratio(current, population))

    for row in tables["maddison"]:
        geo, period = code(row["countrycode"]), year(row["year"])
        if geo in COUNTRIES and first <= period <= last:
            put(panel["maddison_gdp_pc"], (geo, period), Cell(number(row["gdppc"])))
            put(panel["maddison_population"], (geo, period), Cell(number(row["pop"])))

    for alias in ("comparative_wdi", "productivity"):
        for row in tables[alias]:
            indicator = code(row["indicator_id"])
            metric = WDI.get(indicator) if alias == "comparative_wdi" else (
                "reported_productivity" if indicator == PRODUCTIVITY else None
            )
            if metric is None:
                continue
            geo, period = row["countryiso3code"], year(row["date"])
            if geo not in (*COUNTRIES, "EUU") or not first <= period <= last:
                continue
            # The pinned WDI responses encode unit as blank. The indicator metadata
            # defines units; a new explicit unit needs review, not implicit conversion.
            if row["unit"] not in (None, ""):
                raise ValueError(f"Unexpected WDI unit: {indicator}/{row['unit']}")
            limit = 100.0 if metric in {
                "employment_15plus_pct", "under15_pct", "survey_gini"
            } else None
            put(panel[metric], (code(geo), period),
                Cell(number(row["value"], upper=limit), status(row["obs_status"])))

    selections = (
        ("ppp", "eurostat_gdp_volume",
         {"freq": "A", "na_item": "VI_PPS_EU27_2020_HAB", "ppp_cat": "GDP"}),
        ("ppp", "eurostat_aic_volume",
         {"freq": "A", "na_item": "VI_PPS_EU27_2020_HAB", "ppp_cat": "A01"}),
        ("ppp", "eurostat_housing_pli",
         {"freq": "A", "na_item": "PLI_EU27_2020", "ppp_cat": "A0104"}),
        ("median_income", "median_income",
         {"freq": "A", "age": "TOTAL", "sex": "T", "statinfo": "MED_EI", "unit": "PPS"}),
        ("life_expectancy", "life_expectancy",
         {"freq": "A", "unit": "YR", "sex": "T", "age": "Y_LT1"}),
        ("healthy_life_years", "healthy_life_years",
         {"freq": "A", "unit": "YR", "sex": "T", "hlth_hle": "HLY_Y0"}),
        ("life_satisfaction", "life_satisfaction",
         {"freq": "A", "statinfo": "AVG", "unit": "RTG", "isced11": "TOTAL",
          "life_sat": "LIFE", "sex": "T", "age": "Y_GE16"}),
    )
    for alias, metric, filters in selections:
        for row in tables[alias]:
            if any(row.get(k) != v for k, v in filters.items()):
                continue
            geo, period = EUROSTAT_CODES.get(code(row["geo"])), year(row["time"])
            if geo is not None and first <= period <= last:
                upper = 10.0 if metric == "life_satisfaction" else None
                put(panel[metric], (geo, period),
                    Cell(number(row["value"], upper=upper), status(row["status"])))
    return panel


def derive(panel: Panel, years: Sequence[int]) -> None:
    """Derive country ratios and fixed-membership EU aggregates without imputation."""
    for period in years:
        for geo in COUNTRIES:
            key = (geo, period)
            pop = panel["population"].get(key, Cell(None))
            employment = panel["employment_15plus_pct"].get(key, Cell(None))
            young = panel["under15_pct"].get(key, Cell(None))
            if employment.value is not None and young.value is not None:
                share = employment.value / 100.0 * (1.0 - young.value / 100.0)
                flags = combine_flags(employment, young)
                panel["employment_share"][key] = Cell(share, flags)
                if pop.value is not None and pop.value > 0:
                    panel["employment_proxy"][key] = Cell(
                        share * pop.value, combine_flags(pop, Cell(share, flags))
                    )
        for geo, members in (("EU27", EU), ("EU27-ex-ie-lu", EU_SENSITIVITY)):
            key = (geo, period)
            for metric in (
                "population", "real_gdp_ppp", "real_consumption_ppp",
                "employment_proxy", "maddison_population",
            ):
                panel[metric][key] = sum_complete(panel[metric], members, period)
            panel["maddison_gdp_pc"][key] = weighted_mean(
                panel["maddison_gdp_pc"], panel["maddison_population"], members, period
            )
            panel["reported_productivity"][key] = weighted_mean(
                panel["reported_productivity"], panel["employment_proxy"], members, period
            )
            panel["employment_share"][key] = ratio(
                panel["employment_proxy"][key], panel["population"][key]
            )
        for geo in (*COUNTRIES, "EU27", "EU27-ex-ie-lu"):
            key = (geo, period)
            pop = panel["population"].get(key, Cell(None))
            gdp = panel["real_gdp_ppp"].get(key, Cell(None))
            consumption = panel["real_consumption_ppp"].get(key, Cell(None))
            panel["real_gdp_pc"][key] = ratio(gdp, pop)
            panel["consumption_pc"][key] = ratio(consumption, pop)
            panel["consumption_output_volume_ratio_pct"][key] = ratio(consumption, gdp, scale=100.0)
            panel["implied_productivity"][key] = ratio(
                gdp, panel["employment_proxy"].get(key, Cell(None))
            )
            reported = panel["reported_productivity"].get(key, Cell(None))
            implied = panel["implied_productivity"][key]
            if (
                implied.value is not None and implied.value > 0
                and reported.value is not None and reported.value > 0
            ):
                panel["identity_residual"][key] = Cell(
                    math.log(implied.value / reported.value), combine_flags(implied, reported)
                )


def common_year(
    panel: Panel, metrics: Sequence[str], geos: Sequence[str], years: Sequence[int]
) -> int | None:
    """Latest complete common year, without using a different endpoint per country."""
    return next(
        (period for period in sorted(years, reverse=True)
         if all(value(panel, metric, geo, period) is not None
                for metric in metrics for geo in geos)),
        None,
    )


def log_change(start: float | None, end: float | None) -> float | None:
    if start is None or end is None or start <= 0 or end <= 0:
        return None
    return math.log(end / start)


def growth_record(
    panel: Panel, metric: str, geo: str, start: int, end: int
) -> dict[str, object]:
    first, last = value(panel, metric, geo, start), value(panel, metric, geo, end)
    change = log_change(first, last)
    us_start, us_end = value(panel, metric, "USA", start), value(panel, metric, "USA", end)
    us_change = log_change(us_start, us_end)
    return {
        "metric": metric, "geo": geo, "start": start, "end": end,
        "start_value": first, "end_value": last,
        "change_pct": None if change is None else 100.0 * math.expm1(change),
        "cagr_pct": None if change is None else 100.0 * math.expm1(change / (end - start)),
        "relative_to_us_start": None if first is None or not us_start else first / us_start,
        "relative_to_us_end": None if last is None or not us_end else last / us_end,
        "relative_change_log_points": (
            None if change is None or us_change is None else change - us_change
        ),
    }


def accounting(
    panel: Panel, geo: str, start: int, end: int
) -> dict[str, object]:
    """Reconcile the independent productivity series against the employment proxy."""
    def delta(metric: str) -> float | None:
        return log_change(value(panel, metric, geo, start), value(panel, metric, geo, end))

    output, productivity, utilisation = (
        delta("real_gdp_pc"), delta("reported_productivity"), delta("employment_share")
    )
    residual = (
        None if output is None or productivity is None or utilisation is None
        else output - productivity - utilisation
    )
    return {
        "geo": geo, "start": start, "end": end,
        "output_log_change": output, "reported_productivity_log_change": productivity,
        "employment_share_log_change": utilisation, "residual_log_change": residual,
        "level_residual_start": value(panel, "identity_residual", geo, start),
        "level_residual_end": value(panel, "identity_residual", geo, end),
        "implied_productivity_log_change": delta("implied_productivity"),
    }


def latest_values(
    panel: Panel, metric: str, geos: Sequence[str], years: Sequence[int]
) -> list[dict[str, object]]:
    """Retain each actual survey/observation date; no last-value carry-forward."""
    result: list[dict[str, object]] = []
    for geo in geos:
        period = common_year(panel, (metric,), (geo,), years)
        result.append({
            "geo": geo, "year": period,
            "value": None if period is None else value(panel, metric, geo, period),
        })
    return result


def summary(
    panel: Panel, years: Sequence[int], anchors: Sequence[int]
) -> dict[str, object]:
    """Report separate vintages, common endpoints, sensitivity and coverage limits."""
    growth: list[dict[str, object]] = []
    endpoints: dict[str, int | None] = {}
    for metric in ("real_gdp_pc", "maddison_gdp_pc", "consumption_pc", "reported_productivity"):
        end = common_year(panel, (metric,), PRIMARY, years)
        endpoints[metric] = end
        if end is not None:
            growth.extend(growth_record(panel, metric, geo, start, end)
                          for start in anchors if start < end for geo in COMPARATORS)
    metrics = ("real_gdp_pc", "reported_productivity", "employment_share")
    end = common_year(panel, metrics, PRIMARY, years)
    accounts = [] if end is None else [
        accounting(panel, geo, start, end)
        for start in anchors if start < end for geo in COMPARATORS
    ]
    # Compare total GDP with the independent published EU aggregate, not a second EU member.
    reconciliation = []
    for period in years:
        calculated = value(panel, "real_gdp_ppp", "EU27", period)
        published = value(panel, "real_gdp_ppp", "EUU", period)
        reconciliation.append({
            "year": period, "member_sum": calculated, "published_eu": published,
            "difference_pct": (
                None if calculated is None or not published
                else 100.0 * (calculated / published - 1.0)
            ),
        })
    welfare: dict[str, object] = {}
    for metric in ("consumption_pc", "consumption_output_volume_ratio_pct", "survey_gini",
                   "wdi_life_expectancy", *EUROSTAT_METRICS):
        geos = EUROPE if metric in EUROSTAT_METRICS else COUNTRIES
        comparison = ("EU27", "PRT") if metric in EUROSTAT_METRICS else (
            ("USA", "CHN", "PRT") if metric == "survey_gini" else PRIMARY
        )
        period = common_year(panel, (metric,), comparison, years)
        welfare[metric] = {
            "common_year": period,
            "common_year_values": (
                {} if period is None else {g: value(panel, metric, g, period) for g in comparison}
            ),
            "latest_by_geography": latest_values(
                panel, metric, tuple(dict.fromkeys((*comparison, *geos))), years
            ),
        }
    distribution: dict[str, object] = {}
    for metric in ("real_gdp_pc", "maddison_gdp_pc", "consumption_pc"):
        period = common_year(panel, (metric,), EU, years)
        if period is None:
            distribution[metric] = {"year": None, "values": [], "median": None}
            continue
        values = [cast(float, value(panel, metric, geo, period)) for geo in EU]
        distribution[metric] = {
            "year": period, "values": dict(zip(EU, values, strict=True)),
            "minimum": min(values), "maximum": max(values), "median": median(values),
        }
    return {
        "design": "descriptive; no identified causal effect",
        "units": UNITS, "fixed_eu_members": list(EU),
        "sensitivity_excludes": ["IRL", "LUX"],
        "growth_endpoints": endpoints, "growth": growth,
        "accounting_end": end, "accounting": accounts,
        "eu_total_reconciliation": reconciliation, "member_distributions": distribution,
        "welfare": welfare,
        "limitations": [
            "Maddison and WDI price bases are not spliced.",
            "Employment ages 15+ times adult population share is a proxy.",
            "The productivity residual is not a causal contribution.",
            "Gini income and consumption concepts can differ; no constructed EU Gini.",
            "Eurostat AIC, PPS median income and health comparisons are Europe-only.",
            "Current PPP and PPS levels are not real growth measures.",
            "The PPP consumption/output volume ratio is not a nominal expenditure share.",
            "No internationally harmonised hours or median disposable income panel.",
        ],
    }


def read_inputs(path: Path) -> tuple[dict[str, list[Row]], dict[str, object]]:
    """Read only runner-resolved Parquet paths; retain public identifiers, not local paths."""
    report = cast(dict[str, object], json.loads(path.read_text(encoding="utf-8")))
    datasets = cast(dict[str, dict[str, object]], report["datasets"])
    if set(datasets) != ALIASES:
        raise ValueError("Unexpected runner input aliases")
    parquet = import_module("pyarrow.parquet")
    tables: dict[str, list[Row]] = {}
    provenance: dict[str, object] = {"contract_sha256": report["contract_sha256"]}
    for alias in sorted(datasets):
        entry = datasets[alias]
        columns = cast(list[str], entry["selected_columns"])
        tables[alias] = cast(list[Row], parquet.read_table(
            code(entry["path"]), columns=columns
        ).to_pylist())
        provenance[alias] = {
            key: entry[key] for key in ("dataset_id", "catalog_sha256", "parquet_sha256")
        }
    return tables, provenance


def write_tables(panel: Panel, years: Sequence[int], output: Path) -> None:
    """Write deterministic long-form cells and a metric/geography coverage audit."""
    with (
        (output / "panel.csv").open("w", encoding="utf-8", newline="") as panel_handle,
        (output / "coverage.csv").open("w", encoding="utf-8", newline="") as coverage_handle,
    ):
        writer = csv.writer(panel_handle, lineterminator="\n")
        coverage = csv.writer(coverage_handle, lineterminator="\n")
        writer.writerow(["metric", "unit", "geo", "year", "value", "state", "status"])
        coverage.writerow(["metric", "geo", "requested", "observed", "null", "absent",
                           "flagged_observed", "first_observed", "last_observed"])
        for metric, series in sorted(panel.items()):
            for geo in GEOGRAPHIES:
                observed: list[int] = []
                nulls = absent = flagged = 0
                for period in years:
                    cell = series.get((geo, period))
                    if cell is None:
                        absent += 1
                        writer.writerow([metric, UNITS[metric], geo, period, "", "absent", ""])
                    elif cell.value is None:
                        nulls += 1
                        writer.writerow([metric, UNITS[metric], geo, period, "", "null",
                                         cell.status])
                    else:
                        observed.append(period)
                        flagged += bool(cell.status)
                        writer.writerow([metric, UNITS[metric], geo, period, cell.value,
                                         "observed", cell.status])
                coverage.writerow([
                    metric, geo, len(years), len(observed), nulls, absent, flagged,
                    observed[0] if observed else "", observed[-1] if observed else "",
                ])


def render(panel: Panel, years: Sequence[int], anchors: Sequence[int], output: Path) -> None:
    """Render fixed-scale paired figures; missing cells break lines rather than interpolate."""
    source = "Pinned Maddison, World Bank WDI and Eurostat snapshots; author calculations."
    figure_class = import_module("matplotlib.figure").Figure
    specs = (
        ("real-output", "Real GDP per resident", "real_gdp_pc", False),
        ("relative-output", "Real GDP per resident relative to the US", "real_gdp_pc", True),
        ("historical-output", "Historical real GDP per resident relative to the US",
         "maddison_gdp_pc", True),
        ("household-consumption", "Real household consumption per resident",
         "consumption_pc", False),
    )
    for figure_id, title, metric, relative in specs:
        def draw(
            profile: FigureProfile, *, metric: str = metric, relative: bool = relative,
            title: str = title,
        ) -> ExportableFigure:
            figure = figure_class(layout="constrained")
            ax = figure.subplots()
            for geo in PRIMARY:
                points = []
                for period in years:
                    current = value(panel, metric, geo, period)
                    if relative:
                        reference = value(panel, metric, "USA", period)
                        current = (
                            None if current is None or not reference else 100 * current / reference
                        )
                    points.append(math.nan if current is None else current)
                ax.plot(years, points, label=geo)
            ax.set_xlabel("Year")
            ax.set_ylabel("US = 100" if relative else UNITS[metric])
            if relative:
                ax.axhline(100, linewidth=0.7, color="grey")
            ax.grid(axis="y", alpha=0.25)
            ax.legend(loc="best")
            if profile.show_title:
                ax.set_title(title)
            return cast(ExportableFigure, figure)

        export_pair(output, FigureMetadata(
            figure_id, title,
            "Fixed EU-27 membership; common-source annual observations, gaps left unfilled.",
            "Line chart comparing the EU-27, US, China and Portugal over available years.",
            source, "empirical",
        ), draw, height_ratio=0.72)

    def draw_accounting(profile: FigureProfile) -> ExportableFigure:
        figure = figure_class(layout="constrained")
        ax = figure.subplots()
        end = common_year(panel, ("real_gdp_pc", "reported_productivity", "employment_share"),
                          PRIMARY, years)
        start = next((y for y in anchors if y == 2000), anchors[0])
        if end is not None and start < end:
            rows = [accounting(panel, geo, start, end) for geo in PRIMARY]
            labels = ("Reported productivity", "Employment share", "Residual")
            keys = ("reported_productivity_log_change", "employment_share_log_change",
                    "residual_log_change")
            for i, (label, key) in enumerate(zip(labels, keys, strict=True)):
                vals = [math.nan if row[key] is None else 100 * cast(float, row[key])
                        for row in rows]
                ax.bar([j + (i - 1) * 0.24 for j in range(len(rows))], vals,
                       width=0.23, label=label)
            ax.set_xticks(range(len(rows)), PRIMARY)
            ax.set_xlabel(f"{start}-{end}")
            ax.legend(loc="best")
        else:
            ax.text(0.5, 0.5, "No common observations", transform=ax.transAxes, ha="center")
        ax.axhline(0, linewidth=0.7, color="grey")
        ax.set_ylabel("Log change x 100")
        if profile.show_title:
            ax.set_title("Accounting for growth, with a reconciliation residual")
        return cast(ExportableFigure, figure)

    export_pair(output, FigureMetadata(
        "growth-accounting", "Growth accounting with a reconciliation residual",
        "Changes in independent reported productivity and approximate employment share; "
        "the residual reconciles them to observed real GDP per person. Not causal effects.",
        "Grouped bars show changes in productivity, employment utilisation and the residual.",
        source, "empirical",
    ), draw_accounting, height_ratio=0.8)

    def draw_welfare(profile: FigureProfile) -> ExportableFigure:
        figure = figure_class(layout="constrained")
        axes = figure.subplots(2, 2)
        measures = (
            ("eurostat_aic_volume", "Actual consumption (EU=100)"),
            ("median_income", "Median income (PPS)"),
            ("healthy_life_years", "Healthy life years"),
            ("life_satisfaction", "Life satisfaction (0-10)"),
        )
        for ax, (metric, label) in zip(axes.flat, measures, strict=True):
            period = common_year(panel, (metric,), ("EU27", "PRT"), years)
            if period is not None:
                vals = [value(panel, metric, geo, period) for geo in ("EU27", "PRT")]
                ax.bar(("EU27", "PRT"), vals)
                ax.set_title(f"{label}, {period}", fontsize=profile.font_points - 1)
            else:
                ax.set_title(label, fontsize=profile.font_points - 1)
                ax.text(0.5, 0.5, "No common year", transform=ax.transAxes, ha="center")
        if profile.show_title:
            figure.suptitle("European household resources and well-being")
        return cast(ExportableFigure, figure)

    export_pair(output, FigureMetadata(
        "european-welfare", "European household resources and well-being",
        "Eurostat published EU aggregate and Portugal, latest common year per measure. "
        "Different panels use different units and may use different years.",
        "Four paired bar charts compare published European and Portuguese welfare measures.",
        source, "empirical",
    ), draw_welfare, height_ratio=1.0)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    first, last = year(config["first_year"]), year(config["last_year"])
    anchors = tuple(year(y) for y in config["reference_years"])
    if not first < last or not anchors or tuple(sorted(set(anchors))) != anchors:
        raise ValueError("Invalid study years or reference years")
    if any(not first <= y < last for y in anchors):
        raise ValueError("Reference year outside the study window")
    years = tuple(range(first, last + 1))
    tables, provenance = read_inputs(args.inputs)
    panel = load_panel(tables, first, last)
    derive(panel, years)
    result = summary(panel, years, anchors)
    result["inputs"] = provenance
    results, figures = args.output_dir / "results", args.output_dir / "figures"
    results.mkdir(parents=True, exist_ok=False)
    figures.mkdir(parents=True, exist_ok=False)
    write_tables(panel, years, results)
    (results / "summary.json").write_text(
        json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )
    render(panel, years, anchors, figures)


if __name__ == "__main__":
    main()
