"""Publication figures, drawn from the analysis outputs only.

    python figures.py --results /path/to/run-dir --output /path/to/new-dir

Each figure is exported for Medium (PNG) and print (PDF) and flattened to ``<id>.png``,
``<id>.pdf`` and ``<id>.json`` in the output directory. The scatter of the hidden-extrapolation
panel regenerates the first simulated sample with the analysis seed.
"""

from __future__ import annotations

import argparse
import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from medium_research.visualisation import (
    HOUSE_PALETTE,
    HOUSE_TEXT_SECONDARY,
    FigureMetadata,
    FigureProfile,
    export_pair,
    house_axes,
    house_figure,
    house_title,
)

SEED = 20270102
BLUE, ORANGE, GREEN, YELLOW, PINK, DARK_GREEN = HOUSE_PALETTE
GREY = "#b5b5b5"
BLACK = "#191919"
COLOURS = {
    "simple": BLUE,
    "degree_days": BLUE,
    "gompertz": BLUE,
    "boosting": ORANGE,
    "forest": GREEN,
    "network": YELLOW,
    "hybrid": PINK,
    "linear_temp": "#7a7a7a",
}
LABELS = {
    "simple": "Linear",
    "degree_days": "Degree days",
    "gompertz": "Gompertz (Poisson GLM)",
    "boosting": "Gradient boosting",
    "forest": "Random forest",
    "network": "ReLU network",
    "hybrid": "Hybrid (boosting on residuals)",
    "linear_temp": "Linear in temperature",
    "gate": "Leverage gate",
}
OWN = "Own calculations."
STATE_NAMES = {"ID": "Idaho", "FL": "Florida", "AZ": "Arizona", "MT": "Montana", "UT": "Utah"}
ORDER = [
    "A1 inside",
    "A1 outside, d = 0.2",
    "B1 inside",
    "B2 hot tail",
    "B2 cold tail",
    "B3 one branch",
    "B4 time",
    "C1 inside",
    "C2 ages 65+",
    "D levels",
]


def publish(
    output: Path, meta: FigureMetadata, draw: Callable[[FigureProfile], Any], ratio: float
) -> None:
    folder = export_pair(output, meta, draw, height_ratio=ratio, backend="ultraplot")
    shutil.move(folder / "medium.png", output / f"{meta.figure_id}.png")
    shutil.move(folder / "print.pdf", output / f"{meta.figure_id}.pdf")
    shutil.move(folder / "figure.json", output / f"{meta.figure_id}.json")
    folder.rmdir()


def figure_fits(run: Path, output: Path) -> None:
    data = json.loads((run / "illustration.json").read_text(encoding="utf-8"))
    title = "Four models fitted on [0, 1] and asked about [1, 1.5]"
    meta = FigureMetadata(
        figure_id="one-dimensional-fits",
        title=title,
        caption=(
            "One simulated sample of 400 points from y = x + 0.2 sin(2\u03c0x) plus noise, 200 "
            "shown. "
            "The shaded area is outside the training range. " + OWN
        ),
        alt_text=(
            "Scatter of noisy points between 0 and 1 around a wavy rising curve. Beyond 1, the "
            "curve keeps "
            "rising. The boosting and forest lines go flat at about 1. The straight line keeps "
            "rising but sits "
            "below the curve. The network line keeps rising, close to the curve at first."
        ),
        source=OWN,
        data_kind="synthetic",
    )

    def draw(profile: FigureProfile) -> Any:
        figure, ax = house_figure(profile)
        ax.axvspan(1.0, 1.5, color="#f2f2f2", zorder=0)
        ax.scatter(data["x_train"], data["y_train"], s=6, color=GREY, zorder=1)
        ax.plot(
            data["grid"],
            data["truth"],
            color=BLACK,
            linestyle="--",
            linewidth=1.2,
            label="True function",
        )
        for name in ("simple", "boosting", "forest", "network"):
            ax.plot(
                data["grid"], data[name], color=COLOURS[name], linewidth=1.6, label=LABELS[name]
            )
        ax.set_xlabel("x")
        ax.set_ylabel("y")
        ax.text(
            1.02,
            ax.get_ylim()[0] + 0.05,
            "outside the training range",
            color=HOUSE_TEXT_SECONDARY,
            fontsize="small",
            va="bottom",
        )
        ax.legend(loc="ul", ncols=1)
        house_axes(ax, "y")
        return house_title(figure, profile, title)

    publish(output, meta, draw, 0.62)


