"""Publication figures for Part 4, drawn from results.json only.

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

TEXT = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e6e6e6"
ACCEPTED = "#257de0"
NOT_ACCEPTED = "#f47230"
NAIVE = "#f47230"
VARYING = "#257de0"
LANDMARK = "#00b894"
SOURCE = (
    "Source: Stack Exchange data dump, 2025-12-31 release (community re-upload, CC BY-SA), "
    "Cross Validated, aggregated to daily risk sets. Own calculations."
)


def new_figure(profile: FigureProfile) -> Any:
    figure_module = import_module("matplotlib.figure")
    return figure_module.Figure(
        figsize=(profile.width_inches, profile.height_inches), dpi=profile.dpi, layout="constrained"
    )


def finish(figure: Any, profile: FigureProfile, title: str) -> Any:
    if profile.show_title:
        figure.suptitle(title, color=TEXT, x=0.01, ha="left", fontweight="bold")
    return figure


def chrome(axes: Any, grid_axis: str = "y") -> None:
    axes.spines[["top", "right"]].set_visible(False)
    axes.spines[["left", "bottom"]].set_color(TEXT_SECONDARY)
    axes.tick_params(colors=TEXT_SECONDARY)
    axes.grid(axis=grid_axis, color=GRID, linewidth=0.6)
    axes.set_axisbelow(True)


def fixed_ticks(axis: Any, values: Sequence[float], labels: Sequence[str]) -> None:
    ticker = import_module("matplotlib.ticker")
    axis.set_major_locator(ticker.FixedLocator(list(values)))
    axis.set_major_formatter(ticker.FixedFormatter(list(labels)))
    axis.set_minor_locator(ticker.NullLocator())


def figure_curves(results: dict[str, Any], output: Path) -> None:
    naive = results["naive"]["curves"]
    varying = results["time_varying"]["curves"]
    title = "Share still answering: classified once, or as acceptance happens"
    meta = FigureMetadata(
        figure_id="two-ways-to-count",
        title=title,
        caption=(
            "Share of Cross Validated answerers still answering by days since their first "
            "answer. Left: Kaplan-Meier curves with each answerer classified once by whether "
            "an answer was ever accepted. Right: Simon-Makuch curves, with answerers counted "
            "as accepted only from the day after their first acceptance, so the accepted curve "
            "starts on day 2. Logarithmic day axis. " + SOURCE
        ),
        alt_text=(
            "Two panels. On the left, the ever-accepted curve sits far above the never-accepted "
            f"curve from day 1, {100 * naive['points']['1']['s1']:.0f}% against "
            f"{100 * naive['points']['1']['s0']:.0f}%. On the right, the not-yet-accepted curve "
            "starts lower because most one-time answerers are in it, and the accepted curve "
            "starts later and falls in step with it."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        panels = figure.subplots(1, 2, sharey=True)
        for axes, data, labels, heading in (
            (panels[0], naive, ("Never accepted", "Ever accepted"), "Classified once"),
            (panels[1], varying, ("Not accepted yet", "Accepted"), "Time-varying"),
        ):
            series = data["series"]
            axes.step(
                [s[0] for s in series],
                [100 * s[1] for s in series],
                where="post",
                color=NOT_ACCEPTED,
                linewidth=1.6,
                label=labels[0],
            )
            started = [s for s in series if s[4] > 0]
            axes.step(
                [s[0] for s in started],
                [100 * s[2] for s in started],
                where="post",
                color=ACCEPTED,
                linewidth=1.6,
                label=labels[1],
            )
            axes.set_xscale("log")
            axes.set_xlim(1, 3652)
            fixed_ticks(axes.xaxis, (1, 7, 30, 365, 3652), ("1", "7", "30", "365", "3652"))
            axes.set_xlabel("Days since first answer")
            axes.set_title(heading, color=TEXT, fontsize=profile.font_points + 1, loc="left")
            axes.legend(frameon=False, loc="upper right", fontsize=profile.font_points - 1)
            chrome(axes, "both")
        panels[0].set_ylabel("Still answering (%)")
        panels[0].set_ylim(0, 102)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.58)


def figure_ratios(results: dict[str, Any], output: Path) -> None:
    rows = [
        ("Ever accepted, pooled", results["naive"]["pooled"], NAIVE),
        ("Ever accepted, within cohorts", results["naive"]["stratified"], NAIVE),
        ("Time-varying, pooled", results["time_varying"]["pooled"], VARYING),
        ("Time-varying, within cohorts", results["time_varying"]["stratified"], VARYING),
        *(
            (f"Landmark at {lm['landmark']} days", lm["cox"], LANDMARK)
            for lm in results["landmarks"]
        ),
    ]
    title = "Hazard ratio of stopping, accepted against not accepted, by method"
    meta = FigureMetadata(
        figure_id="hazard-ratio-by-method",
        title=title,
        caption=(
            "Cox hazard ratios of stopping answering for answerers with an accepted answer "
            "against those without, with 95% intervals, logarithmic axis. Ever accepted: each "
            "answerer classified once. Time-varying: acceptance counted from the day after it "
            "happened. Within cohorts: stratified by year of first answer. Landmark: answerers "
            "still answering at the landmark, classified by acceptance up to it. " + SOURCE
        ),
        alt_text=(
            f"Eight estimates. The two naive ones are about {results['naive']['pooled']['hr']:.2f} "
            f"and {results['naive']['stratified']['hr']:.2f}. The time-varying ones are "
            f"{results['time_varying']['pooled']['hr']:.2f} and "
            f"{results['time_varying']['stratified']['hr']:.2f}. The landmark estimates go from "
            f"{results['landmarks'][0]['cox']['hr']:.2f} at 7 days to "
            f"{results['landmarks'][-1]['cox']['hr']:.2f} at 365."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        positions = list(range(len(rows)))[::-1]
        for y, (_, fit, colour) in zip(positions, rows, strict=True):
            axes.errorbar(
                [fit["hr"]],
                [y],
                xerr=[[fit["hr"] - fit["low"]], [fit["high"] - fit["hr"]]],
                fmt="o",
                color=colour,
                elinewidth=1,
                capsize=2,
                markersize=4.5,
            )
            axes.annotate(
                f"{fit['hr']:.2f}",
                (fit["low"], y),
                xytext=(-6, 0),
                textcoords="offset points",
                ha="right",
                va="center",
                fontsize=profile.font_points - 1,
                color=TEXT_SECONDARY,
            )
        axes.axvline(1, color=TEXT_SECONDARY, linewidth=0.8)
        axes.set_xscale("log")
        axes.set_xlim(0.4, 1.6)
        fixed_ticks(axes.xaxis, (0.5, 0.7, 1, 1.4), ("0.5", "0.7", "1", "1.4"))
        axes.set_yticks(positions, [r[0] for r in rows])
        axes.set_xlabel("Hazard ratio of stopping (log scale)")
        chrome(axes, "x")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62)


def figure_cohorts(results: dict[str, Any], output: Path) -> None:
    cohorts = results["by_cohort"]
    title = "The same comparison in each year's new answerers"
    meta = FigureMetadata(
        figure_id="hazard-ratio-by-cohort",
        title=title,
        caption=(
            "Cox hazard ratios of stopping answering, accepted against not accepted, fitted "
            "separately for the answerers whose first answer came in each year from 2010 to "
            "2023, with each answerer classified once (orange) and with acceptance as a "
            "time-varying covariate (blue, with 95% intervals). Logarithmic axis. " + SOURCE
        ),
        alt_text=(
            "Two series across first-answer years. The classified-once ratios lie between "
            f"{min(c['naive']['hr'] for c in cohorts):.2f} and "
            f"{max(c['naive']['hr'] for c in cohorts):.2f} in every year. The time-varying "
            f"ratios lie between {min(c['time_varying']['hr'] for c in cohorts):.2f} and "
            f"{max(c['time_varying']['hr'] for c in cohorts):.2f}, around 1."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        years = [c["cohort"] for c in cohorts]
        axes.plot(
            [y - 0.12 for y in years],
            [c["naive"]["hr"] for c in cohorts],
            "o",
            color=NAIVE,
            markersize=4.5,
            label="Ever accepted (classified once)",
        )
        axes.errorbar(
            [y + 0.12 for y in years],
            [c["time_varying"]["hr"] for c in cohorts],
            yerr=[
                [c["time_varying"]["hr"] - c["time_varying"]["low"] for c in cohorts],
                [c["time_varying"]["high"] - c["time_varying"]["hr"] for c in cohorts],
            ],
            fmt="o",
            color=VARYING,
            elinewidth=0.9,
            capsize=1.5,
            markersize=4.5,
            label="Time-varying",
        )
        axes.axhline(1, color=TEXT_SECONDARY, linewidth=0.8)
        axes.set_yscale("log")
        fixed_ticks(axes.yaxis, (0.25, 0.5, 1, 1.5), ("0.25", "0.5", "1", "1.5"))
        axes.set_ylim(0.22, 1.8)
        axes.set_xticks(years[::2], [str(y) for y in years[::2]])
        axes.set_xlabel("Year of first answer")
        axes.set_ylabel("Hazard ratio of stopping")
        axes.legend(frameon=False, loc="lower right", fontsize=profile.font_points - 1)
        chrome(axes, "y")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.56)


def figure_simulation(results: dict[str, Any], output: Path) -> None:
    sim = results["simulation"]
    title = "When acceptance does nothing: what the two analyses report"
    meta = FigureMetadata(
        figure_id="simulation-null-effect",
        title=title,
        caption=(
            f"Hazard ratios of stopping from {sim['replicates']} simulated sites of "
            f"{sim['users']:,} answerers each, in which acceptance has no effect on stopping "
            "(true hazard ratio 1). Each dot is one simulated site. Synthetic data, with the "
            "parameters given in the study README."
        ),
        alt_text=(
            f"Two rows of dots. The classified-once ratios cluster tightly around "
            f"{sim['naive']['median']:.2f}. The time-varying ratios scatter around "
            f"{sim['time_varying']['median']:.2f}, between {sim['time_varying']['min']:.2f} and "
            f"{sim['time_varying']['max']:.2f}."
        ),
        source="Simulated data; see the study README for the parameters.",
        data_kind="synthetic",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        for y, values, colour in (
            (1, sim["naive_values"], NAIVE),
            (0, sim["time_varying_values"], VARYING),
        ):
            jitter = [((i * 37) % 11 - 5) * 0.025 for i in range(len(values))]
            axes.plot(
                values,
                [y + j for j in jitter],
                "o",
                color=colour,
                markersize=3.5,
                alpha=0.85,
            )
        axes.axvline(1, color=TEXT_SECONDARY, linewidth=0.8)
        axes.annotate(
            "true ratio",
            (1, 1.45),
            xytext=(4, 0),
            textcoords="offset points",
            fontsize=profile.font_points - 1,
            color=TEXT_SECONDARY,
            va="center",
        )
        axes.set_xscale("log")
        axes.set_xlim(0.25, 1.6)
        fixed_ticks(axes.xaxis, (0.3, 0.5, 0.7, 1, 1.4), ("0.3", "0.5", "0.7", "1", "1.4"))
        axes.set_ylim(-0.6, 1.6)
        axes.set_yticks([1, 0], ["Ever accepted\n(classified once)", "Time-varying"])
        axes.set_xlabel("Estimated hazard ratio of stopping (log scale)")
        chrome(axes, "x")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.42)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    results = json.loads(args.results.read_text(encoding="utf-8"))
    args.output.mkdir(parents=False, exist_ok=False)
    figure_curves(results, args.output)
    figure_ratios(results, args.output)
    figure_cohorts(results, args.output)
    figure_simulation(results, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
