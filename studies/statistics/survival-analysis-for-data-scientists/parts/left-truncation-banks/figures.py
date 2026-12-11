"""Publication figures for Part 2, drawn from results.json only.

python figures.py --results /path/to/results.json --output /path/to/new-dir

Each figure is drawn twice by export_pair: for Medium (PNG, with title) and for
print (PDF, 117 mm wide, no title).
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from importlib import import_module
from pathlib import Path
from typing import Any

from medium_research.visualisation import FigureMetadata, FigureProfile, export_pair

BLUE = "#257de0"
ORANGE = "#f47230"
AQUA = "#00b894"
GREY = "#555555"
TEXT = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e6e6e6"
SOURCE = "Source: FDIC BankFind Suite, institutions and failures (public domain). Own calculations."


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
    axes.spines[["left", "bottom"]].set_color(TEXT_SECONDARY)
    axes.tick_params(colors=TEXT_SECONDARY)
    axes.grid(axis=grid_axis, color=GRID, linewidth=0.6)
    axes.set_axisbelow(True)


def band_label(lo: int, hi: int) -> str:
    """Age band as text: 0-2, 3-5, ..., 101+."""
    return f"{lo}+" if hi > 300 else f"{lo}-{hi - 1}"


def figure_failures(results: dict[str, Any], output: Path) -> None:
    """Commercial-bank failures per year, linked or not to an institution record."""
    rows = results["data"]["commercial_bank_failures_by_year"]
    title = "Commercial-bank failures per year, and whether the bank is in the FDIC's records"
    meta = FigureMetadata(
        figure_id="failures-by-year",
        title=title,
        caption=(
            "Failures of commercial banks (national, state member and state non-member charters) "
            "in the FDIC's failure list, 1934 to 2026, split by whether the failure carries a "
            "certificate number found in the FDIC's institutions file. Before 1970 none does, so "
            "the banks that failed are missing from the population the failures should be "
            "counted against. The analysis window opens on 1 January 1977. " + SOURCE
        ),
        alt_text=(
            "Bar chart by year. Orange bars for unlinked failures fill the years from 1934 "
            "to 1969, "
            "highest in the late 1930s. From the 1970s the bars are blue, linked, with a tall peak "
            "from 1985 to 1992 and a second one from 2009 to 2011."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        years = [r["year"] for r in rows]
        linked = [r["linked"] for r in rows]
        unlinked = [r["failures"] - r["linked"] for r in rows]
        axes.bar(years, linked, width=0.85, color=BLUE, label="bank in the institutions file")
        axes.bar(
            years,
            unlinked,
            width=0.85,
            bottom=linked,
            color=ORANGE,
            label="bank not in the institutions file",
        )
        axes.axvline(1976.5, color=TEXT_SECONDARY, linewidth=0.8, linestyle="--")
        axes.text(
            1975.5,
            max(r["failures"] for r in rows) * 0.6,
            "window opens\n1 January 1977",
            color=TEXT_SECONDARY,
            fontsize=profile.font_points - 1,
            va="top",
            ha="right",
        )
        axes.set_xlim(1932, 2028)
        axes.set_ylabel("Failures per year")
        axes.legend(frameon=False, loc="upper left", fontsize=profile.font_points - 1)
        chrome(axes, "y")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.5)


def figure_lexis(results: dict[str, Any], output: Path) -> None:
    """Bank-years by calendar year and age, with every failure."""
    surface = results["lexis_surface"]
    title = "Where the banks were observed: calendar year against age"
    meta = FigureMetadata(
        figure_id="lexis-surface",
        title=title,
        caption=(
            "Bank-years of observation of US commercial banks by calendar year (one-year columns) "
            "and age (five-year rows), 1977 to 2026, on a logarithmic colour scale, with every "
            "failure as a dot at the year and age it happened. Banks founded long before 1977 "
            "are observed only from 1977, at the age they had reached. " + SOURCE
        ),
        alt_text=(
            "A heat map with calendar year across and age up the side. Observation is dense from "
            "age 0 to about 130 in every year, and rises diagonally as cohorts age. Failure dots "
            "cluster in two vertical bands, 1984 to 1993 and 2008 to 2014, mostly below age 40."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        colors = import_module("matplotlib.colors")
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        years = surface["years"]
        groups = surface["age_groups"]
        grid = [
            [surface["bank_years"][i][j] or float("nan") for i in range(len(years))]
            for j in range(len(groups))
        ]
        x_edges = [*years, years[-1] + 1]
        y_edges = [*groups, groups[-1] + (groups[1] - groups[0])]
        mesh = axes.pcolormesh(
            x_edges,
            y_edges,
            grid,
            cmap="Blues",
            norm=colors.LogNorm(vmin=1, vmax=4000),
            shading="flat",
        )
        points = surface["failures"]
        axes.scatter(
            [p[0] for p in points],
            [p[1] for p in points],
            s=2 if not profile.show_title else 4,
            color=ORANGE,
            linewidths=0,
            alpha=0.7,
            label="failure",
        )
        axes.set_ylim(0, 160)
        axes.set_xlim(years[0], years[-1] + 1)
        axes.set_xlabel("Calendar year")
        axes.set_ylabel("Age of the bank (years)")
        bar = figure.colorbar(mesh, ax=axes, pad=0.01)
        bar.set_label("bank-years in the cell", color=TEXT_SECONDARY)
        bar.ax.tick_params(colors=TEXT_SECONDARY)
        axes.legend(
            frameon=False, loc="upper left", fontsize=profile.font_points - 1, markerscale=3
        )
        axes.spines[["top", "right"]].set_visible(False)
        axes.tick_params(colors=TEXT_SECONDARY)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62)


def figure_survival(results: dict[str, Any], output: Path) -> None:
    """Failure-free survival on the age scale, three ways, and the risk sets."""
    block = results["survival"]
    title = "Share of banks without a failure by age, counted three ways"
    meta = FigureMetadata(
        figure_id="survival-three-ways",
        title=title,
        caption=(
            "Product-limit estimates of the share of US commercial banks that have not failed by "
            "each age, 1977 to 2026, with mergers and other exits treated as censoring: with "
            "delayed entry (each bank at risk only from the age it entered observation), counting "
            "every bank as at risk from its founding (naive), and for the banks founded from 1977 "
            "only, which enter at birth. Lower panel: the number of banks at risk at each age "
            "under the first two. " + SOURCE
        ),
        alt_text=(
            "Upper panel: three falling curves. The delayed-entry curve reaches "
            f"{block['delayed_entry']['at']['50']['survival']:.0%} at age 50, the naive one "
            f"{block['naive']['at']['50']['survival']:.0%}, and the curve for banks founded from "
            "1977 follows the delayed-entry curve to age 49. Lower panel: the naive risk set is "
            "about three times larger at young ages."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        top, bottom = figure.subplots(2, 1, sharex=True, height_ratios=[3, 1.2])
        for key, colour, style, label in (
            ("delayed_entry", BLUE, "-", "delayed entry"),
            ("naive", ORANGE, "--", "counted from founding (naive)"),
            ("founded_in_window", AQUA, ":", "founded from 1977 only"),
        ):
            grid = block[key]["grid"]
            if key == "founded_in_window":
                grid = [p for p in grid if p[0] <= 49]
            top.plot(
                [p[0] for p in grid],
                [p[1] for p in grid],
                color=colour,
                linestyle=style,
                linewidth=1.8,
                label=label,
                drawstyle="steps-post",
            )
        top.set_ylim(0.5, 1.0)
        ticker = import_module("matplotlib.ticker")
        top.yaxis.set_major_formatter(ticker.PercentFormatter(1.0, decimals=0))
        top.set_ylabel("Share without a failure")
        top.legend(frameon=False, loc="lower left", fontsize=profile.font_points - 1)
        chrome(top, "y")
        risk = block["at_risk_grid"]
        bottom.plot([r[0] for r in risk], [r[1] for r in risk], color=BLUE, linewidth=1.4)
        bottom.plot(
            [r[0] for r in risk], [r[2] for r in risk], color=ORANGE, linewidth=1.4, linestyle="--"
        )
        bottom.set_ylabel("At risk")
        bottom.set_xlabel("Age of the bank (years)")
        bottom.set_xlim(0, 160)
        bottom.yaxis.set_major_formatter(ticker.FuncFormatter(lambda v, _: f"{v / 1000:.0f}k"))
        chrome(bottom, "y")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.75)


def figure_hazard(results: dict[str, Any], output: Path) -> None:
    """Failures per 1,000 bank-years by age band, three ways."""
    hazard = results["hazard"]
    title = "Failures per 1,000 bank-years by age: what counting from founding hides"
    meta = FigureMetadata(
        figure_id="hazard-by-age",
        title=title,
        caption=(
            "Failures of US commercial banks per 1,000 bank-years by age band, 1977 to 2026, with "
            "95% intervals on a logarithmic axis: exposure counted from each bank's entry age "
            "(delayed entry), exposure counted from founding (naive), and banks founded from 1977 "
            "only. " + SOURCE
        ),
        alt_text=(
            "Dots with intervals for seven age bands. With delayed entry the rate rises from "
            f"{hazard['delayed_entry'][0]['rate']:.1f} at ages 0 to 2 to "
            f"{hazard['delayed_entry'][1]['rate']:.1f} at 3 to 5 and falls to "
            f"{hazard['delayed_entry'][-1]['rate']:.1f} past 100. The naive rates are three to "
            "five times lower at ages below 50."
        ),
        source=SOURCE,
        data_kind="empirical",
    )
    bands = hazard["delayed_entry"]
    labels = [band_label(b["from"], b["to"]) for b in bands]

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        for offset, key, colour, marker, label in (
            (-0.2, "delayed_entry", BLUE, "o", "delayed entry"),
            (0.0, "naive", ORANGE, "^", "counted from founding (naive)"),
            (0.2, "founded_in_window", AQUA, "s", "founded from 1977 only"),
        ):
            rows = [(i, r) for i, r in enumerate(hazard[key]) if r["events"] > 0]
            axes.errorbar(
                [i + offset for i, _ in rows],
                [r["rate"] for _, r in rows],
                yerr=[
                    [r["rate"] - r["lo"] for _, r in rows],
                    [r["hi"] - r["rate"] for _, r in rows],
                ],
                fmt=marker,
                color=colour,
                ecolor=colour,
                elinewidth=1,
                capsize=2,
                markersize=4,
                label=label,
            )
        axes.set_yscale("log")
        axes.set_xticks(range(len(labels)), labels)
        axes.set_xlabel("Age band (years)")
        axes.set_ylabel("Failures per 1,000 bank-years")
        axes.legend(frameon=False, loc="upper right", fontsize=profile.font_points - 1)
        chrome(axes, "y")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.6)


def figure_periods(results: dict[str, Any], output: Path) -> None:
    """Delayed-entry failure rates by age band within crisis and quiet periods."""
    rows = results["lexis_rates"]
    title = "Failure rates by age within the two banking crises and the quiet years between"
    meta = FigureMetadata(
        figure_id="hazard-by-period",
        title=title,
        caption=(
            "Failures of US commercial banks per 1,000 bank-years by age band, with delayed entry, "
            "split by calendar period: the two crisis periods on the left, the quiet periods on "
            "the right (note the different vertical scales). Bands with no failure are drawn at "
            "zero. " + SOURCE
        ),
        alt_text=(
            "Two panels of lines by age band. In 1984 to 1993 the rate peaks at ages 3 to 5 and "
            "in 2008 to 2014 at ages 6 to 10, both falling with age. In the quiet periods every "
            "rate is below four per 1,000."
        ),
        source=SOURCE,
        data_kind="empirical",
    )
    periods: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        periods.setdefault(r["period"], []).append(r)
    labels = [band_label(r["from"], r["to"]) for r in periods["1984-1993"]]
    crisis = (("1984-1993", BLUE, "o"), ("2008-2014", ORANGE, "s"))
    quiet = (("1977-1983", BLUE, "o"), ("1994-2007", ORANGE, "s"), ("2015-2026", AQUA, "^"))

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        left, right = figure.subplots(1, 2)
        for axes, group, name in ((left, crisis, "Crises"), (right, quiet, "Quiet years")):
            for period, colour, marker in group:
                values = [r["rate"] for r in periods[period]]
                axes.plot(
                    range(len(values)),
                    values,
                    color=colour,
                    marker=marker,
                    markersize=3.5,
                    linewidth=1.4,
                    label=period.replace("-", " to "),
                )
            axes.set_xticks(range(len(labels)), labels, rotation=45)
            axes.set_title(name, loc="left", color=TEXT, fontsize=profile.font_points)
            axes.set_ylim(bottom=0)
            axes.legend(frameon=False, loc="upper right", fontsize=profile.font_points - 1)
            chrome(axes, "y")
        left.set_ylabel("Failures per 1,000 bank-years")
        figure.supxlabel("Age band (years)", color=TEXT_SECONDARY, fontsize=profile.font_points)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.55)


def figure_simulation(results: dict[str, Any], output: Path) -> None:
    """A simulated population with a known hazard, observed through the same window."""
    sim = results["simulation"]
    title = "A known answer: simulated banks observed only from 1977"
    meta = FigureMetadata(
        figure_id="simulation",
        title=title,
        caption=(
            f"{sim['n_drawn']:,} simulated banks founded uniformly between 1850 and 2026, with a "
            "known piecewise-constant failure hazard and other exits at "
            f"{sim['other_exit_rate']:.0%} a year, observed only if alive on 1 January 1977 or "
            f"founded later ({sim['n_observed']:,} banks). The true share without a failure by "
            "age, the delayed-entry estimate and the naive estimate that counts every bank from "
            "founding."
        ),
        alt_text=(
            "Three curves by age. The delayed-entry estimate lies on the true curve. The naive "
            "estimate sits above both at every age, by about ten points at age 50."
        ),
        source="Simulation in analysis.py, seed 2026.",
        data_kind="synthetic",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        ages = sim["ages"]
        axes.plot(ages, sim["true"], color=GREY, linewidth=2.6, alpha=0.5, label="true")
        axes.plot(
            ages,
            sim["delayed_entry"],
            color=BLUE,
            linewidth=1.4,
            linestyle="--",
            label="delayed entry",
        )
        axes.plot(
            ages,
            sim["naive"],
            color=ORANGE,
            linewidth=1.4,
            linestyle=":",
            label="counted from founding (naive)",
        )
        ticker = import_module("matplotlib.ticker")
        axes.yaxis.set_major_formatter(ticker.PercentFormatter(1.0, decimals=0))
        axes.set_ylim(0.5, 1.0)
        axes.set_xlim(0, 150)
        axes.set_xlabel("Age (years)")
        axes.set_ylabel("Share without a failure")
        axes.legend(frameon=False, loc="upper right", fontsize=profile.font_points - 1)
        chrome(axes, "y")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.55)


def main(argv: Sequence[str] | None = None) -> int:
    """Write every figure into a new directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    results = json.loads(args.results.read_text(encoding="utf-8"))
    args.output.mkdir(parents=False, exist_ok=False)
    figure_failures(results, args.output)
    figure_lexis(results, args.output)
    figure_survival(results, args.output)
    figure_hazard(results, args.output)
    figure_periods(results, args.output)
    figure_simulation(results, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