def figure_crossover(results: dict[str, Any], output: Path) -> None:
    rows = results["part_a_simulation"]["crossover"]
    amplitudes = sorted({r["amplitude"] for r in rows})
    bands = ["inside", "0.0", "0.1", "0.2", "0.3", "0.4"]
    labels = ["inside\n[0, 1]", "[1, 1.1]", "[1.1, 1.2]", "[1.2, 1.3]", "[1.3, 1.4]", "[1.4, 1.5]"]
    value = np.array(
        [
            [
                next(r for r in rows if r["amplitude"] == a and r["band"] == b)[
                    "log2_ratio_boosting_to_simple"
                ]
                for b in bands
            ]
            for a in amplitudes
        ]
    )
    hybrid = np.array(
        [
            [
                (lambda r: r["rmse_hybrid"] / min(r["rmse_simple"], r["rmse_boosting"]))(
                    next(r for r in rows if r["amplitude"] == a and r["band"] == b)
                )
                for b in bands
            ]
            for a in amplitudes
        ]
    )
    title = "Where the straight line beats gradient boosting, and by how much"
    meta = FigureMetadata(
        figure_id="crossover-map",
        title=title,
        caption=(
            "Left: log2 of the ratio of boosting's error to the linear model's (root mean squared "
            "error "
            "against the true function, mean of 100 simulations). Blue cells: the linear model is "
            "more "
            "accurate. Red: boosting is. Right: the hybrid's error over the better of the two; "
            "white cells are "
            "1 or more. " + OWN
        ),
        alt_text=(
            "Two heat maps with the amplitude of the wiggle on the vertical axis and the test band "
            "on the "
            "horizontal axis. On the left, the first column is red for wiggles of 0.1 and more, "
            "and the "
            "outside columns are deep blue for small wiggles and fade further up. On the right, "
            "most cells "
            "are below 1."
        ),
        source=OWN,
        data_kind="synthetic",
    )

    def draw(profile: FigureProfile) -> Any:
        figure, axes = house_figure(profile, 1, 2, sharey=True, wratios=(1, 1))
        limit = float(np.max(np.abs(value)))
        for ax, matrix, cmap, vmin, vmax, fmt in (
            (axes[0], value, "RdBu", -limit, limit, "{:+.1f}"),
            (axes[1], hybrid, "Blues_r", 0.3, 1.0, "{:.2f}"),
        ):
            ax.imshow(matrix, cmap=cmap, vmin=vmin, vmax=vmax, aspect="auto", origin="lower")
            for i in range(matrix.shape[0]):
                for j in range(matrix.shape[1]):
                    ax.text(
                        j,
                        i,
                        fmt.format(matrix[i, j]),
                        ha="center",
                        va="center",
                        fontsize="x-small",
                        color=BLACK,
                    )
            ax.set_xticks(range(len(bands)))
            ax.set_xticklabels(labels, fontsize="x-small")
            ax.set_yticks(range(len(amplitudes)))
            ax.set_yticklabels([f"{a:g}" for a in amplitudes])
            ax.grid(False)
        axes[0].set_ylabel("Amplitude a of the wiggle")
        axes[0].set_xlabel("Test band of x")
        axes[1].set_xlabel("Test band of x")
        axes[0].set_title("log2 (boosting error / linear error)", fontsize="small", loc="left")
        axes[1].set_title("hybrid error / better of the two", fontsize="small", loc="left")
        return house_title(figure, profile, title)

    publish(output, meta, draw, 0.55)


