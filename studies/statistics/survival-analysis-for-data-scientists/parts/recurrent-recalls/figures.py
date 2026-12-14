"""Publication figures for Part 6, drawn from results.json only.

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
PALETTE = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17")
ERAS = ("2000-2006", "2007-2013", "2014-2019")
YEAR = 365.25
MIN_AT_RISK = 100
SOURCE = (
    "Source: NHTSA recalls flat file (US public domain), snapshot of 14 December 2026, light "
    "vehicles of model years 2000 to 2019. Own calculations."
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


def log_ticks(axis: Any, values: Sequence[float]) -> None:
    ticker = import_module("matplotlib.ticker")
    axis.set_major_locator(ticker.FixedLocator(list(values)))
    axis.set_major_formatter(ticker.FixedFormatter([f"{v:g}" for v in values]))
    axis.set_minor_locator(ticker.NullLocator())


def figure_mcf(results: dict[str, Any], output: Path) -> None:
    curves = results["mcf_curves"]
    eras = results["units"]["by_era"]
    title = "Further recalls after a vehicle's first, by model-year group"
    meta = FigureMetadata(
        figure_id="mean-cumulative-recalls",
        title=title,
        caption=(
            "Mean cumulative number of further recall reports per make, model and model year, "
            "by years since its first recall report (Nelson-Aalen estimator for recurrent "
            "events), for three groups of model years. Each curve stops where fewer than 100 "
            "units remain under follow-up. " + SOURCE
        ),
        alt_text=(
            "Three rising curves. Five years after a first recall, the mean number of further "
            f"recalls is {eras['2000-2006']['mcf']['5']['mcf']:.2f} for model years 2000 to "
            f"2006, {eras['2007-2013']['mcf']['5']['mcf']:.2f} for 2007 to 2013 and "
            f"{eras['2014-2019']['mcf']['5']['mcf']:.2f} for 2014 to 2019. The newest group "
            "rises fastest from the start."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        for era, colour in zip(ERAS, PALETTE, strict=False):
            xs, ys = [], []
            for year, value, at_risk in zip(
                curves["years"], curves["mcf"][era], curves["at_risk"][era], strict=True
            ):
                if at_risk < MIN_AT_RISK:
                    break
                xs.append(year)
                ys.append(value)
            axes.step(
                xs,
                ys,
                where="post",
                color=colour,
                linewidth=1.8,
                label=f"Model years {era} ({eras[era]['units']:,} units)",
            )
        axes.set_xlim(0, 20)
        axes.set_ylim(0, None)
        axes.set_xlabel("Years since the first recall report")
        axes.set_ylabel("Mean further recalls per unit")
        axes.legend(frameon=False, loc="upper left", fontsize=profile.font_points - 1)
        chrome(axes)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62)


def figure_gaps(results: dict[str, Any], output: Path) -> None:
    gaps = results["gap_times"]
    labels = {"2": "Second recall", "3": "Third", "4": "Fourth", "5": "Fifth or later"}
    title = "Time to the next recall, by how many recalls came before"
    meta = FigureMetadata(
        figure_id="gap-times-by-event-number",
        title=title,
        caption=(
            "Kaplan-Meier share of units still without their next recall report, by days since "
            "the previous one, for the second, third, fourth and later recalls. Each curve uses "
            "only the units that had the previous recall, so the later curves describe a "
            "smaller, more recall-prone group. " + SOURCE
        ),
        alt_text=(
            "Four falling curves, each lower than the one before. The median time to the next "
            f"recall is {gaps['2']['median_days']:.0f} days for the second recall, "
            f"{gaps['3']['median_days']:.0f} for the third, {gaps['4']['median_days']:.0f} for "
            f"the fourth and {gaps['5']['median_days']:.0f} for the fifth and later."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        for (k, label), colour in zip(labels.items(), PALETTE, strict=False):
            xs, ys = [0.0], [100.0]
            for t, s, at_risk in gaps[k]["curve"]:
                if at_risk < MIN_AT_RISK:
                    break
                xs.append(t / YEAR)
                ys.append(100 * s)
            axes.step(
                xs,
                ys,
                where="post",
                color=colour,
                linewidth=1.8,
                label=f"{label} ({gaps[k]['gaps']:,} gaps)",
            )
        axes.axhline(50, color=TEXT_SECONDARY, linewidth=0.8, linestyle=":")
        axes.set_xlim(0, 15)
        axes.set_ylim(0, 102)
        axes.set_xlabel("Years since the previous recall report")
        axes.set_ylabel("Still without the next recall (%)")
        axes.legend(frameon=False, loc="upper right", fontsize=profile.font_points - 1)
        chrome(axes)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62)


def figure_methods(results: dict[str, Any], output: Path) -> None:
    models = results["models"]
    covariates = (
        ("model year 2007-2013", "Model years 2007-2013"),
        ("model year 2014-2019", "Model years 2014-2019"),
        ("first recall at 1-3 years", "First recall at 1-3 years"),
        ("first recall at 3-6 years", "First recall at 3-6 years"),
        ("first recall at 6+ years", "First recall at 6+ years"),
        ("first recall involved air bags", "First recall on air bags"),
    )
    methods = (
        ("andersen_gill", "naive", "Andersen-Gill, naive interval", PALETTE[0]),
        ("andersen_gill", "robust", "Andersen-Gill, robust interval", PALETTE[1]),
        ("pwp_gap_time", "robust", "PWP gap time, robust", PALETTE[2]),
        ("first_gap", "robust", "Second recall only", PALETTE[3]),
    )
    ag = models["andersen_gill"]
    title = "Hazard ratios of a further recall, by recurrent-event method"
    meta = FigureMetadata(
        figure_id="hazard-ratios-by-method",
        title=title,
        caption=(
            "Hazard ratios of a further recall report, with 95% intervals, for model-year "
            "group (against 2000-2006), age of the vehicle at its first recall (against under "
            "one year) and whether the first recall concerned air bags. Andersen-Gill model "
            "with naive and with robust (clustered by unit) intervals, Prentice-Williams-"
            "Peterson gap-time model stratified by recall number, and a Cox model of the time "
            "to the second recall only. Logarithmic axis. " + SOURCE
        ),
        alt_text=(
            "Six groups of four estimates. All methods agree on the direction: later model "
            "years have more further recalls and vehicles first recalled when older have fewer. "
            f"The Andersen-Gill robust intervals are {ag['model year 2014-2019']['se_ratio']:.2f} "
            "times as wide as the naive ones for the newest model years. The gap-time model "
            "gives smaller age effects than the other methods."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        offsets = (-0.27, -0.09, 0.09, 0.27)
        for (key, kind, label, colour), offset in zip(methods, offsets, strict=True):
            for row, (name, _) in enumerate(covariates):
                est = models[key][name]
                y = len(covariates) - 1 - row - offset
                axes.plot(
                    [est[f"{kind}_low"], est[f"{kind}_high"]], [y, y], color=colour, linewidth=1.4
                )
                axes.plot(
                    est["hr"],
                    y,
                    "o",
                    color=colour,
                    markersize=4,
                    label=label if row == 0 else None,
                )
        axes.axvline(1, color=TEXT_SECONDARY, linewidth=0.8)
        axes.set_xscale("log")
        axes.set_xlim(0.28, 1.8)
        log_ticks(axes.xaxis, (0.3, 0.5, 0.7, 1, 1.5))
        axes.set_yticks(range(len(covariates) - 1, -1, -1), [label for _, label in covariates])
        axes.set_ylim(-0.6, len(covariates) - 0.4)
        axes.set_xlabel("Hazard ratio of a further recall (log scale)")
        axes.legend(frameon=False, loc="upper left", fontsize=profile.font_points - 1)
        chrome(axes, "x")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.7)


def figure_prior_count(results: dict[str, Any], output: Path) -> None:
    observed = results["models"]["andersen_gill_prior_count"]
    simulated = results["simulation"]["prior_count_hr"]
    rows = (
        ("1", "1 earlier later recall", "One earlier"),
        ("2", "2 earlier later recalls", "Two earlier"),
        ("3+", "3+ earlier later recalls", "Three or more"),
    )
    title = "Do earlier recalls bring on the next? Observed, and with no such effect"
    meta = FigureMetadata(
        figure_id="earlier-recalls-hazard-ratio",
        title=title,
        caption=(
            "Hazard ratio of a further recall by the number of further recalls the unit has "
            "already had, against none, from an Andersen-Gill model. Dots with robust 95% "
            "intervals: the recall data, adjusted for model-year group, age at the first "
            "recall and air bags. Bars: range over 20 simulated sets of 8,000 units whose "
            "recalls follow a Poisson process with a gamma-distributed rate that differs between "
            "units, so earlier recalls change nothing (true ratio 1). Logarithmic axis. " + SOURCE
        ),
        alt_text=(
            "Three rows. In the recall data the hazard ratio rises from "
            f"{observed['1 earlier later recall']['hr']:.1f} with one earlier recall to "
            f"{observed['3+ earlier later recalls']['hr']:.1f} with three or more. In the "
            f"simulation, where the true ratio is 1, it rises from {simulated['1']['mean']:.1f} "
            f"to {simulated['3+']['mean']:.1f}."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        for i, (sim_key, obs_key, _label) in enumerate(rows):
            y = len(rows) - 1 - i
            est = observed[obs_key]
            axes.plot(
                [est["robust_low"], est["robust_high"]],
                [y + 0.12, y + 0.12],
                color=PALETTE[0],
                linewidth=1.6,
            )
            axes.plot(
                est["hr"], y + 0.12, "o", color=PALETTE[0], markersize=5,
                label="Recall data" if i == 0 else None,
            )  # fmt: skip
            sim = simulated[sim_key]
            sim_label = "Simulated, no effect of earlier recalls" if i == 0 else None
            axes.plot(
                [sim["min"], sim["max"]], [y - 0.12, y - 0.12], color=PALETTE[1], linewidth=4,
                solid_capstyle="butt", label=sim_label,
            )  # fmt: skip
        axes.axvline(1, color=TEXT_SECONDARY, linewidth=0.8)
        axes.annotate(
            "true ratio in the simulation",
            (1, 2.45),
            xytext=(4, 0),
            textcoords="offset points",
            fontsize=profile.font_points - 1,
            color=TEXT_SECONDARY,
            va="center",
        )
        axes.set_xscale("log")
        axes.set_xlim(0.8, 16)
        log_ticks(axes.xaxis, (1, 2, 4, 8, 16))
        axes.set_yticks(range(len(rows) - 1, -1, -1), [label for _, _, label in rows])
        axes.set_ylim(-0.6, len(rows) - 0.2)
        axes.set_xlabel("Hazard ratio of a further recall, against no earlier one (log scale)")
        axes.legend(frameon=False, loc="lower right", fontsize=profile.font_points - 1)
        chrome(axes, "x")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.5)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    results = json.loads(args.results.read_text(encoding="utf-8"))
    args.output.mkdir(parents=False, exist_ok=False)
    figure_mcf(results, args.output)
    figure_gaps(results, args.output)
    figure_methods(results, args.output)
    figure_prior_count(results, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
