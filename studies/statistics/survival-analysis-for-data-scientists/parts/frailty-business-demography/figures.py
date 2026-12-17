"""Publication figures for Part 8, drawn from results.json only.

python figures.py --results /path/to/results.json --output /path/to/new-dir

Each figure is drawn twice by export_pair: for Medium (PNG, with title) and for
print (PDF, 117 mm wide, no title).
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Sequence
from importlib import import_module
from pathlib import Path
from typing import Any

from medium_research.visualisation import FigureMetadata, FigureProfile, export_pair

TEXT = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e6e6e6"
SURFACE = "#ffffff"
PALETTE = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17")
EUROSTAT = (
    "Eurostat, business demography (bd_9bd_sz_cl_r2 and bd_9fh_sz_cl_r2), cohorts born 2004 to "
    "2015 "
    "by country and NACE section"
)
BDS = "US Census Bureau, Business Dynamics Statistics, 2023 release, firm age tables, 2004 to 2023"
US_MIDPOINTS = (0.5, 1.5, 2.5, 3.5, 4.5, 7.5, 12.5, 17.5, 22.5, 30.0)
EU_MIDPOINTS = (0.25, 1.0, 2.0, 3.0, 4.0)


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


def pct(value: float, digits: int = 1) -> str:
    return f"{100 * value:.{digits}f}%"


def rate(probability: float) -> float:
    return -math.log(1 - probability)


def figure_hazards(results: dict[str, Any], output: Path) -> None:
    us = [rate(h) for h in results["us"]["hazard"]]
    eu_all = results["eu"]["all"]["annual_rate"]
    eu_emp = results["eu"]["employer"]["annual_rate"]
    title = "Exit rates of young firms fall with age, in the EU and in the US"
    meta = FigureMetadata(
        figure_id="exit-rate-by-firm-age",
        title=title,
        caption=(
            "Annual exit rate (continuous-time rate, per year) by firm age. US: employer firms, "
            "deaths over firms at "
            "risk by age class, pooled over 2004 to 2023, plotted at the middle of each age "
            "class, with 26 and "
            "over at 30. EU: enterprise cohorts born 2004 to 2015 followed for five years, pooled "
            "over countries "
            "and sections. The first EU interval covers about half a year, from birth to the end "
            "of the year. "
            "Sources: " + BDS + ", and " + EUROSTAT + ". Own calculations."
        ),
        alt_text=(
            f"The US exit rate falls from {us[0]:.2f} a year in the first year to {us[4]:.2f} at "
            f"age five and "
            f"{us[-1]:.2f} at 26 and over, levelling off after about 20 years. EU enterprises "
            f"leave at "
            f"{eu_all[1]:.2f} a year in their second year and {eu_all[4]:.2f} in their fifth, "
            f"employer "
            f"enterprises at {eu_emp[1]:.2f} and {eu_emp[4]:.2f}."
        ),
        source=BDS + "; " + EUROSTAT,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        series = (
            ("US employer firms", US_MIDPOINTS, us, PALETTE[0], "o", "-"),
            ("EU employer enterprises", EU_MIDPOINTS, eu_emp, PALETTE[1], "s", "--"),
            ("EU all enterprises", EU_MIDPOINTS, eu_all, PALETTE[2], "D", ":"),
        )
        for label, xs, ys, colour, marker, style in series:
            axes.plot(
                xs,
                ys,
                color=colour,
                marker=marker,
                markersize=4.5,
                linewidth=1.6,
                linestyle=style,
                label=label,
            )
        axes.annotate(
            "26+",
            (US_MIDPOINTS[-1], us[-1]),
            xytext=(0, 7),
            textcoords="offset points",
            ha="center",
            fontsize=profile.font_points - 1,
            color=TEXT_SECONDARY,
        )
        axes.set_xlabel("Firm age (years)")
        axes.set_ylabel("Exit rate per year")
        axes.set_ylim(0, None)
        axes.set_xlim(0, 32)
        axes.legend(frameon=False, loc="upper right", fontsize=profile.font_points - 1)
        chrome(axes)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.6)


def figure_identification(results: dict[str, Any], output: Path) -> None:
    implied = results["identification"]["all"]
    variances = ("0.0", "0.5", "1.0", "2.0")
    labels = {
        "0.0": "No frailty (the population rate)",
        "0.5": "Frailty variance 0.5",
        "1.0": "Frailty variance 1",
        "2.0": "Frailty variance 2",
    }
    title = "One survival curve, four stories about individual firms"
    meta = FigureMetadata(
        figure_id="same-survival-different-firm-hazards",
        title=title,
        caption=(
            "Individual exit rates that reproduce exactly the same pooled survival of EU "
            "enterprises (born 2004 to "
            "2015, all countries and sections) under gamma frailty with mean 1 and the variance "
            "shown. With no "
            "frailty the individual rate is the population rate. Each curve gives identical "
            "survival at every "
            "age. Source: " + EUROSTAT + ". Own calculations."
        ),
        alt_text=(
            "With no frailty the individual exit rate falls from "
            f"{implied['0.0'][1]:.2f} to {implied['0.0'][4]:.2f} a year between the second and "
            f"fifth year. With "
            f"frailty variance 1 it is flat at about {implied['1.0'][2]:.2f}. With variance 2 it "
            f"rises from "
            f"{implied['2.0'][1]:.2f} to {implied['2.0'][4]:.2f}. All four curves produce the "
            f"same survival."
        ),
        source=EUROSTAT,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        styles = ("-", "--", "-.", ":")
        for i, v in enumerate(variances):
            ys = implied[v]
            axes.plot(
                EU_MIDPOINTS,
                ys,
                color=PALETTE[i],
                linestyle=styles[i],
                marker="o",
                markersize=4,
                linewidth=1.6,
                label=labels[v],
            )
            axes.annotate(
                f"{ys[-1]:.2f}",
                (EU_MIDPOINTS[-1], ys[-1]),
                xytext=(5, 0),
                textcoords="offset points",
                va="center",
                fontsize=profile.font_points - 1,
                color=TEXT_SECONDARY,
            )
        axes.set_xlabel("Age of the enterprise (years, middle of each interval)")
        axes.set_ylabel("Individual exit rate per year")
        axes.set_ylim(0, None)
        axes.set_xlim(0, 4.8)
        handles, names = axes.get_legend_handles_labels()
        figure.legend(
            handles,
            names,
            frameon=False,
            loc="outside lower center",
            fontsize=profile.font_points - 1,
            ncol=2,
        )
        chrome(axes)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.68)


def figure_models(results: dict[str, Any], output: Path) -> None:
    us = results["us"]["hazard"]
    models = results["us_models"]
    order = (
        ("Gamma frailty, Weibull hazard", "Gamma frailty, Weibull", "-"),
        ("Weibull, no frailty", "Weibull, no frailty", "--"),
        ("Two types, constant hazards", "Two types, constant", "-."),
        ("Gamma frailty, constant hazard", "Gamma frailty, constant", ":"),
    )
    title = "Fitted to ages 1 to 25, the frailty models disagree beyond them"
    meta = FigureMetadata(
        figure_id="us-frailty-models-beyond-age-25",
        title=title,
        caption=(
            "US employer firms: annual exit probability by age (black dots, age classes at their "
            "middle), with four "
            "models fitted by maximum likelihood to ages 1 to 25 and drawn to age 45. The grey "
            "band marks ages "
            "not used in fitting. At 26 and over, the observed probability (black square) is set "
            "against each "
            "model's prediction for the ages present in that class each year (coloured markers). "
            "Source: " + BDS + ". Own calculations."
        ),
        alt_text=(
            f"All four models fit the decline from {pct(us[0])} at age one to {pct(us[8])} at 21 "
            f"to 25 closely. "
            f"For firms 26 and over, observed {pct(us[9])}, they predict "
            + ", ".join(
                f"{pct(models[name]['open_class_predicted'])} ({short.lower()})"
                for name, short, _ in order
            )
            + "."
        ),
        source=BDS,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        axes.axvspan(25, 46, color=GRID, alpha=0.6, linewidth=0)
        ages = list(range(1, 47))
        for i, (name, short, style) in enumerate(order):
            curve = models[name]["curve"]
            axes.plot(
                [a - 0.5 for a in ages],
                curve,
                color=PALETTE[i],
                linestyle=style,
                linewidth=1.6,
                label=short,
            )
            axes.plot(
                36 + i * 1.2,
                models[name]["open_class_predicted"],
                marker="o",
                markersize=5,
                color=PALETTE[i],
                linestyle="none",
            )
        axes.plot(
            US_MIDPOINTS[:-1],
            us[:-1],
            marker="o",
            markersize=4.5,
            color=TEXT,
            linestyle="none",
            label="Observed",
        )
        axes.plot(34.5, us[-1], marker="s", markersize=5, color=TEXT, linestyle="none")
        axes.annotate(
            "26 and over:\nobserved and predicted",
            (37.5, max(m["open_class_predicted"] for m in models.values())),
            xytext=(0, 12),
            textcoords="offset points",
            ha="center",
            fontsize=profile.font_points - 2,
            color=TEXT_SECONDARY,
        )
        axes.set_xlabel("Firm age (years)")
        axes.set_ylabel("Annual exit probability")
        axes.set_ylim(0, None)
        axes.set_xlim(0, 46)
        axes.legend(frameon=False, loc="upper right", fontsize=profile.font_points - 1)
        chrome(axes)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62)


def figure_proportionality(results: dict[str, Any], output: Path) -> None:
    panels = (
        ("eu_all_country_section", "EU: country and section", "ages 1-2", "ages 4-5"),
        ("us_states", "US: states", "ages 1-2", "ages 11 and over"),
    )
    prop = results["proportionality"]
    title = "Cluster differences shrink with age: shared frailty is not proportional"
    meta = FigureMetadata(
        figure_id="cluster-frailty-early-against-late",
        title=title,
        caption=(
            "Each point is a cluster: a country and NACE section in the EU (all enterprises) and "
            "a state in the "
            "US. Axes: the log of observed over expected exits at young and at older ages, with "
            "expected exits "
            "from the age and cohort (EU) or year (US) effects of the shared frailty model. The "
            "dashed line is "
            "the 45-degree line a proportional shared frailty implies, the solid line the "
            "least-squares fit. "
            "Clusters with at least 50 exits in both age groups. Sources: "
            + EUROSTAT
            + ", and "
            + BDS
            + ". Own calculations."
        ),
        alt_text=(
            f"In the EU, {prop['eu_all_country_section']['clusters']} clusters, the late log "
            f"ratio rises by "
            f"{prop['eu_all_country_section']['slope_late_on_early']:.2f} for each unit of the "
            f"early one "
            f"(correlation {prop['eu_all_country_section']['correlation']:.2f}). Across US states "
            f"the slope is "
            f"{prop['us_states']['slope_late_on_early']:.2f} (correlation "
            f"{prop['us_states']['correlation']:.2f}). "
            "A proportional shared frailty would put the points along a slope of 1."
        ),
        source=EUROSTAT + "; " + BDS,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes_list = figure.subplots(1, 2)
        for axes, (key, name, early, late) in zip(axes_list, panels, strict=True):
            points = prop[key]["points"]
            xs = [p["early"] for p in points]
            ys = [p["late"] for p in points]
            axes.scatter(
                xs,
                ys,
                s=9 if key.startswith("eu") else 16,
                color=PALETTE[0],
                alpha=0.55,
                linewidths=0,
            )
            low = min(min(xs), min(ys))
            high = max(max(xs), max(ys))
            axes.plot([low, high], [low, high], color=TEXT_SECONDARY, linestyle="--", linewidth=1)
            mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
            slope = prop[key]["slope_late_on_early"]
            axes.plot(
                [low, high],
                [my + slope * (low - mx), my + slope * (high - mx)],
                color=PALETTE[1],
                linewidth=1.6,
            )
            axes.set_title(
                f"{name}\nslope {slope:.2f}", loc="left", fontsize=profile.font_points, color=TEXT
            )
            axes.set_xlabel(f"Log observed / expected, {early}")
            axes.set_ylabel(f"Log observed / expected, {late}")
            axes.set_aspect("equal", adjustable="datalim")
            chrome(axes, "both")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    results = json.loads(args.results.read_text(encoding="utf-8"))
    args.output.mkdir(parents=False, exist_ok=False)
    figure_hazards(results, args.output)
    figure_identification(results, args.output)
    figure_models(results, args.output)
    figure_proportionality(results, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