def figure_bend_hidden(results: dict[str, Any], output: Path) -> None:
    sim = results["part_a_simulation"]
    bend = sim["bend"]
    hidden = sim["hidden_extrapolation"]
    rng = np.random.default_rng([SEED, 0, 303])
    cov = np.array([[1.0, 0.9], [0.9, 1.0]])
    x = rng.multivariate_normal([0.0, 0.0], cov, 400)
    title = "Extrapolation goes wrong two ways: the slope changes, or the test point hides"
    meta = FigureMetadata(
        figure_id="bend-and-hidden",
        title=title,
        caption=(
            "Left: error on [1, 1.5] when the slope beyond the training range is the one on the "
            "axis; inside "
            "the range it is 1. Right: 400 training points with correlation 0.9 and the two test "
            "locations, "
            f"inside both marginal ranges. A per-feature range check flagged "
            f"{hidden['share_flagged_by_range_check']:.0%} "
            f"of the test points, leverage {hidden['share_flagged_by_leverage']:.0%}. Mean of 100 "
            f"simulations. " + OWN
        ),
        alt_text=(
            "Left: three lines against the slope beyond the range, from 1 to minus 1. The linear "
            "model's error "
            "rises as the slope falls, boosting's falls to a minimum at zero, and they cross near "
            "0.5. Right: an "
            "elongated cloud of points along the diagonal and two orange crosses off the cloud, at "
            "1.5, -1.5 and "
            "-1.5, 1.5."
        ),
        source=OWN,
        data_kind="synthetic",
    )

    def draw(profile: FigureProfile) -> Any:
        figure, axes = house_figure(profile, 1, 2, wratios=(1.15, 1))
        ax = axes[0]
        slopes = [r["slope_beyond"] for r in bend]
        for name in ("simple", "boosting", "hybrid", "network"):
            ax.plot(
                slopes,
                [r[f"rmse_{name}"] for r in bend],
                marker="o",
                color=COLOURS[name],
                label=LABELS[name],
            )
        ax.set_xlabel("Slope beyond the training range")
        ax.set_ylabel("Root mean squared error")
        ax.invert_xaxis()
        ax.legend(loc="uc", ncols=1, fontsize="x-small")
        house_axes(ax, "y")
        ax = axes[1]
        ax.scatter(x[:, 0], x[:, 1], s=5, color=GREY)
        ax.scatter([1.5, -1.5], [-1.5, 1.5], marker="x", s=60, color=ORANGE, linewidths=2)
        ax.set_xlabel("x1")
        ax.set_ylabel("x2")
        r = hidden["rmse"]["off_cloud"]
        ax.text(
            0.02,
            0.02,
            f"error off the cloud\nlinear {r['simple']:.2f}\nboosting {r['boosting']:.2f}\n"
            f"forest {r['forest']:.2f}",
            transform=ax.transAxes,
            fontsize="x-small",
            color=HOUSE_TEXT_SECONDARY,
            va="bottom",
        )
        house_axes(ax, "none")
        return house_title(figure, profile, title)

    publish(output, meta, draw, 0.5)


