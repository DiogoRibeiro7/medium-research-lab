"""Publication figures for Part 11, drawn from results.json only.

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
GRID_COLOUR = "#e6e6e6"
PALETTE = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17")
ARMS = (
    ("never", "Never smoked", PALETTE[0], "-", "o"),
    ("former", "Former smokers", PALETTE[2], "--", "s"),
    ("current", "Current smokers", PALETTE[1], "-.", "D"),
)
SOURCE = (
    "National Center for Health Statistics, NHANES 1999-2018 and 2019 public-use linked "
    "mortality files: adults aged 20 and over, followed to the end of 2019"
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


def chrome(axes: Any, grid_axis: str = "both") -> None:
    axes.spines[["top", "right"]].set_visible(False)
    axes.spines[["left", "bottom"]].set_color(TEXT_SECONDARY)
    axes.tick_params(colors=TEXT_SECONDARY)
    axes.grid(axis=grid_axis, color=GRID_COLOUR, linewidth=0.6)
    axes.set_axisbelow(True)


def figure_hazard_ratios(results: dict[str, Any], output: Path) -> None:
    point, boot = results["point"], results["bootstrap"]
    rows = (
        ("crude", "Crude"),
        ("age_sex", "Age and sex"),
        ("adjusted", "All confounders"),
        ("adjusted_with_prior_disease", "Confounders and prior disease"),
    )
    title = "The hazard ratio for smoking depends on what the model holds fixed"
    meta = FigureMetadata(
        figure_id="hazard-ratios-by-adjustment",
        title=title,
        caption=(
            "Hazard ratios against never smokers from grouped-time proportional hazards models "
            "with a baseline hazard for each year of follow-up, survey-weighted, with 95% "
            "intervals from 200 bootstrap samples of persons. The last row is the marginal "
            "structural model, weighted by the inverse probability of smoking status given the "
            "confounders. Confounders: age, sex, race and Hispanic origin, education and income. "
            "Prior disease: heart disease, stroke, emphysema or cancer at the interview. "
            "Source: " + SOURCE + ". Own calculations."
        ),
        alt_text=(
            "Current against never smokers: "
            + ", ".join(
                f"{label.lower()} {point[f'hr[{name}][smoking=current]']:.2f}"
                for name, label in rows
            )
            + f", weighted marginal {point['msm_hr[smoking=current]']:.2f}. Former smokers: "
            + ", ".join(
                f"{label.lower()} {point[f'hr[{name}][smoking=former]']:.2f}"
                for name, label in rows
            )
            + f", weighted marginal {point['msm_hr[smoking=former]']:.2f}."
        ),
        source=SOURCE,
        data_kind="empirical",
    )
    labels = [label for _, label in rows] + ["Inverse probability weighted"]
    keys = [f"hr[{name}][smoking={{arm}}]" for name, _ in rows] + ["msm_hr[smoking={arm}]"]

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        positions = list(range(len(labels)))[::-1]
        for offset, (arm, label, colour, _, marker) in zip(
            (0.15, -0.15), (ARMS[2], ARMS[1]), strict=True
        ):
            for y, key in zip(positions, keys, strict=True):
                name = key.format(arm=arm)
                low, high = boot[name]["low"], boot[name]["high"]
                axes.plot([low, high], [y + offset] * 2, color=colour, linewidth=1.4)
            axes.scatter(
                [point[key.format(arm=arm)] for key in keys],
                [y + offset for y in positions],
                color=colour,
                marker=marker,
                s=26,
                zorder=3,
                label=label,
            )
        axes.axvline(1, color=TEXT_SECONDARY, linewidth=0.8)
        axes.set_xscale("log")
        axes.set_xticks([1, 1.5, 2, 3], ["1", "1.5", "2", "3"])
        axes.minorticks_off()
        axes.set_yticks(positions, labels, fontsize=profile.font_points - 1)
        axes.set_xlabel("Hazard ratio against never smokers (log scale)")
        axes.legend(frameon=False, loc="lower right", fontsize=profile.font_points - 2)
        chrome(axes, "x")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.6)


def figure_survival(results: dict[str, Any], output: Path) -> None:
    g = results["gformula"]
    ipw = results["ipw"]
    horizon = results["horizon_years"]
    c = g["contrasts"]
    title = "Standardised survival: what smoking does to the share alive after 15 years"
    meta = FigureMetadata(
        figure_id="standardised-survival-curves",
        title=title,
        caption=(
            "Survival of the whole adult population if everyone had the given smoking status, "
            "standardised over age, sex, race and Hispanic origin, education and income. Solid "
            "lines: the parametric g-formula from a model with a hazard ratio for each period of "
            "follow-up. Dotted lines: inverse probability weighted life tables. Source: "
            + SOURCE
            + ". Own calculations."
        ),
        alt_text=(
            f"Standardised risk of death within {horizon} years: never "
            f"{100 * c[f'risk_{horizon}_never']:.1f}%, "
            f"former {100 * c[f'risk_{horizon}_former']:.1f}%, "
            f"current {100 * c[f'risk_{horizon}_current']:.1f}%. "
            "Inverse probability weighting gives "
            f"{100 * ipw['contrasts'][f'risk_{horizon}_never']:.1f}%, "
            f"{100 * ipw['contrasts'][f'risk_{horizon}_former']:.1f}% and "
            f"{100 * ipw['contrasts'][f'risk_{horizon}_current']:.1f}%."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        years = list(range(horizon + 1))
        for arm, label, colour, _, _ in ARMS:
            axes.plot(years, g["survival"][arm], color=colour, linewidth=1.8, label=label)
            axes.plot(years, ipw["survival"][arm], color=colour, linewidth=1.0, linestyle=":")
            end = g["survival"][arm][-1]
            axes.annotate(
                f"{100 * end:.1f}%",
                (horizon, end),
                xytext=(5, 0),
                textcoords="offset points",
                va="center",
                fontsize=profile.font_points - 2,
                color=TEXT_SECONDARY,
            )
        axes.set_xlim(0, horizon + 1.8)
        axes.set_ylim(0.74, 1.0)
        axes.set_xticks([0, 5, 10, 15])
        axes.set_yticks(
            [0.75, 0.8, 0.85, 0.9, 0.95, 1.0], ["75%", "80%", "85%", "90%", "95%", "100%"]
        )
        axes.set_xlabel("Years after the interview")
        axes.set_ylabel("Share alive")
        axes.legend(frameon=False, loc="lower left", fontsize=profile.font_points - 2)
        chrome(axes)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62)


def figure_hazard_ratio_over_time(results: dict[str, Any], output: Path) -> None:
    point, boot = results["point"], results["bootstrap"]
    marginal = results["gformula"]["marginal_hazard_ratios"]["current"]["by_year"]
    labels = results["periods"]
    spans = ((0, 5), (5, 10), (10, 15))
    conditional = "hr[adjusted_by_period][smoking=current:years {label}]"
    title = "Current smokers: a steady conditional hazard ratio, a falling marginal one"
    meta = FigureMetadata(
        figure_id="hazard-ratio-over-follow-up",
        title=title,
        caption=(
            "Hazard ratio of current against never smokers by year of follow-up. Steps: the "
            "conditional hazard ratio of the adjusted model with one ratio per period, with 95% "
            "bootstrap intervals. Line: the ratio of the standardised (marginal) hazards from "
            "the g-formula, year by year (its steps at years 5 and 10 come from the period model). "
            "Diamonds: the marginal structural model, by period. "
            "Source: " + SOURCE + ". Own calculations."
        ),
        alt_text=(
            "Conditional hazard ratios by period: "
            + ", ".join(
                f"years {label} {point[conditional.format(label=label)]:.2f}" for label in labels
            )
            + f". The marginal hazard ratio falls from {marginal[0]:.2f} in the first year to "
            f"{marginal[-1]:.2f} in year 15. Marginal structural model by period: "
            + ", ".join(
                f"{point[f'msm_hr[smoking=current:years {label}]']:.2f}" for label in labels
            )
            + "."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        for i, ((low, high), label) in enumerate(zip(spans, labels, strict=True)):
            key = f"hr[adjusted_by_period][smoking=current:years {label}]"
            axes.fill_between(
                [low, high], boot[key]["low"], boot[key]["high"], color=PALETTE[1], alpha=0.15, lw=0
            )
            axes.plot(
                [low, high],
                [point[key]] * 2,
                color=PALETTE[1],
                linewidth=2,
                label="Conditional (adjusted model)" if i == 0 else None,
            )
            msm = f"msm_hr[smoking=current:years {label}]"
            axes.scatter(
                [(low + high) / 2],
                [point[msm]],
                color=PALETTE[0],
                marker="D",
                s=28,
                zorder=3,
                label="Marginal structural model" if i == 0 else None,
            )
        years = [k + 0.5 for k in range(len(marginal))]
        axes.plot(
            years,
            marginal,
            color=TEXT,
            linewidth=1.3,
            marker="o",
            markersize=3,
            label="Marginal, g-formula",
        )
        axes.axhline(1, color=TEXT_SECONDARY, linewidth=0.8)
        axes.set_xlim(0, 15)
        axes.set_ylim(0.9, 3.0)
        axes.set_xticks([0, 5, 10, 15])
        axes.set_xlabel("Years after the interview")
        axes.set_ylabel("Hazard ratio, current against never")
        axes.legend(frameon=False, loc="upper right", fontsize=profile.font_points - 2)
        chrome(axes)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62)


def figure_survivors(results: dict[str, Any], output: Path) -> None:
    mix = results["gformula"]["survivor_mix"]
    times = ["0", "5", "10", "15"]
    title = "Who is left: fewer surviving smokers were 60 or over at the interview"
    meta = FigureMetadata(
        figure_id="survivors-after-follow-up",
        title=title,
        caption=(
            "Share aged 60 or over at the interview among the people still alive, in the "
            "standardised populations where everyone never smoked, had stopped or smoked. All "
            "three start with the same make-up. Source: " + SOURCE + ". Own calculations."
        ),
        alt_text=(
            "Share aged 60 or over among survivors after 0, 5, 10 and 15 years: "
            + "; ".join(
                f"{label.lower()} "
                + ", ".join(f"{100 * mix[arm][t]['share_aged_60_plus']:.1f}%" for t in times)
                for arm, label, *_ in ARMS
            )
            + "."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        xs = [int(t) for t in times]
        for arm, label, colour, style, marker in ARMS:
            ys = [100 * mix[arm][t]["share_aged_60_plus"] for t in times]
            axes.plot(
                xs, ys, color=colour, linestyle=style, marker=marker, markersize=4, label=label
            )
        axes.set_xticks(xs)
        axes.set_xlabel("Years after the interview")
        axes.set_ylabel("Survivors aged 60+ at the interview (%)")
        axes.legend(frameon=False, loc="upper right", fontsize=profile.font_points - 2)
        chrome(axes)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.6)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    results = json.loads(args.results.read_text(encoding="utf-8"))
    args.output.mkdir(parents=False, exist_ok=False)
    figure_hazard_ratios(results, args.output)
    figure_survival(results, args.output)
    figure_hazard_ratio_over_time(results, args.output)
    figure_survivors(results, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
