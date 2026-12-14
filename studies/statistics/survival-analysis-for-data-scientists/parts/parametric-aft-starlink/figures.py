"""Publication figures for Part 5, drawn from results.json only.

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
FAMILIES = ("exponential", "weibull", "gompertz", "lognormal", "loglogistic", "gengamma")
FAMILY_LABELS = {
    "exponential": "Exponential",
    "weibull": "Weibull",
    "gompertz": "Gompertz",
    "lognormal": "Log-normal",
    "loglogistic": "Log-logistic",
    "gengamma": "Generalised gamma",
}
FAMILY_COLOURS = dict(zip(FAMILIES, PALETTE, strict=True))
GENERATIONS = ("v1.0", "v1.5", "V2M", "V2MD", "V2MO")
GENERATION_LABELS = {name: name for name in GENERATIONS}
YEAR = 365.25
SOURCE = (
    "Source: GCAT, J. McDowell, planet4589.org/space/gcat (CC BY 4.0), release 1.8.9, "
    "data update of 13 December 2026. Own calculations."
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


MIN_AT_RISK = 50


def steps(curve: Sequence[Sequence[float]]) -> tuple[list[float], list[float]]:
    """Step coordinates in years and percent reentered for a Kaplan-Meier curve,
    stopped where fewer than MIN_AT_RISK satellites remain at risk."""
    xs, ys = [0.0], [0.0]
    for day, survival, at_risk in curve:
        if at_risk < MIN_AT_RISK:
            break
        xs.append(day / YEAR)
        ys.append(100 * (1 - survival))
    return xs, ys


def figure_generations(results: dict[str, Any], output: Path) -> None:
    fleet = results["fleet"]["by_generation"]
    v1 = fleet["v1.0"]["share_reentered_by_year"]
    title = "Starlink satellites reentered, by version and years since launch"
    meta = FigureMetadata(
        figure_id="reentered-by-version",
        title=title,
        caption=(
            "Kaplan-Meier estimate of the share of Starlink satellites that had reentered, by "
            "satellite version and years since launch, without the 60 v0.9 satellites of the "
            "first launch. Satellites launched from November 2019 to "
            "June 2026, followed to 13 December 2026. Each curve stops where fewer than 50 "
            "satellites of its version remain in orbit and under follow-up. " + SOURCE
        ),
        alt_text=(
            "Six rising step curves. The first-generation v1.0 curve stays low for three years, "
            f"reaching {100 * v1['3']:.0f}%, then climbs steeply to {100 * v1['5']:.0f}% at five "
            f"years and {100 * v1['6']:.0f}% at six. The later versions are lower than v1.0 at "
            "almost every age they have reached so far."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        for name, colour in zip(GENERATIONS, PALETTE[: len(GENERATIONS)], strict=True):
            data = fleet[name]
            xs, ys = steps(data["km_curve"])
            axes.step(
                xs,
                ys,
                where="post",
                color=colour,
                linewidth=1.6,
                label=f"{GENERATION_LABELS[name]} ({data['satellites']:,})",
            )
        axes.set_xlim(0, 7.2)
        axes.set_ylim(0, 102)
        axes.set_xlabel("Years since launch")
        axes.set_ylabel("Reentered (%)")
        axes.legend(
            frameon=False,
            loc="upper left",
            fontsize=profile.font_points - 1,
            title="Version (satellites)",
            title_fontsize=profile.font_points - 1,
        )
        chrome(axes)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62)


def figure_hazard(results: dict[str, Any], output: Path) -> None:
    backtest = results["backtest"]
    table = backtest["life_table"]
    run = next(r for r in backtest["runs"] if r["cutoff"] == "2022-12-31")
    seen = run["max_follow_up_days"] / YEAR
    grid = [d / YEAR for d in range(15, 2557, 15)]
    shown = ("weibull", "loglogistic", "gompertz")
    title = "Starlink v1.0: reentry rate by age, and what the 2022 fits expected"
    meta = FigureMetadata(
        figure_id="hazard-by-age",
        title=title,
        caption=(
            "Bars: reentries per 1,000 satellite-years of the 1,665 v1.0 Starlink satellites, by "
            "half-year of age, from all follow-up to 13 December 2026. Lines: hazards of three "
            "parametric models fitted to the reentries known on 31 December 2022, when the "
            f"oldest satellite was {seen:.1f} years old (dotted line). Logarithmic rate axis. "
            + SOURCE
        ),
        alt_text=(
            f"Bars stay between about {min(r['rate_per_1000'] for r in table[:6]):.0f} and "
            f"{max(r['rate_per_1000'] for r in table[:6]):.0f} per 1,000 satellite-years for the "
            f"first three years, then rise to {table[7]['rate_per_1000']:.0f} at 3.5 to 4 years "
            f"and over {table[11]['rate_per_1000']:.0f} at 5.5 to 6. The three model lines "
            "fitted at the end of 2022 stay flat or fall slowly, far below the later bars."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        axes.bar(
            [r["from_years"] for r in table],
            [r["rate_per_1000"] for r in table],
            width=0.5,
            align="edge",
            color="#d9d9d9",
            edgecolor="white",
            linewidth=1.0,
            label="Observed, all follow-up",
        )
        for family in shown:
            axes.plot(
                grid,
                run["hazard_per_1000"][family],
                color=FAMILY_COLOURS[family],
                linewidth=1.8,
                label=f"{FAMILY_LABELS[family]}, fitted end 2022",
            )
        axes.axvline(seen, color=TEXT_SECONDARY, linewidth=0.9, linestyle=":")
        axes.annotate(
            "data end 2022",
            (seen, 11),
            xytext=(-4, 0),
            textcoords="offset points",
            ha="right",
            va="center",
            fontsize=profile.font_points - 1,
            color=TEXT_SECONDARY,
        )
        axes.set_yscale("log")
        axes.set_ylim(8, 2500)
        axes.set_xlim(0, 7)
        axes.set_xlabel("Age (years since launch)")
        axes.set_ylabel("Reentries per 1,000 satellite-years")
        axes.legend(frameon=False, loc="upper left", fontsize=profile.font_points - 1)
        chrome(axes)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62)


def figure_extrapolation(results: dict[str, Any], output: Path) -> None:
    backtest = results["backtest"]
    run = next(r for r in backtest["runs"] if r["cutoff"] == "2022-12-31")
    seen = run["max_follow_up_days"] / YEAR
    days = list(range(15, 3653, 15))
    observed_5y = backtest["observed"]["5y"]["share"]
    preds = run["families"]
    title = "Six models fitted to the end of 2022, extrapolated, against what happened"
    meta = FigureMetadata(
        figure_id="extrapolated-from-2022",
        title=title,
        caption=(
            "Share of the 1,665 v1.0 Starlink satellites reentered by years since launch. "
            "Coloured lines: six parametric models fitted to the reentries known on 31 December "
            "2022, extrapolated to ten years. Black steps: Kaplan-Meier estimate from all "
            "follow-up to 13 December 2026, stopped where fewer than 50 satellites remain at "
            "risk. Grey area: ages beyond the oldest satellite at the "
            "end of 2022. " + SOURCE
        ),
        alt_text=(
            "Six coloured curves that agree closely up to three years, then rise slowly and "
            "fan out, reaching between "
            f"{100 * min(p['predicted']['5y']['share'] for p in preds.values()):.0f}% and "
            f"{100 * max(p['predicted']['5y']['share'] for p in preds.values()):.0f}% at five "
            f"years. The observed curve climbs past them after three years, to "
            f"{100 * observed_5y:.0f}% at five years."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        axes.axvspan(seen, 10, color="#f2f2f2", linewidth=0)
        for family in FAMILIES:
            axes.plot(
                [d / YEAR for d in days],
                [100 * (1 - s) for s in run["survival_curves"][family]],
                color=FAMILY_COLOURS[family],
                linewidth=1.5,
                label=FAMILY_LABELS[family],
            )
        xs, ys = steps(backtest["km_curve"])
        axes.step(xs, ys, where="post", color=TEXT, linewidth=1.8, label="Observed to Dec 2026")
        axes.annotate(
            "beyond the 2022 data",
            (9.9, 96),
            ha="right",
            fontsize=profile.font_points - 1,
            color=TEXT_SECONDARY,
            va="top",
        )
        axes.set_xlim(0, 10)
        axes.set_ylim(0, 100)
        axes.set_xlabel("Years since launch")
        axes.set_ylabel("Reentered (%)")
        axes.legend(frameon=False, loc="upper left", fontsize=profile.font_points - 1)
        chrome(axes)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62)


def figure_predictions(results: dict[str, Any], output: Path) -> None:
    backtest = results["backtest"]
    observed = backtest["observed"]["5y"]["share"]
    runs = backtest["runs"]
    labels = ["End 2021", "End 2022", "End 2023", "End 2024", "Dec 2026\n(in sample)"]
    title = "Share of v1.0 satellites reentered by five years, as predicted at each date"
    meta = FigureMetadata(
        figure_id="five-year-share-by-cutoff",
        title=title,
        caption=(
            "Share of the 1,665 v1.0 Starlink satellites reentered within five years of "
            "launch, as predicted by six parametric models fitted to the reentries known at "
            "each date, with 95% intervals from the normal approximation to the estimates "
            "(not shown where that approximation fails). Horizontal line: the observed share. "
            "At the last date every satellite has been followed for more than five years. " + SOURCE
        ),
        alt_text=(
            f"Dots for six models at five dates against a line at {100 * observed:.0f}%. At "
            "the end of 2022 and 2023 every model predicts about 20 to 27%, with intervals that "
            "stop well below the line. At the end of 2021 the models spread from about 20% to "
            "99%. At the end of 2024 they are between 27% and 34%."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        offsets = [(-2.5 + i) * 0.11 for i in range(len(FAMILIES))]
        for i, run in enumerate(runs):
            for family, offset in zip(FAMILIES, offsets, strict=True):
                pred = run["families"][family]["predicted"]["5y"]
                x = i + offset
                if pred["low"] is not None:
                    axes.plot(
                        [x, x],
                        [100 * pred["low"], 100 * pred["high"]],
                        color=FAMILY_COLOURS[family],
                        linewidth=1.2,
                    )
                axes.plot(
                    x,
                    100 * pred["share"],
                    "o",
                    color=FAMILY_COLOURS[family],
                    markersize=5,
                    markeredgecolor="white",
                    markeredgewidth=0.8,
                    label=FAMILY_LABELS[family] if i == 0 else None,
                )
        axes.axhline(100 * observed, color=TEXT, linewidth=1.2)
        axes.annotate(
            f"observed {100 * observed:.1f}%",
            (1.5, 100 * observed),
            xytext=(0, 4),
            textcoords="offset points",
            ha="center",
            fontsize=profile.font_points - 1,
            color=TEXT,
        )
        axes.set_xticks(range(len(runs)), labels)
        axes.set_xlim(-0.5, len(runs) - 0.5)
        axes.set_ylim(0, 102)
        axes.set_xlabel("Date of the data used for the fit")
        axes.set_ylabel("Reentered within five years (%)")
        axes.legend(frameon=False, loc="upper right", fontsize=profile.font_points - 1, ncols=2)
        chrome(axes)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62)


def figure_time_ratios(results: dict[str, Any], output: Path) -> None:
    aft = results["aft"]
    families = ("weibull", "loglogistic", "lognormal", "gengamma")
    quantiles = ("0.02", "0.04", "0.06", "0.08")
    comparisons = (("v1.5", "v1.5 against v1.0"), ("V2M", "V2M against v1.0"))
    title = "Time ratios between Starlink versions: AFT models and observed quantiles"
    meta = FigureMetadata(
        figure_id="aft-time-ratios",
        title=title,
        caption=(
            "How many times longer a later Starlink version takes than v1.0 to reach the same "
            "share reentered. Upper rows of each panel: the time ratio of four accelerated "
            "failure time models fitted to v1.0, v1.5 and V2M satellites together, with "
            "95% intervals where the estimates allow one. Lower rows: the ratio of the observed "
            "Kaplan-Meier times to 2%, 4%, 6% and 8% reentered. An AFT model assumes one ratio "
            "at every quantile. Logarithmic axis. " + SOURCE
        ),
        alt_text=(
            "Two panels. For v1.5 against v1.0, the Weibull, log-logistic and generalised gamma "
            "models put the time ratio near 1.9 and the log-normal near 2.7, while the observed "
            "ratios fall from about 2.2 to 1.6 across the quantiles. For V2M against v1.0, "
            "the models give 1.6 to 2.4, and the observed ratios run from 0.9 at 2% to about "
            "1.5 at higher quantiles."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        panels = figure.subplots(1, 2, sharey=True)
        rows = [FAMILY_LABELS[f] for f in families] + [
            f"Observed, {int(100 * float(q))}% reentered" for q in quantiles
        ]
        ys = list(range(len(rows) - 1, -1, -1))
        for axes, (name, heading) in zip(panels, comparisons, strict=True):
            for y, family in zip(ys[: len(families)], families, strict=True):
                ratio = aft["models"][family]["time_ratios"][name]
                colour = FAMILY_COLOURS[family]
                if ratio["low"] is not None:
                    axes.plot([ratio["low"], ratio["high"]], [y, y], color=colour, linewidth=1.4)
                axes.plot(ratio["time_ratio"], y, "o", color=colour, markersize=5)
            for y, q in zip(ys[len(families) :], quantiles, strict=True):
                value = aft["km_quantile_ratios"][name][q]
                if value is not None:
                    axes.plot(value, y, "D", color=TEXT, markersize=4.5)
            axes.axvline(1, color=TEXT_SECONDARY, linewidth=0.8)
            axes.set_xscale("log")
            axes.set_xlim(0.7, 3.4)
            ticker = import_module("matplotlib.ticker")
            ticks = (0.8, 1, 1.5, 2, 3)
            axes.xaxis.set_major_locator(ticker.FixedLocator(list(ticks)))
            axes.xaxis.set_major_formatter(ticker.FixedFormatter([str(t) for t in ticks]))
            axes.xaxis.set_minor_locator(ticker.NullLocator())
            axes.set_title(heading, color=TEXT, fontsize=profile.font_points + 1, loc="left")
            axes.set_xlabel("Time ratio (log scale)")
            chrome(axes, "x")
        panels[0].set_yticks(ys, rows)
        panels[0].set_ylim(-0.7, len(rows) - 0.3)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    results = json.loads(args.results.read_text(encoding="utf-8"))
    args.output.mkdir(parents=False, exist_ok=False)
    figure_generations(results, args.output)
    figure_hazard(results, args.output)
    figure_extrapolation(results, args.output)
    figure_predictions(results, args.output)
    figure_time_ratios(results, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