def figure_tails(results: dict[str, Any], output: Path) -> None:
    pooled = results["part_b_electricity"]["b2_pooled_pct_by_distance"]
    bins = ["0-1", "1-2", "2-3", ">3"]
    names = ("degree_days", "boosting", "forest", "network", "hybrid")
    title = "Daily electricity demand on days hotter or colder than any in training"
    meta = FigureMetadata(
        figure_id="electricity-tails",
        title=title,
        caption=(
            "France, Spain, Italy and Germany, 2016 to 2025. Models trained on days between the "
            "5th and 95th "
            "percentiles of temperature, tested on the days outside. Mean absolute error as a "
            "share of the "
            "country's mean load on those days, by degrees beyond the training range, pooled over "
            "the four "
            "countries. Sources: Energy-Charts (Fraunhofer ISE); ERA5 via Open-Meteo; GeoNames. "
            + OWN
        ),
        alt_text=(
            "Two line charts, hot tail and cold tail. Boosting and the forest rise with the "
            "distance beyond the "
            "range. The degree-day line stays roughly level. The hybrid is lowest throughout."
        ),
        source="Energy-Charts (Fraunhofer ISE); Copernicus ERA5 via Open-Meteo; GeoNames. " + OWN,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure, axes = house_figure(profile, 1, 2, sharey=True)
        for ax, side, label in (
            (axes[0], "hot", "Hotter than any training day"),
            (axes[1], "cold", "Colder than any training day"),
        ):
            present = [b for b in bins if b in pooled[side]]
            for name in names:
                ax.plot(
                    range(len(present)),
                    [pooled[side][b][name] for b in present],
                    marker="o",
                    color=COLOURS[name],
                    label=LABELS[name],
                )
            ax.set_xticks(range(len(present)))
            ax.set_xticklabels(
                [f"{b} \u00b0C\n(n={pooled[side][b]['n']})" for b in present], fontsize="x-small"
            )
            ax.set_title(label, fontsize="small", loc="left")
            ax.set_xlabel("Degrees beyond the training range")
            house_axes(ax, "y")
        axes[0].set_ylabel("Mean absolute error, % of load")
        figure.legend(*axes[0].get_legend_handles_labels(), loc="b", ncols=3)
        return house_title(figure, profile, title)

    publish(output, meta, draw, 0.55)


def figure_one_branch(run: Path, results: dict[str, Any], output: Path) -> None:
    frame = pd.read_csv(run / "electricity_one_branch.csv")
    country = "ES"
    part = frame[frame.country == country].sort_values("temp")
    info = results["part_b_electricity"][country]["b3_one_branch"]
    title = "Trained on cool days, asked about summer: Spain"
    meta = FigureMetadata(
        figure_id="electricity-one-branch",
        title=title,
        caption=(
            "Spain, daily mean load on days at or above 22 \u00b0C, predicted by models trained "
            "only on days at "
            f"or below 14 \u00b0C ({info['n_train']:,} days). Means by one-degree bin. Sources: "
            f"Energy-Charts (Fraunhofer ISE); ERA5 via "
            "Open-Meteo; GeoNames. " + OWN
        ),
        alt_text=(
            "Lines by one-degree bin of temperature. Actual load rises with temperature. Boosting "
            "and the forest "
            "stay nearly flat a few GW below. The degree-day and linear models sit far lower and "
            "fall as it gets "
            "hotter."
        ),
        source="Energy-Charts (Fraunhofer ISE); Copernicus ERA5 via Open-Meteo; GeoNames. " + OWN,
        data_kind="empirical",
    )

    binned = part.assign(bin=np.floor(part.temp).clip(upper=30)).groupby("bin")
    means = binned[["load", "boosting", "forest", "degree_days", "linear_temp"]].mean()
    counts = binned.size()

    def draw(profile: FigureProfile) -> Any:
        figure, ax = house_figure(profile)
        centre = means.index + 0.5
        ax.plot(
            centre, means.load, color=BLACK, marker="o", linewidth=2.0, label="Actual", zorder=3
        )
        for name in ("boosting", "forest", "degree_days", "linear_temp"):
            ax.plot(
                centre,
                means[name],
                color=COLOURS[name],
                marker="o",
                linewidth=1.5,
                label=LABELS[name],
            )
        ax.set_xticks(centre)
        ax.set_xticklabels(
            [f"{int(b)}\u2013{int(b) + 1}" if b < 30 else "30+" for b in means.index],
            fontsize="x-small",
        )
        for x_, n in zip(centre, counts, strict=True):
            ax.text(
                x_,
                ax.get_ylim()[0],
                f"n={n}",
                ha="center",
                va="bottom",
                fontsize="xx-small",
                color=HOUSE_TEXT_SECONDARY,
            )
        ax.set_xlabel("Population-weighted daily mean temperature, \u00b0C (bins of 1 degree)")
        ax.set_ylabel("Mean daily load in the bin, GW")
        ax.legend(loc="r", ncols=1, fontsize="x-small")
        house_axes(ax, "y")
        return house_title(figure, profile, title)

    publish(output, meta, draw, 0.6)


def figure_mortality(run: Path, results: dict[str, Any], output: Path) -> None:
    curve = json.loads((run / "mortality_curve.json").read_text(encoding="utf-8"))
    by_age = results["part_c_mortality"]["c2_upward"]["by_age"]
    title = "Death rates after 65, predicted from people under 65"
    meta = FigureMetadata(
        figure_id="mortality-age",
        title=title,
        caption=(
            "US adults in NHANES 1999 to 2018, deaths to the end of 2019. Left: deaths per 1,000 "
            "person-years "
            "by attained age, all cells pooled (dots), and the rates each model, trained below 65, "
            "predicts for "
            "never-smoking non-Hispanic white men with some college, middle income and no prior "
            "disease. Right: "
            "predicted over observed deaths at 65 and over, by age. Source: NCHS, NHANES and 2019 "
            "linked "
            "mortality files. " + OWN
        ),
        alt_text=(
            "Left: on a log scale, the dots rise roughly in a straight line with age. The Gompertz "
            "line continues "
            "it after 65, the boosting and forest lines go flat at 65. Right: the Gompertz ratio "
            "stays near 1 "
            "until 80 and falls to about 0.6, the tree ensembles fall from about 0.8 to under 0.1."
        ),
        source="National Center for Health Statistics, NHANES 1999-2018, linked mortality 2019. "
        + OWN,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure, axes = house_figure(profile, 1, 2, wratios=(1.1, 1))
        ax = axes[0]
        ax.axvspan(65, 98, color="#f2f2f2", zorder=0)
        ax.scatter(
            curve["crude_age"],
            curve["crude_rate_per_1000"],
            s=6,
            color=GREY,
            label="Observed, all cells",
        )
        for name in ("gompertz", "boosting", "forest", "hybrid"):
            ax.plot(
                curve["age"], curve[name], color=COLOURS[name], linewidth=1.6, label=LABELS[name]
            )
        ax.set_yscale("log")
        ax.set_xlabel("Attained age")
        ax.set_ylabel("Deaths per 1,000 person-years")
        ax.legend(loc="ul", ncols=1, fontsize="x-small")
        house_axes(ax, "y")
        ax = axes[1]
        bins = list(by_age)
        for name in ("gompertz", "boosting", "forest", "hybrid"):
            ax.plot(
                range(len(bins)),
                [by_age[b][name]["predicted_over_observed"] for b in bins],
                marker="o",
                color=COLOURS[name],
            )
        ax.axhline(1.0, color=BLACK, linewidth=0.8)
        ax.set_xticks(range(len(bins)))
        ax.set_xticklabels(bins, fontsize="x-small", rotation=0)
        ax.set_xlabel("Attained age")
        ax.set_ylabel("Predicted / observed deaths")
        house_axes(ax, "y")
        return house_title(figure, profile, title)

    publish(output, meta, draw, 0.55)


def figure_house_prices(run: Path, results: dict[str, Any], output: Path, state: str) -> None:
    table = pd.read_csv(run / "house_prices_test.csv")
    part = table[table.state == state].sort_values("target_t")
    when = part.target_t / 4
    mae = results["part_d_house_prices"]["mae_log_points"]
    title = (
        f"House prices beyond their own history: levels or growth ({STATE_NAMES.get(state, state)})"
    )
    meta = FigureMetadata(
        figure_id="house-prices",
        title=title,
        caption=(
            f"Left: FHFA all-transactions index for {state}, four quarters ahead, predicted from "
            f"origins in 2020 "
            "to 2023 by models trained on targets up to 2019. Right: mean absolute error over 50 "
            "states and the "
            "District of Columbia, in log points. Source: Federal Housing Finance Agency. " + OWN
        ),
        alt_text=(
            "Left: the actual index climbs steeply in 2021 and 2022. Boosting on levels stays low "
            "and flat. "
            "Boosting on growth follows the climb. Right: horizontal bars, the level models of "
            "boosting and the "
            "network have the largest errors, the growth models the smallest."
        ),
        source="Federal Housing Finance Agency, house price index. " + OWN,
        data_kind="empirical",
    )
    order = [
        "growth_simple",
        "growth_forest",
        "growth_boosting",
        "growth_network",
        "level_simple",
        "level_forest",
        "level_hybrid",
        "no_change",
        "level_boosting",
        "level_network",
    ]
    names = {
        "growth_simple": "OLS, growth",
        "growth_forest": "Forest, growth",
        "growth_boosting": "Boosting, growth",
        "growth_network": "Network, growth",
        "level_simple": "OLS, level",
        "level_forest": "Forest, level",
        "level_hybrid": "Hybrid, level",
        "no_change": "No change",
        "level_boosting": "Boosting, level",
        "level_network": "Network, level",
    }

    def draw(profile: FigureProfile) -> Any:
        figure, axes = house_figure(profile, 1, 2, wratios=(1.2, 1))
        ax = axes[0]
        ax.plot(when, np.exp(part.truth), color=BLACK, linewidth=1.8, label="Actual")
        for column, colour, label in (
            ("level_boosting", ORANGE, "Boosting on levels"),
            ("growth_boosting", PINK, "Boosting on growth"),
            ("level_simple", BLUE, "OLS on levels"),
        ):
            ax.plot(when, np.exp(part[column]), color=colour, linewidth=1.4, label=label)
        ax.set_xlabel("Target quarter")
        ax.set_ylabel("Index")
        ax.legend(loc="lr", ncols=1, fontsize="x-small")
        house_axes(ax, "y")
        ax = axes[1]
        values = [mae[k] for k in order]
        colours = [
            PINK if k.startswith("growth") else (GREY if k == "no_change" else BLUE) for k in order
        ]
        ax.barh(range(len(order)), values, color=colours, height=0.6, absolute_width=True)
        ax.set_yticks(range(len(order)))
        ax.set_yticklabels([names[k] for k in order], fontsize="x-small")
        ax.invert_yaxis()
        ax.set_xlabel("Mean absolute error, log points")
        house_axes(ax, "x")
        return house_title(figure, profile, title)

    publish(output, meta, draw, 0.55)


def figure_summary(results: dict[str, Any], output: Path) -> None:
    rows = sorted(results["summary"], key=lambda r: ORDER.index(r["design"]))
    title = "Hybrid and leverage gate against the better pure model, design by design"
    meta = FigureMetadata(
        figure_id="hybrid-and-gate",
        title=title,
        caption=(
            "Error of the hybrid (boosting on the residuals of the simple model) and of the "
            "leverage gate, over "
            "the error of the better of the simple model and gradient boosting in the same design. "
            "Below 1 is "
            "better than both. Metrics differ by design (see the text). " + OWN
        ),
        alt_text=(
            "Dot chart with one row per design. The hybrid's dots are below 1 in the simulation, "
            "the electricity "
            "tails and inside the range, and above 1 for the one-branch and time designs. The "
            "gate's dots are "
            "at or above 1 in most rows."
        ),
        source="Sources as in the other figures. " + OWN,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure, ax = house_figure(profile)
        y = np.arange(len(rows))
        ax.axvline(1.0, color=BLACK, linewidth=0.8)
        ax.scatter(
            [r["hybrid_over_best_pure"] for r in rows],
            y,
            color=PINK,
            s=30,
            label=LABELS["hybrid"],
            zorder=3,
        )
        ax.scatter(
            [r["gate_over_best_pure"] for r in rows],
            y,
            color=DARK_GREEN,
            marker="s",
            s=22,
            label=LABELS["gate"],
            zorder=3,
        )
        ax.set_yticks(y)
        ax.set_yticklabels([r["design"] for r in rows], fontsize="x-small")
        ax.invert_yaxis()
        ax.set_xscale("log")
        ticks = [0.5, 0.7, 1.0, 1.5, 2.0, 3.0]
        ax.set_xticks(ticks)
        ax.set_xticklabels([f"{t:g}" for t in ticks])
        ax.xaxis.set_minor_locator(__import__("matplotlib.ticker").ticker.NullLocator())
        ax.set_xlabel("Error over the better of simple and boosting (log scale)")
        ax.legend(loc="ur", ncols=1, fontsize="x-small")
        house_axes(ax, "x")
        return house_title(figure, profile, title)

    publish(output, meta, draw, 0.62)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True, help="analysis output directory")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--state", default="ID", help="state shown in the house-price figure")
    args = parser.parse_args()
    results = json.loads((args.results / "results.json").read_text(encoding="utf-8"))
    args.output.mkdir(parents=True, exist_ok=False)
    figure_fits(args.results, args.output)
    figure_crossover(results, args.output)
    figure_bend_hidden(results, args.output)
    figure_tails(results, args.output)
    figure_one_branch(args.results, results, args.output)
    figure_mortality(args.results, results, args.output)
    figure_house_prices(args.results, results, args.output, args.state)
    figure_summary(results, args.output)


if __name__ == "__main__":
    main()
