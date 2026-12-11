"""Publication figures for the wealth ranking study, drawn from results.json only.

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
    "AUT": "Austria",
    "BEL": "Belgium",
    "CHE": "Switzerland",
    "DEU": "Germany",
    "DNK": "Denmark",
    "ESP": "Spain",
    "FIN": "Finland",
    "FRA": "France",
    "GBR": "United Kingdom",
    "GRC": "Greece",
    "IRL": "Ireland",
    "ITA": "Italy",
    "LUX": "Luxembourg",
    "MLT": "Malta",
    "NLD": "Netherlands",
    "NOR": "Norway",
    "PRT": "Portugal",
    "SWE": "Sweden",
    "USA": "United States",
}
UBS_COLOUR = "#257de0"
OECD_COLOUR = "#f47230"
HIGHLIGHT = {"USA": "#257de0", "PRT": "#f47230"}
MUTED = "#c8c8c8"
TEXT = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e6e6e6"
SOURCE = (
    "Sources: UBS Global Wealth Report 2026 (pp. 14, 18); OECD Wealth Distribution Database; "
    "World Bank WDI; ECB. Own calculations."
)
STAT = {"mean": "Mean", "median": "Median"}
UNIT = {"adult": "per adult", "person": "per person", "household": "per household"}
BASIS = {"market": "market rates", "ppp_gdp": "PPP (GDP)", "ppp_consumption": "PPP (consumption)"}
CHOICE = {
    "statistic": "Mean or median",
    "source": "UBS model or OECD surveys",
    "currency": "Market rate or PPP",
    "unit": "Adult, person or household",
    "wealth": "Net or gross wealth",
}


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


def chrome(axes: Any, grid_axis: str = "x") -> None:
    """Recessive axes: light grid on one axis, no top or right spine."""
    axes.spines[["top", "right"]].set_visible(False)
    axes.spines[["left", "bottom"]].set_color(TEXT_SECONDARY)
    axes.tick_params(colors=TEXT_SECONDARY)
    getattr(axes, f"{grid_axis}axis").grid(True, color=GRID, linewidth=0.8)
    axes.set_axisbelow(True)


def spec_label(spec: dict[str, Any]) -> str:
    """Readable name of one specification."""
    measure = f"{STAT[spec['statistic']].lower()} {UNIT[spec['unit']]}"
    label = f"{spec['source']}: {measure}, {BASIS[spec['currency']]}"
    return label + (", gross" if spec["wealth"] == "gross" else "")


def figure_slope(results: dict[str, Any], output: Path) -> None:
    """Rank by mean and by median wealth per adult inside Europe and the US."""
    block = results["comparison_set_s"]
    mean_rank, median_rank = block["mean_rank_in_s"], block["median_rank_in_s"]
    n = len(mean_rank)
    title = "The same nineteen countries, ranked by mean and by median wealth per adult"
    meta = FigureMetadata(
        figure_id="mean-median-slope",
        title=title,
        caption=(
            "European markets and the United States that appear in both UBS 2026 top-30 tables, "
            "ranked within this set by average (left) and median (right) wealth per adult, US "
            "dollars at end-2025 exchange rates. " + SOURCE
        ),
        alt_text=(
            "Slope chart of nineteen countries. The United States falls from 2nd by mean to "
            f"{median_rank['USA']}th by median. Portugal moves from {mean_rank['PRT']}th to "
            f"{median_rank['PRT']}th."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        for c in sorted(mean_rank, key=lambda k: k in HIGHLIGHT):
            colour = HIGHLIGHT.get(c, MUTED)
            width = 2.4 if c in HIGHLIGHT else 1.2
            axes.plot(
                [0, 1],
                [mean_rank[c], median_rank[c]],
                color=colour,
                linewidth=width,
                marker="o",
                markersize=5 if c in HIGHLIGHT else 3.5,
                zorder=3 if c in HIGHLIGHT else 2,
            )
            weight = "bold" if c in HIGHLIGHT else "normal"
            axes.text(
                -0.04,
                mean_rank[c],
                f"{NAMES[c]}  {mean_rank[c]}",
                ha="right",
                va="center",
                color=TEXT,
                fontsize=profile.font_points - 1,
                fontweight=weight,
            )
            axes.text(
                1.04,
                median_rank[c],
                f"{median_rank[c]}  {NAMES[c]}",
                ha="left",
                va="center",
                color=TEXT,
                fontsize=profile.font_points - 1,
                fontweight=weight,
            )
        axes.set_ylim(n + 0.6, 0.4)
        axes.set_xlim(-0.75, 1.75)
        axes.set_xticks([0, 1], ["Mean", "Median"])
        axes.set_yticks([])
        axes.tick_params(axis="x", colors=TEXT, length=0, labelsize=profile.font_points)
        axes.xaxis.set_ticks_position("top")
        for side in ("top", "right", "left", "bottom"):
            axes.spines[side].set_visible(False)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.95)


def figure_ranges(results: dict[str, Any], output: Path) -> None:
    """Every rank each country takes across the eighteen specifications on S*."""
    block = results["all_on_s_star"]
    specs, ranks, by_country = block["specifications"], block["ranks"], block["by_country"]
    countries = sorted(block["countries"], key=lambda c: (by_country[c]["median"], c))
    n_specs, n = len(specs), len(countries)
    title = f"Every rank each country takes across {n_specs} ways of measuring wealth"
    meta = FigureMetadata(
        figure_id="rank-ranges",
        title=title,
        caption=(
            f"The {n} countries covered by both UBS and the OECD Wealth Distribution Database, "
            f"ranked within this set under {n_specs} specifications: source, mean or median, "
            "adult, person or household, market exchange rate or PPP. Each dot is one "
            "specification; the bar spans the best and worst rank. Countries are ordered by "
            "median rank. " + SOURCE
        ),
        alt_text=(
            f"Dot-range chart of {n} countries. The United States spans ranks "
            f"{by_country['USA']['best']} to {by_country['USA']['worst']}, Luxembourg stays at 1 "
            "or 2, Greece near the bottom, and most countries move across several places."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        for row, c in enumerate(countries):
            lo, hi = by_country[c]["best"], by_country[c]["worst"]
            axes.plot(
                [lo, hi], [row, row], color=MUTED, linewidth=5, solid_capstyle="round", zorder=1
            )
            for source, colour, offset in (("UBS", UBS_COLOUR, -0.13), ("OECD", OECD_COLOUR, 0.13)):
                xs = [ranks[s["key"]][c] for s in specs if s["source"] == source]
                axes.scatter(
                    xs,
                    [row + offset] * len(xs),
                    s=16,
                    color=colour,
                    zorder=3,
                    edgecolors="white",
                    linewidths=0.5,
                    label=f"{source} specification" if row == 0 else None,
                )
        axes.set_yticks(range(n), [NAMES[c] for c in countries])
        axes.set_ylim(n - 0.4, -0.6)
        axes.set_xlim(0.4, n + 0.6)
        axes.set_xticks(range(1, n + 1))
        axes.set_xlabel("Rank within the set (1 = wealthiest)")
        chrome(axes, "x")
        axes.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1.0), ncols=2)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.9)


def figure_sensitivity(results: dict[str, Any], output: Path) -> None:
    """Mean absolute rank change when one choice flips and the others stay fixed."""
    main = results["all_on_s_star"]["one_factor"]
    gross = results["gross_on_covered"]["one_factor"]["wealth"]
    n_main = len(results["all_on_s_star"]["countries"])
    n_gross = len(results["gross_on_covered"]["countries"])
    rows = sorted(
        [
            (CHOICE[k], v["mean_absolute_rank_change"], v["largest_move"], False)
            for k, v in main.items()
        ],
        key=lambda r: r[1],
    )
    rows = [
        (
            CHOICE["wealth"] + f" ({n_gross} countries)",
            gross["mean_absolute_rank_change"],
            gross["largest_move"],
            True,
        ),
        *rows,
    ]
    title = "Which choice moves the ranking most"
    meta = FigureMetadata(
        figure_id="choice-sensitivity",
        title=title,
        caption=(
            "Average number of places a country moves when one choice changes and every other "
            f"choice is held fixed, over the {n_main} countries covered by both sources; the "
            f"largest single move is printed next to each bar. Net or gross wealth is measured on "
            f"the {n_gross} countries for which UBS publishes a debt share. " + SOURCE
        ),
        alt_text=(
            "Horizontal bars. Switching source or statistic moves countries by more than two and a "
            "half places on average, the currency basis by about one, the population unit by less "
            "than one, and net or gross wealth by a fraction of a place."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        for i, (_label, value, largest, separate) in enumerate(rows):
            axes.barh(
                i,
                value,
                color=MUTED if separate else UBS_COLOUR,
                height=0.6,
                hatch="//" if separate else None,
                edgecolor="white",
            )
            axes.text(
                value + 0.06,
                i,
                f"{value:.1f}  (largest move {largest:g})",
                va="center",
                color=TEXT,
                fontsize=profile.font_points - 1,
            )
        axes.set_yticks(range(len(rows)), [r[0] for r in rows])
        axes.set_xlabel("Places moved, on average")
        axes.set_xlim(0, max(r[1] for r in rows) * 1.6)
        chrome(axes, "x")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.5)


def figure_us(results: dict[str, Any], output: Path) -> None:
    """The US rank under each specification on S*."""
    block = results["all_on_s_star"]
    specs, ranks = block["specifications"], block["ranks"]
    n = len(block["countries"])
    order = sorted(specs, key=lambda s: (ranks[s["key"]]["USA"], s["key"]))
    title = f"The United States among {n} countries, under each way of measuring"
    meta = FigureMetadata(
        figure_id="us-ranks",
        title=title,
        caption=(
            f"Rank of the United States within the {n} countries covered by both UBS and the OECD "
            "Wealth Distribution Database, under each specification. UBS: 2025, per adult or per "
            "person. OECD: household surveys, US 2022, per household or per person. " + SOURCE
        ),
        alt_text=(
            "Dot chart. Every mean puts the United States 1st or 2nd. The medians put it between "
            f"{min(ranks[s['key']]['USA'] for s in specs if s['statistic'] == 'median')}th and "
            f"{max(ranks[s['key']]['USA'] for s in specs if s['statistic'] == 'median')}th, with "
            "the OECD household medians the most favourable."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        for i, s in enumerate(order):
            colour = UBS_COLOUR if s["source"] == "UBS" else OECD_COLOUR
            axes.plot([1, ranks[s["key"]]["USA"]], [i, i], color=GRID, linewidth=1, zorder=1)
            axes.scatter(
                [ranks[s["key"]]["USA"]],
                [i],
                s=36,
                color=colour,
                zorder=3,
                edgecolors="white",
                linewidths=0.6,
            )
        axes.set_yticks(range(len(order)), [spec_label(s) for s in order])
        axes.set_ylim(len(order) - 0.4, -0.6)
        axes.set_xlim(0.5, n + 0.5)
        axes.set_xticks(range(1, n + 1))
        axes.set_xlabel(f"Rank of the United States (1 = wealthiest of {n})")
        chrome(axes, "x")
        axes.tick_params(axis="y", labelsize=profile.font_points - 1)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.85)


def main(argv: Sequence[str] | None = None) -> int:
    """Write every figure into a new directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    results = json.loads(args.results.read_text(encoding="utf-8"))
    args.output.mkdir(parents=False, exist_ok=False)
    figure_slope(results, args.output)
    figure_ranges(results, args.output)
    figure_sensitivity(results, args.output)
    figure_us(results, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
