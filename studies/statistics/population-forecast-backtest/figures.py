"""Publication figures for the population forecast backtest, drawn from the analysis output only.

python figures.py --results /path/to/results.json --output /path/to/new-dir
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from importlib import import_module
from pathlib import Path
from typing import Any

from medium_research.visualisation import FigureMetadata, FigureProfile, export_pair

NAMES = {
    "ALB": "Albania", "AUT": "Austria", "BEL": "Belgium", "BGR": "Bulgaria",
    "BIH": "Bosnia and Herz.", "BLR": "Belarus", "CHE": "Switzerland", "CZE": "Czechia",
    "DEU": "Germany", "DNK": "Denmark", "ESP": "Spain", "EST": "Estonia", "FIN": "Finland",
    "FRA": "France", "GBR": "United Kingdom", "GRC": "Greece", "HRV": "Croatia", "HUN": "Hungary",
    "IRL": "Ireland", "ISL": "Iceland", "ITA": "Italy", "LTU": "Lithuania", "LUX": "Luxembourg",
    "LVA": "Latvia", "MDA": "Moldova", "MKD": "North Macedonia", "MLT": "Malta",
    "MNE": "Montenegro", "NLD": "Netherlands", "NOR": "Norway", "POL": "Poland",
    "PRT": "Portugal", "ROU": "Romania", "RUS": "Russia", "SRB": "Serbia", "SVK": "Slovakia",
    "SVN": "Slovenia", "SWE": "Sweden", "UKR": "Ukraine", "XKX": "Kosovo",
}  # fmt: skip
UN = "#257de0"
BROWNIAN = "#f47230"
WALK = "#00b894"
MUTED = "#b5b5b5"
TEXT = "#191919"
SECONDARY = "#666666"
GRID = "#e6e6e6"
UN_SOURCE = "UN World Population Prospects, Revisions 1992 to 2024"
OWN = "Own calculations."


def new_figure(profile: FigureProfile) -> Any:
    """A headless Matplotlib figure."""
    figure_module = import_module("matplotlib.figure")
    return figure_module.Figure(
        figsize=(profile.width_inches, profile.height_inches), dpi=profile.dpi, layout="constrained"
    )


def finish(figure: Any, profile: FigureProfile, title: str) -> Any:
    """Title on the Medium version only."""
    if profile.show_title:
        figure.suptitle(title, color=TEXT, x=0.01, ha="left", fontweight="bold")
    return figure


def chrome(axes: Any, grid_axis: str = "y") -> None:
    """Recessive axes: light grid on one axis, no top or right spine."""
    axes.spines[["top", "right"]].set_visible(False)
    axes.spines[["left", "bottom"]].set_color(SECONDARY)
    axes.tick_params(colors=SECONDARY)
    getattr(axes, f"{grid_axis}axis").grid(True, color=GRID, linewidth=0.8)
    axes.set_axisbelow(True)


def millions(values: Sequence[float]) -> list[float]:
    """Thousands to millions."""
    return [v / 1000 for v in values]


def figure_revisions(results: dict[str, Any], revisions: dict[str, Any], output: Path) -> None:
    """Every UN projection of Portugal since 1992 against what was counted."""
    january = results["portugal"]["eurostat_1_january"]
    title = "Twelve UN projections of Portugal, 1992 to 2024, and the population counted"
    source = f"Sources: {UN_SOURCE}; Eurostat, 1 January population. {OWN}"
    meta = FigureMetadata(
        figure_id="portugal-revisions",
        title=title,
        caption=(
            "Population of Portugal in millions. Black: Eurostat, 1 January 1960 to 2026, with "
            "Statistics Portugal's administrative count from 2022. Blue: the UN medium variant of "
            "each revision, the darkest line is the 2024 Revision. " + source
        ),
        alt_text=(
            "Line chart. The official population zigzags from 8.8 million in 1960 to 11.4 million "
            "in 2026. Twelve blue projections start from it and nearly all slope down, ending "
            "between 6.6 and 8.8 million in 2100."
        ),
        source=source,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        small = profile.font_points - 1
        order = sorted(revisions, key=int)
        for i, revision in enumerate(order):
            path = revisions[revision]
            years = [int(y) for y in path]
            last = revision == "2024"
            axes.plot(
                years,
                millions(list(path.values())),
                color=UN,
                alpha=1.0 if last else 0.28 + 0.04 * i,
                linewidth=2.4 if last else 1.3,
                zorder=3 if last else 2,
            )
        old = [(int(y), v) for y, v in january.items() if int(y) <= 2021]
        new = [(int(y), v) for y, v in january.items() if int(y) >= 2022]
        axes.plot(
            *zip(*[(y, v / 1000) for y, v in old], strict=True), color=TEXT, linewidth=2.2, zorder=4
        )
        axes.plot(
            *zip(*[(y, v / 1000) for y, v in new], strict=True), color=TEXT, linewidth=2.2, zorder=4
        )
        axes.annotate(
            "Counted:\n11.4 million, 2026",
            (2026, new[-1][1] / 1000),
            xytext=(2033, 11.45),
            color=TEXT,
            fontsize=small,
            va="center",
        )
        for revision, offset in (("2024", 0.12), ("2012", 0.14), ("2017", -0.14)):
            end = revisions[revision]["2100"] / 1000
            axes.text(
                2101, end + (offset - 0.12 if revision == "2024" else offset - 0.02),
                f"{revision}: {end:.1f}", color=TEXT, fontsize=small, va="center",
                fontweight="bold" if revision == "2024" else "normal",
            )  # fmt: skip
        axes.set_xlim(1958, 2113)
        axes.set_ylim(6.2, 12)
        axes.set_xticks(range(1960, 2101, 20))
        axes.set_ylabel("Million people", color=SECONDARY)
        chrome(axes)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62)


def figure_horizon(results: dict[str, Any], output: Path) -> None:
    """Error by horizon and coverage of the 80 per cent interval."""
    by_horizon = results["backtest"]["by_horizon"]
    horizons = [int(h) for h in by_horizon]
    title = "Forecast error grows with the horizon, and most intervals are too narrow"
    source = f"Sources: {UN_SOURCE}. {OWN}"
    series = (
        ("brownian", "Brownian motion", BROWNIAN),
        ("no_change", "No change", MUTED),
        ("last_growth", "Last growth rate", WALK),
        ("un", "UN medium variant", UN),
    )
    meta = FigureMetadata(
        figure_id="error-and-coverage",
        title=title,
        caption=(
            "Left: mean absolute error of the population change since the origin, 37 European "
            "countries, eleven UN revisions from 1992 to 2019, targets up to 2020. Right: share of "
            "cases inside the 80 per cent interval, the dashed line is the 80 per cent promised. "
            "UN intervals exist only from the 2012 Revision, so only 5 and 10 years can be "
            "checked. " + source
        ),
        alt_text=(
            "Two line charts by horizon from 5 to 30 years. Errors rise for every method: the UN "
            "has the lowest and Brownian motion the highest. Coverage: Brownian motion falls from "
            "64 to about 31 per cent, the last growth rate stays near 75, the UN sits near 24."
        ),
        source=source,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        left, right = figure.subplots(1, 2)
        for name, label, colour in series:
            errors = [by_horizon[str(h)][name]["mean_absolute"] for h in horizons]
            left.plot(
                horizons, errors, color=colour, linewidth=2, marker="o", markersize=5, label=label
            )
            pairs = [
                (h, 100 * by_horizon[str(h)][name]["coverage80"])
                for h in horizons
                if "coverage80" in by_horizon[str(h)][name]
            ]
            right.plot(
                *zip(*pairs, strict=True), color=colour, linewidth=2, marker="o", markersize=5
            )
        right.axhline(80, color=TEXT, linewidth=1, linestyle=(0, (4, 3)))
        right.text(30.5, 82, "promised", color=TEXT, fontsize=profile.font_points - 1, ha="right")
        left.set_title("Mean absolute error, per cent", loc="left", color=TEXT)
        right.set_title("Inside the 80% interval, per cent", loc="left", color=TEXT)
        left.set_ylim(0, 25)
        right.set_ylim(0, 100)
        for axes in (left, right):
            axes.set_xticks(horizons)
            axes.set_xlabel("Years ahead", color=SECONDARY)
            chrome(axes)
        figure.legend(
            *left.get_legend_handles_labels(), loc="outside lower center", ncols=4, frameon=False
        )
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.56)


def figure_long_run(results: dict[str, Any], output: Path) -> None:
    """The 1938 forecast for 2013 against 2013, sixteen countries."""
    rows = [r for r in results["long_run"]["rows"] if r["origin"] == 1938]
    rows.sort(key=lambda r: r["log_error"])
    title = "A Brownian forecast made in 1938 for 2013, and the population of 2013"
    source = f"Source: Maddison Project Database 2023. {OWN}"
    meta = FigureMetadata(
        figure_id="seventy-five-years",
        title=title,
        caption=(
            "Population in 2013 with 1938 = 100. Orange: 80 per cent interval of a geometric "
            "Brownian motion fitted on annual growth from 1870 to 1938. Black: the population "
            "observed. Germany compares the 1938 territory with today's. " + source
        ),
        alt_text=(
            "Dot and range chart of sixteen countries. Only Norway and Sweden fall inside the "
            "forecast interval. Ireland, France, Switzerland and Spain ended above it, the other "
            "ten countries below it."
        ),
        source=source,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        for i, row in enumerate(rows):
            start = row["start"]
            axes.plot(
                [100 * row["low80"] / start, 100 * row["high80"] / start],
                [i, i],
                color=BROWNIAN,
                linewidth=7,
                solid_capstyle="round",
                label="Forecast from 1938, 80% interval" if i == 0 else None,
            )
            axes.scatter(
                100 * row["actual"] / start, i, color=TEXT, s=42, zorder=3, edgecolor="white",
                linewidth=1, label="Observed in 2013" if i == 0 else None,
            )  # fmt: skip
        axes.axvline(100, color=SECONDARY, linewidth=1)
        axes.set_yticks(range(len(rows)), [NAMES[r["country"]] for r in rows])
        axes.set_xlabel("Population in 2013, 1938 = 100", color=SECONDARY)
        axes.set_xlim(50, 300)
        chrome(axes, "x")
        axes.tick_params(axis="y", colors=TEXT, length=0)
        axes.legend(loc="lower right", frameon=False)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.75)


def figure_fans(results: dict[str, Any], output: Path) -> None:
    """Portugal to 2100 under the two Brownian models."""
    portugal = results["portugal"]
    paths = portugal["paths"]
    five = portugal["added_after_design_five_year"]
    estimate = portugal["un"]["estimate"]
    un_years = [y for y in portugal["un"]["lower_80_pi"] if int(y) >= 2024]
    title = "Portugal to 2100: shocks to the population, or shocks to its growth rate"
    source = f"Source: UN World Population Prospects 2024. {OWN}"
    meta = FigureMetadata(
        figure_id="portugal-2100",
        title=title,
        caption=(
            "Million people, logarithmic scale. Left: geometric Brownian motion on annual growth, "
            "80 per cent band and twelve of 100,000 simulated paths. Right: Brownian motion in the "
            "growth rate, the model whose intervals held in the backtest, five-year steps, 80 per "
            "cent band and twelve simulated paths. Blue lines: the UN's 80 per cent limits. "
            + source
        ),
        alt_text=(
            "Two fan charts. On the left the paths rise together to between 12 and 14 million in "
            "2100. On the right they spread from 2 to 50 million. The UN limits, 6.8 and 11.0 "
            "million, lie below the first fan and well inside the second."
        ),
        source=source,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        panels = figure.subplots(1, 2, sharey=True)
        small = profile.font_points - 1
        bands = paths["brownian"]["bands"]
        left_years = [paths["origin"], *(int(y) for y in bands)]
        start = paths["start_thousand"]
        left = (
            left_years,
            [start, *(b[1] for b in bands.values())],
            [start, *(b[3] for b in bands.values())],
        )
        walk = five["last_growth"]
        begin = five["start_thousand"]
        right = (
            [2020, *(int(y) for y in walk)],
            [begin, *(b[0] for b in walk.values())],
            [begin, *(b[2] for b in walk.values())],
        )
        settings = (
            (panels[0], left, BROWNIAN, "Shocks to the population"),
            (panels[1], right, WALK, "Shocks to the growth rate"),
        )
        for axes, (years, low, high), colour, label in settings:
            axes.fill_between(
                years, millions(low), millions(high), color=colour, alpha=0.22, linewidth=0
            )
            axes.plot(
                [int(y) for y in estimate],
                millions(list(estimate.values())),
                color=TEXT,
                linewidth=2,
            )
            for variant in ("lower_80_pi", "upper_80_pi"):
                axes.plot(
                    [int(y) for y in un_years],
                    millions([portugal["un"][variant][y] for y in un_years]),
                    color=UN,
                    linewidth=1.8,
                )
            axes.set_title(label, loc="left", color=TEXT)
            axes.set_yscale("log")
            axes.set_ylim(1.8, 62)
            axes.set_yticks([2, 5, 10, 20, 50], ["2", "5", "10", "20", "50"])
            axes.minorticks_off()
            axes.set_xlim(1950, 2102)
            axes.set_xticks([1950, 2000, 2050, 2100])
            chrome(axes)
        for path in paths["brownian"]["example_paths"]:
            years = list(range(paths["origin"], paths["origin"] + len(path) + 1))
            panels[0].plot(
                years, millions([start, *path]), color=BROWNIAN, linewidth=0.9, alpha=0.85
            )
        for path in five["growth_walk_example_paths"]:
            panels[1].plot(
                range(2020, 2101, 5), millions(path), color=WALK, linewidth=0.9, alpha=0.85
            )
        panels[0].set_ylabel("Million people, log scale", color=SECONDARY)
        panels[0].text(2101, 5.6, "Blue: UN, 80% limits", color=TEXT, fontsize=small, ha="right")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.58)


def figure_map(results: dict[str, Any], output: Path) -> None:
    """The published map as points with the intervals it leaves out."""
    rows = {
        c: {k: 100 * v / r["start"] for k, v in r.items() if k != "start"}
        for c, r in results["map"]["countries"].items()
    }
    eurostat = {
        c: r["eurostat"] for c, r in results["added_after_design_two_offices"]["rows"].items()
    }
    order = sorted(rows, key=lambda c: rows[c]["medium"])
    title = "The same map with its 80 per cent intervals: change in population, 2025 to 2100"
    source = (
        "Sources: UN World Population Prospects 2024; Eurostat EUROPOP2025 as printed by Euronews. "
        + OWN
    )
    meta = FigureMetadata(
        figure_id="map-with-intervals",
        title=title,
        caption=(
            "Per cent change in population from 2025 to 2100. Blue dot: UN medium variant, the "
            "number on the map. Bar: the UN's 80 per cent interval, grey when it contains both "
            "growth and decline. Orange diamond: Eurostat's April 2026 projection, for the 25 "
            "countries Euronews lists. " + source
        ),
        alt_text=(
            "Forty horizontal intervals. Twenty-four of them cross zero. Eurostat's diamonds lie "
            "to the right of the UN's dots for 23 of 25 countries, with opposite signs for Spain, "
            "France, Ireland, Iceland, Malta and Norway."
        ),
        source=source,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        for i, country in enumerate(order):
            row = rows[country]
            crosses = row["low80"] < 0 < row["high80"]
            axes.plot(
                [row["low80"], row["high80"]], [i, i], linewidth=4.5, solid_capstyle="round",
                color="#d0d0d0" if crosses else "#a9cdf5", zorder=1,
            )  # fmt: skip
            axes.scatter(
                row["medium"], i, color=UN, s=26, zorder=3, edgecolor="white", linewidth=0.8
            )
            if country in eurostat:
                axes.scatter(
                    eurostat[country], i, color=BROWNIAN, marker="D", s=24, zorder=4,
                    edgecolor="white", linewidth=0.8,
                )  # fmt: skip
        lines = import_module("matplotlib.lines").Line2D
        handles = [
            lines([], [], color=UN, marker="o", linestyle="", markersize=6, label="UN 2024"),
            lines(
                [],
                [],
                color=BROWNIAN,
                marker="D",
                linestyle="",
                markersize=5,
                label="Eurostat 2026",
            ),
            lines([], [], color="#d0d0d0", linewidth=4.5, label="80% interval, sign unknown"),
            lines([], [], color="#a9cdf5", linewidth=4.5, label="80% interval, decline only"),
        ]
        axes.axvline(0, color=TEXT, linewidth=1)
        axes.set_yticks(
            range(len(order)), [NAMES[c] for c in order], fontsize=profile.font_points - 1.5
        )
        axes.set_ylim(-0.8, len(order) - 0.2)
        axes.set_xlabel("Change from 2025 to 2100, per cent", color=SECONDARY)
        chrome(axes, "x")
        axes.tick_params(axis="y", colors=TEXT, length=0)
        axes.legend(
            handles=handles, loc="lower right", frameon=True, facecolor="white", edgecolor="none"
        )
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=1.15)


def figure_migration(results: dict[str, Any], output: Path) -> None:
    """Implied net migration and relative income of Portugal, one scale each."""
    portugal = results["portugal"]
    implied = portugal["added_after_design_official"]["implied_net_migration_thousand"]
    income = {
        int(y): 100 * r["relative_income"]
        for y, r in portugal["economy"]["annual"].items()
        if r["relative_income"] is not None and int(y) >= 1960
    }
    title = "Portugal: net migration and income relative to Western Europe"
    source = (
        "Sources: Eurostat, 1 January population; UN World Population Prospects 2024, births and "
        f"deaths; Maddison Project Database 2023. {OWN}"
    )
    meta = FigureMetadata(
        figure_id="portugal-migration-income",
        title=title,
        caption=(
            "Top: net migration implied by the official population, the change over each year "
            "minus births plus deaths, thousand people. From 2021 the count rests on "
            "administrative registers, so the bars in grey mix arrivals with people who were "
            "already there. "
            "Bottom: GDP per head as a percentage of the mean of twelve Western European "
            "countries. " + source
        ),
        alt_text=(
            "Two stacked charts from 1960 to 2025. Migration is strongly negative until 1973, "
            "jumps to plus 344 thousand in 1975, hovers near zero, is negative from 2011 to 2016 "
            "and rises after 2017. Relative income climbs from 38 to 56 per cent by 1973 and has "
            "stayed between 51 and 65 since."
        ),
        source=source,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        top, bottom = figure.subplots(2, 1, sharex=True, height_ratios=[1.5, 1])
        small = profile.font_points - 1
        years = [int(y) for y in implied]
        top.bar(
            years, list(implied.values()), width=0.75,
            color=[MUTED if y >= 2021 else UN for y in years],
        )  # fmt: skip
        top.axhline(0, color=TEXT, linewidth=1)
        top.text(
            1977,
            300,
            "1974 and 1975: revolution,\nreturn from the former colonies",
            color=TEXT,
            fontsize=small,
            va="center",
        )
        top.text(
            1981,
            -165,
            "1960s: emigration to\nFrance and Germany",
            color=TEXT,
            fontsize=small,
            va="center",
        )
        top.text(2020, 330, "new count", color=SECONDARY, fontsize=small, ha="right", va="center")
        top.set_ylabel("Thousand people a year", color=SECONDARY)
        bottom.plot(list(income), list(income.values()), color=BROWNIAN, linewidth=2.2)
        bottom.set_ylim(30, 72)
        bottom.set_ylabel("Income, West = 100", color=SECONDARY)
        for axes in (top, bottom):
            chrome(axes)
        bottom.set_xlim(1959, 2026.5)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.75)


def main() -> None:
    """Draw every figure."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    results = json.loads(arguments.results.read_text(encoding="utf-8"))
    arguments.output.mkdir(parents=True, exist_ok=False)
    figure_revisions(results, results["portugal"]["medium_by_revision"], arguments.output)
    figure_horizon(results, arguments.output)
    figure_long_run(results, arguments.output)
    figure_fans(results, arguments.output)
    figure_map(results, arguments.output)
    figure_migration(results, arguments.output)


if __name__ == "__main__":
    main()
