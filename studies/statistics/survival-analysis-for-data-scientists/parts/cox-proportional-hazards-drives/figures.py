"""Publication figures for Part 3, drawn from results.json only.

python figures.py --results /path/to/results.json --output /path/to/new-dir

Each figure is drawn twice by export_pair: for Medium (PNG, with title) and for
print (PDF, 117 mm wide, no title). Each drive model keeps its colour in every
figure; HGST models are drawn with solid lines and Seagate models with dashed ones.
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Sequence
from importlib import import_module
from pathlib import Path
from typing import Any, Literal

from medium_research.visualisation import (
    FigureMetadata,
    FigureProfile,
    export_pair,
    house_axes,
    house_figure,
    house_title,
)

GridAxis = Literal["x", "y", "both", "none"]

TEXT = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e6e6e6"
COLOURS = {
    "HGST HUH721212ALN604": "#257de0",
    "HGST HUH721212ALE604": "#f47230",
    "HGST HUH721212ALE600": "#00b894",
    "ST12000NM0007": "#f2a600",
    "ST12000NM0008": "#ee7fac",
    "ST12000NM001G": "#008a17",
}
SHORT = {
    "HGST HUH721212ALN604": "HGST ALN604",
    "HGST HUH721212ALE604": "HGST ALE604",
    "HGST HUH721212ALE600": "HGST ALE600",
    "ST12000NM0007": "Seagate NM0007",
    "ST12000NM0008": "Seagate NM0008",
    "ST12000NM001G": "Seagate NM001G",
}
SOURCE = (
    "Source: Backblaze Drive Stats, April 2013 to June 2026 (cite Backblaze; the data may not "
    "be sold), reduced to one row per drive. Own calculations."
)


def style(model: str) -> str:
    return "-" if model.startswith("HGST") else "--"






def chrome(axes: Any, grid_axis: GridAxis = "y") -> None:
    """Recessive axes: light grid on one axis, no top or right spine."""
    house_axes(axes, grid_axis)


def band_label(band: Sequence[float]) -> str:
    lo, hi = band
    return f"{lo}+" if hi > 8 else f"{lo}-{hi}"


def log_ticks(axes: Any, values: Sequence[float]) -> None:
    ticker = import_module("matplotlib.ticker")
    axes.yaxis.set_major_locator(ticker.FixedLocator(list(values)))
    axes.yaxis.set_major_formatter(ticker.FixedFormatter([f"{v:g}" for v in values]))
    axes.yaxis.set_minor_locator(ticker.NullLocator())


def figure_survival(results: dict[str, Any], output: Path) -> None:
    models = results["by_model"]
    title = "Share of 12 TB drives without a failure, by power-on age"
    meta = FigureMetadata(
        figure_id="survival-by-model",
        title=title,
        caption=(
            "Kaplan-Meier estimate, with delayed entry, of the share of drives without a "
            "failure by power-on age for six 12 TB drive models in Backblaze's data centres, "
            "2017 to 2026. Drives retired or still running are censored. Each curve stops where "
            "fewer than 100 drives remain at risk. HGST models solid, Seagate models dashed. "
            + SOURCE
        ),
        alt_text=(
            "Six falling curves from 100% at age zero. The Seagate ST12000NM0007 falls fastest, "
            f"to {100 * models['ST12000NM0007']['survival']['5']['s']:.0f}% at five years. The "
            "HGST HUH721212ALN604 stays close to the best curves for four years and then falls "
            f"steeply, to {100 * models['HGST HUH721212ALN604']['survival']['6']['s']:.0f}% at six."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure, axes = house_figure(profile)
        for model in results["models"]:
            grid = models[model]["grid"]
            axes.plot(
                [g[0] for g in grid],
                [100 * g[1] for g in grid],
                color=COLOURS[model],
                linestyle=style(model),
                linewidth=1.6,
                label=SHORT[model],
            )
        axes.set_xlim(0, 8)
        axes.set_ylim(70, 100.5)
        axes.set_xlabel("Power-on age (years)")
        axes.set_ylabel("Without a failure (%)")
        axes.legend(
            frameon=False,
            loc="lower left",
            ncols=2,
            order="F",
            fontsize=profile.font_points - 1,
        )
        chrome(axes, "both")
        return house_title(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.6, backend="ultraplot")


def figure_hazard(results: dict[str, Any], output: Path) -> None:
    models = results["by_model"]
    bands = results["bands"]
    title = "Failures per 1,000 drive-years by age: the curves cross"
    meta = FigureMetadata(
        figure_id="hazard-by-age",
        title=title,
        caption=(
            "Failures per 1,000 drive-years by power-on age band for six 12 TB drive models, "
            "with 95% intervals on a logarithmic axis, HGST on the left and Seagate on the "
            "right. Bands with no failures are not drawn. " + SOURCE
        ),
        alt_text=(
            "Two panels of rates by age band. HGST HUH721212ALN604 has about 5 to 6 failures "
            "per 1,000 drive-years for the first three years and 40 to 58 from year four. "
            "Seagate ST12000NM0007 is the highest in the first three years. ST12000NM001G stays "
            "between about 5 and 14 throughout."
        ),
        source=SOURCE,
        data_kind="empirical",
    )
    labels = [band_label(b) for b in bands]

    def draw(profile: FigureProfile) -> Any:
        figure, panels = house_figure(profile, 1, 2, sharey=True)
        # Scales first: UltraPlot resets a shared axis's ticks whenever its scale is set.
        for axes in panels:
            axes.set_yscale("log")
        for axes, vendor, offset_models in (
            (panels[0], "HGST", [m for m in results["models"] if m.startswith("HGST")]),
            (panels[1], "Seagate", [m for m in results["models"] if m.startswith("ST")]),
        ):
            for i, model in enumerate(offset_models):
                offset = (i - 1) * 0.22
                rows = [(j, r) for j, r in enumerate(models[model]["rates"]) if r["events"] > 0]
                axes.errorbar(
                    [j + offset for j, _ in rows],
                    [r["rate"] for _, r in rows],
                    yerr=[
                        [r["rate"] - r["low"] for _, r in rows],
                        [r["high"] - r["rate"] for _, r in rows],
                    ],
                    fmt="o",
                    linestyle=style(model),
                    linewidth=1,
                    color=COLOURS[model],
                    elinewidth=0.9,
                    capsize=1.5,
                    markersize=3.5,
                    label=SHORT[model],
                )
            log_ticks(axes, (2, 5, 10, 20, 50, 100))
            axes.set_xticks(range(len(labels)), labels)
            axes.set_xlabel("Power-on age (years)")
            axes.set_title(vendor, color=TEXT, fontsize=profile.font_points + 1, loc="left")
            axes.legend(frameon=False, loc="upper left", fontsize=profile.font_points - 1, ncols=1)
            chrome(axes, "y")
        panels[0].set_ylabel("Failures per 1,000 drive-years")
        return house_title(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62, backend="ultraplot")


def figure_log_log(results: dict[str, Any], output: Path) -> None:
    models = results["by_model"]
    title = "Log-minus-log survival: parallel under proportional hazards, crossing here"
    meta = FigureMetadata(
        figure_id="log-minus-log",
        title=title,
        caption=(
            "The logarithm of minus the logarithm of the Kaplan-Meier estimate for each model "
            "against power-on age on a logarithmic axis, from three months until fewer than 100 "
            "drives remain at risk. Under proportional hazards the curves are parallel, a "
            "constant vertical distance apart. " + SOURCE
        ),
        alt_text=(
            "Six rising curves. The HGST HUH721212ALN604 curve starts among the lowest and "
            "rises faster than the others after about three years, crossing the HGST ALE604 "
            "and the Seagate NM0008 and NM001G curves."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure, axes = house_figure(profile)
        for model in results["models"]:
            points = [
                (age, math.log(-math.log(s)))
                for age, s in models[model]["grid"]
                if age >= 0.25 and 0 < s < 1
            ]
            axes.plot(
                [p[0] for p in points],
                [p[1] for p in points],
                color=COLOURS[model],
                linestyle=style(model),
                linewidth=1.6,
                label=SHORT[model],
            )
        axes.set_xscale("log")
        ticker = import_module("matplotlib.ticker")
        axes.xaxis.set_major_locator(ticker.FixedLocator([0.25, 0.5, 1, 2, 4, 8]))
        axes.xaxis.set_major_formatter(ticker.FixedFormatter(["0.25", "0.5", "1", "2", "4", "8"]))
        axes.xaxis.set_minor_locator(ticker.NullLocator())
        axes.set_xlabel("Power-on age (years, log scale)")
        axes.set_ylabel("log(-log S)")
        axes.legend(
            frameon=False,
            loc="upper left",
            ncols=2,
            order="F",
            fontsize=profile.font_points - 1,
        )
        chrome(axes, "both")
        return house_title(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.6, backend="ultraplot")


def figure_ratio_by_age(results: dict[str, Any], output: Path) -> None:
    reference = results["reference"]
    contrasts = [m for m in results["models"] if m != reference]
    overall = {t["term"]: t for t in results["cox"]["terms"]}
    schoenfeld = results["schoenfeld_by_band"]
    title = f"Hazard ratio against the {SHORT[reference]} by age, and the one number Cox reports"
    meta = FigureMetadata(
        figure_id="hazard-ratio-by-age",
        title=title,
        caption=(
            "Hazard ratios of five 12 TB models against the HGST HUH721212ALN604 from Cox "
            "models fitted within each power-on age band (dots, 95% intervals), the mean "
            "scaled Schoenfeld residual in the band (open circles), and the single hazard "
            "ratio of the proportional hazards model fitted to all ages (dashed line). "
            "Logarithmic axis. Bands where a model has fewer than five failures are left out. "
            + SOURCE
        ),
        alt_text=(
            "Five small panels. In each, the band ratios move with age instead of staying on "
            "the dashed line. For the Seagate ST12000NM001G they rise above 1 in years 1 to 3 "
            f"and fall to about 0.3 after year 4, against a single ratio of "
            f"{overall['ST12000NM001G']['hr']:.2f}."
        ),
        source=SOURCE,
        data_kind="empirical",
    )
    centres = [(lo + min(hi, 7)) / 2 for lo, hi in results["bands"]]

    def draw(profile: FigureProfile) -> Any:
        figure, grid = house_figure(profile, 2, 3, sharex=True, sharey=True)
        cells = [grid[0, 0], grid[0, 1], grid[0, 2], grid[1, 0], grid[1, 1]]
        # Scales first: UltraPlot resets a shared axis's ticks whenever its scale is set.
        for axes in cells:
            axes.set_yscale("log")
        for axes, model in zip(cells, contrasts, strict=True):
            index = contrasts.index(model)
            points = []
            for band, centre in zip(results["band_fits"], centres, strict=True):
                term = next((t for t in band["terms"] if t["term"] == model), None)
                if term is not None:
                    points.append((centre, term))
            axes.axhline(1, color=TEXT_SECONDARY, linewidth=0.7)
            axes.axhline(overall[model]["hr"], color=COLOURS[model], linewidth=1, linestyle="--")
            axes.errorbar(
                [c for c, _ in points],
                [t["hr"] for _, t in points],
                yerr=[
                    [t["hr"] - t["hr_low"] for _, t in points],
                    [t["hr_high"] - t["hr"] for _, t in points],
                ],
                fmt="o",
                color=COLOURS[model],
                elinewidth=0.9,
                capsize=1.5,
                markersize=3.5,
            )
            residual = [
                (c, math.exp(s["mean"][index]))
                for s, c in zip(schoenfeld, centres, strict=True)
                if s["mean"][index] is not None
            ]
            axes.plot(
                [c for c, _ in residual],
                [v for _, v in residual],
                "o",
                markerfacecolor="none",
                markeredgecolor=TEXT_SECONDARY,
                markersize=3.5,
                markeredgewidth=0.7,
            )
            log_ticks(axes, (0.1, 0.3, 1, 3))
            axes.set_ylim(0.08, 9)
            axes.set_title(SHORT[model], color=TEXT, fontsize=profile.font_points, loc="left")
            chrome(axes, "y")
        key = grid[1, 2]
        key.axis("off")
        key.text(
            0.02,
            0.95,
            "dot: Cox fitted\n  within the band\n"
            "open circle: mean scaled\n  Schoenfeld residual\n"
            "dashed: one hazard ratio\n  for all ages\n"
            f"reference: {SHORT[reference]}",
            transform=key.transAxes,
            va="top",
            fontsize=profile.font_points - 1,
            color=TEXT_SECONDARY,
        )
        cells[0].set_xticks([2, 4, 6])
        for axes in (grid[0, 0], grid[0, 1]):
            axes.xaxis.set_tick_params(labelbottom=False)
        for axes in (grid[1, 0], grid[1, 1], grid[0, 2]):
            axes.set_xlabel("Power-on age (years)")
            axes.xaxis.set_tick_params(labelbottom=True)
        for axes in (grid[0, 0], grid[1, 0]):
            axes.set_ylabel("Hazard ratio")
        return house_title(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.78, backend="ultraplot")


def figure_follow_up(results: dict[str, Any], output: Path) -> None:
    reference = results["reference"]
    contrasts = [m for m in results["models"] if m != reference]
    cuts = results["cut_fits"]
    title = "The same Cox model, stopped at different ages: the hazard ratio follows the stop"
    last = {t["term"]: t["hr"] for t in cuts[-1]["terms"]}
    meta = FigureMetadata(
        figure_id="hazard-ratio-by-follow-up",
        title=title,
        caption=(
            "Hazard ratios against the HGST HUH721212ALN604 from the proportional hazards Cox "
            "model when follow-up is stopped at a power-on age of 1 to 7 years, and with all "
            "follow-up (up to 8.8 years, right). Logarithmic axis. " + SOURCE
        ),
        alt_text=(
            "Five lines across the stopping age. Most rise to a peak at three to four years and "
            "fall after that. The Seagate ST12000NM001G is above 1 when follow-up stops at two "
            f"to four years and ends at {last['ST12000NM001G']:.2f} with all follow-up."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure, axes = house_figure(profile)
        xs = [c["cut_years"] for c in cuts]
        for model in contrasts:
            values = [next(t["hr"] for t in c["terms"] if t["term"] == model) for c in cuts]
            axes.plot(
                xs,
                values,
                marker="o",
                markersize=3.5,
                color=COLOURS[model],
                linestyle=style(model),
                linewidth=1.4,
                label=SHORT[model],
            )
        axes.axhline(1, color=TEXT_SECONDARY, linewidth=0.7)
        axes.set_yscale("log")
        log_ticks(axes, (0.25, 0.5, 1, 2, 4))
        axes.set_xticks(xs, [str(x) if x < 9 else "all" for x in xs])
        axes.set_xlabel("Follow-up stopped at power-on age (years)")
        axes.set_ylabel(f"Hazard ratio against {SHORT[reference]}")
        axes.legend(
            frameon=False,
            loc="lower left",
            ncols=2,
            order="F",
            fontsize=profile.font_points - 1,
        )
        chrome(axes, "y")
        return house_title(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.6, backend="ultraplot")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    results = json.loads(args.results.read_text(encoding="utf-8"))
    args.output.mkdir(parents=False, exist_ok=False)
    figure_survival(results, args.output)
    figure_hazard(results, args.output)
    figure_log_log(results, args.output)
    figure_ratio_by_age(results, args.output)
    figure_follow_up(results, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
