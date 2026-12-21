"""Publication figures for Part 10, drawn from results.json only.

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
SOURCE = (
    "Backblaze, Hard Drive Data and Stats (Drive Stats): hard drives in service on 1 January "
    "2024 and 1 January 2025, followed to day 540"
)
MODELS = (
    ("Kaplan-Meier by warning count", "Warning-count Kaplan-Meier", PALETTE[3], (0, (1, 1)), "s"),
    ("Cox: all features", "Cox, all features", PALETTE[0], "--", "o"),
    ("Gradient-boosted Cox trees", "Boosted Cox trees", PALETTE[2], "-.", "^"),
    ("Random survival forest", "Random survival forest", PALETTE[4], (0, (5, 1, 1, 1)), "v"),
    ("Neural Cox model", "Neural Cox model", PALETTE[1], "-", "D"),
)
SCATTER = (
    *MODELS,
    ("Cox: age, model and the five", "Cox, age, model, five", PALETTE[5], ":", "P"),
    ("Cox: age and model", "Cox, age and model", TEXT_SECONDARY, ":", "X"),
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


def pct(value: float, digits: int = 1) -> str:
    return f"{100 * value:.{digits}f}%"


def figure_ranking_accuracy(results: dict[str, Any], output: Path) -> None:
    val = results["scores"]["validation_2024"]
    test = results["scores"]["test_2025"]
    best_rank = max((m[0] for m in SCATTER), key=lambda n: test[n]["uno_c_540"])
    best_acc = max((m[0] for m in SCATTER), key=lambda n: test[n]["ipa_integrated"])
    title = "In 2025 the best-ranking model is not the most accurate"
    meta = FigureMetadata(
        figure_id="ranking-against-accuracy",
        title=title,
        caption=(
            "Uno's concordance to day 540 (ranking) against the index of prediction accuracy "
            "(1 minus the integrated Brier score over that of a Kaplan-Meier curve with no "
            "features, to day 540). Hollow markers: held-out 2024 drives. Filled markers: the "
            "2025 drives. Models fitted on 2024 drives. Source: " + SOURCE + ". Own calculations."
        ),
        alt_text=(
            f"On held-out 2024 drives the neural Cox model is best on both axes. On the 2025 "
            f"drives the best ranking is the {best_rank} "
            f"({test[best_rank]['uno_c_540']:.3f}), while the highest accuracy is the "
            f"{best_acc} ({test[best_acc]['ipa_integrated']:.3f}). Every model loses accuracy "
            "between the two years."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        for name, label, colour, _, marker in SCATTER:
            a = (val[name]["uno_c_540"], val[name]["ipa_integrated"])
            b = (test[name]["uno_c_540"], test[name]["ipa_integrated"])
            axes.annotate(
                "",
                xy=b,
                xytext=a,
                arrowprops={"arrowstyle": "-", "color": GRID_COLOUR, "linewidth": 1.4},
            )
            axes.scatter(
                [a[0]],
                [a[1]],
                marker=marker,
                s=34,
                facecolors="white",
                edgecolors=colour,
                linewidths=1.2,
                zorder=3,
            )
            axes.scatter([b[0]], [b[1]], marker=marker, s=34, color=colour, zorder=4, label=label)
        axes.axhline(0, color=TEXT_SECONDARY, linewidth=0.6)
        axes.set_xlabel("Uno's concordance to day 540 (ranking)")
        axes.set_ylabel("Index of prediction accuracy")
        axes.legend(
            frameon=False,
            loc="lower right",
            fontsize=profile.font_points - 2,
            title="2025 (filled), 2024 held out (hollow)",
            title_fontsize=profile.font_points - 2,
        )
        chrome(axes)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.72)


def figure_auc(results: dict[str, Any], output: Path) -> None:
    curves = results["auc_curves_test_2025"]
    test = results["scores"]["test_2025"]
    title = "Time-dependent AUC on the 2025 drives: early failures are the easiest to rank"
    meta = FigureMetadata(
        figure_id="time-dependent-auc",
        title=title,
        caption=(
            "Cumulative/dynamic AUC at each day: the probability that a drive failing by that "
            "day has a higher predicted risk than a drive still running, with failures weighted "
            "by the inverse probability of remaining uncensored. 2025 drives, models fitted on "
            "2024 drives. Source: " + SOURCE + ". Own calculations."
        ),
        alt_text=(
            "At 90 days the AUC runs from "
            f"{min(test[m[0]]['auc']['90'] for m in MODELS):.3f} to "
            f"{max(test[m[0]]['auc']['90'] for m in MODELS):.3f}, at 365 days from "
            f"{min(test[m[0]]['auc']['365'] for m in MODELS):.3f} to "
            f"{max(test[m[0]]['auc']['365'] for m in MODELS):.3f}. The neural Cox model is "
            "highest throughout."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        for name, label, colour, style, _ in MODELS:
            xs = [p[0] for p in curves[name]]
            ys = [p[1] for p in curves[name]]
            axes.plot(xs, ys, color=colour, linestyle=style, linewidth=1.6, label=label)
        axes.set_xlim(0, 545)
        axes.set_xticks([0, 90, 180, 270, 365, 450, 540])
        axes.set_xlabel("Days after 1 January 2025")
        axes.set_ylabel("Time-dependent AUC")
        axes.legend(frameon=False, loc="upper right", fontsize=profile.font_points - 2, ncol=2)
        chrome(axes)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62)


def figure_calibration(results: dict[str, Any], output: Path) -> None:
    panels = (("validation_2024", "Held-out 2024 drives"), ("test_2025", "2025 drives"))
    shown = [m for m in MODELS if m[0] != "Kaplan-Meier by warning count"]
    test = results["scores"]["test_2025"]
    val = results["scores"]["validation_2024"]
    title = "Calibration at 365 days: right in 2024, too pessimistic a year later"
    meta = FigureMetadata(
        figure_id="calibration-at-365-days",
        title=title,
        caption=(
            "Mean predicted risk of failure within 365 days against the observed (Kaplan-Meier) "
            "risk, in tenths of the drives ordered by predicted risk, both axes logarithmic. "
            "The dashed line is perfect calibration. Source: " + SOURCE + ". Own calculations."
        ),
        alt_text=(
            "Observed over expected failures at 365 days, held-out 2024 then 2025: "
            + ", ".join(
                f"{label} {val[n]['calibration_365']['observed_over_expected']:.2f} and "
                f"{test[n]['calibration_365']['observed_over_expected']:.2f}"
                for n, label, *_ in shown
            )
            + "."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes_pair = figure.subplots(1, 2, sharex=True, sharey=True)
        for axes, (key, heading) in zip(axes_pair, panels, strict=True):
            scores = results["scores"][key]
            for name, label, colour, _, marker in shown:
                deciles = scores[name]["calibration_365"]["deciles"]
                xs = [max(d["predicted"], 1e-4) for d in deciles]
                ys = [max(d["observed"], 1e-4) for d in deciles]
                axes.plot(
                    xs, ys, color=colour, marker=marker, markersize=3.5, linewidth=1.0, label=label
                )
            axes.plot([1e-3, 0.2], [1e-3, 0.2], color=TEXT_SECONDARY, linestyle="--", linewidth=0.8)
            axes.set_xscale("log")
            axes.set_yscale("log")
            axes.set_xlim(1.5e-3, 0.2)
            axes.set_ylim(1.5e-3, 0.2)
            axes.set_xticks([0.002, 0.01, 0.05, 0.2], ["0.2%", "1%", "5%", "20%"])
            axes.set_yticks([0.002, 0.01, 0.05, 0.2], ["0.2%", "1%", "5%", "20%"])
            axes.minorticks_off()
            axes.set_title(heading, fontsize=profile.font_points, color=TEXT, loc="left")
            axes.set_xlabel("Predicted risk", fontsize=profile.font_points - 1)
            chrome(axes)
        axes_pair[0].set_ylabel("Observed risk")
        axes_pair[0].legend(frameon=False, loc="upper left", fontsize=profile.font_points - 2.5)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.56)


def figure_oracle(results: dict[str, Any], output: Path) -> None:
    test = results["scores"]["test_2025"]
    oracle = results["oracle_recalibration_test_2025"]
    names = [m for m in SCATTER]
    names.sort(key=lambda m: oracle[m[0]]["ipa_integrated_against_original_null"])
    title = "Accuracy on the 2025 drives, as predicted and rescaled to the observed failure rate"
    meta = FigureMetadata(
        figure_id="accuracy-before-and-after-rescaling",
        title=title,
        caption=(
            "Index of prediction accuracy on the 2025 drives to day 540, as predicted and after "
            "multiplying every predicted cumulative hazard by the factor that makes the mean "
            "predicted risk at 365 days equal the observed one. The rescaling uses the 2025 "
            "outcome and is a diagnostic, not a usable model. Both against the original "
            "Kaplan-Meier curve with no features. Source: " + SOURCE + ". Own calculations."
        ),
        alt_text=(
            "As predicted and after rescaling: "
            + ", ".join(
                f"{label} {test[n]['ipa_integrated']:.3f} and "
                f"{oracle[n]['ipa_integrated_against_original_null']:.3f}"
                for n, label, *_ in names
            )
            + "."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        ys = list(range(len(names)))
        before = [test[n[0]]["ipa_integrated"] for n in names]
        after = [oracle[n[0]]["ipa_integrated_against_original_null"] for n in names]
        for y, a, b in zip(ys, before, after, strict=True):
            axes.plot([a, b], [y, y], color=GRID_COLOUR, linewidth=2.2, zorder=1)
        axes.scatter(before, ys, color=PALETTE[0], marker="o", s=28, zorder=2, label="As predicted")
        axes.scatter(
            after,
            ys,
            color=PALETTE[1],
            marker="D",
            s=28,
            zorder=3,
            label="Rescaled to the 2025 failure rate",
        )
        for y, a, b in zip(ys, before, after, strict=True):
            axes.annotate(
                f"{b:.3f}",
                (max(a, b), y),
                xytext=(7, 0),
                textcoords="offset points",
                va="center",
                fontsize=profile.font_points - 2,
                color=TEXT_SECONDARY,
            )
        axes.set_yticks(ys, [n[1] for n in names], fontsize=profile.font_points - 1)
        axes.axvline(0, color=TEXT_SECONDARY, linewidth=0.6)
        axes.set_xlabel("Index of prediction accuracy to day 540")
        axes.set_xlim(min(-0.01, min(before) - 0.01), max(after) + 0.03)
        axes.legend(frameon=False, loc="lower right", fontsize=profile.font_points - 1.5)
        chrome(axes, "x")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62)


def figure_net_benefit(results: dict[str, Any], output: Path) -> None:
    benefit = results["net_benefit_365_test_2025"]
    title = "Net benefit of replacing drives above a risk threshold, 2025"
    lines = [*MODELS, ("Replace every drive", "Replace every drive", TEXT_SECONDARY, "--", "")]

    def at(name: str, p: float) -> float:
        for row in benefit[name]:
            if abs(row["threshold"] - p) < 1e-12:
                return float(row["net_benefit"])
        raise KeyError(p)

    meta = FigureMetadata(
        figure_id="net-benefit-at-365-days",
        title=title,
        caption=(
            "Net benefit per drive of replacing every drive whose predicted risk of failure "
            "within 365 days is at least the threshold: failures caught minus healthy drives "
            "replaced, weighted by the odds of the threshold, with Kaplan-Meier risks. Replacing "
            "no drive has a net benefit of zero. 2025 drives, models fitted on 2024 drives. "
            "Source: " + SOURCE + ". Own calculations."
        ),
        alt_text=(
            "Net benefit per 1,000 drives at thresholds of 1%, 3% and 10%: "
            + ", ".join(
                f"{label} {1000 * at(name, 0.01):.1f}, {1000 * at(name, 0.03):.1f}, "
                f"{1000 * at(name, 0.1):.1f}"
                for name, label, *_ in MODELS
            )
            + "."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        for name, label, colour, style, _ in lines:
            xs = [row["threshold"] for row in benefit[name]]
            ys = [1000 * row["net_benefit"] for row in benefit[name]]
            axes.plot(xs, ys, color=colour, linestyle=style, linewidth=1.5, label=label)
        axes.axhline(0, color=TEXT, linewidth=0.7)
        axes.set_xscale("log")
        axes.set_xlim(0.005, 0.3)
        axes.set_ylim(-2, 10)
        axes.set_xticks(
            [0.005, 0.01, 0.02, 0.05, 0.1, 0.2], ["0.5%", "1%", "2%", "5%", "10%", "20%"]
        )
        axes.minorticks_off()
        axes.set_xlabel("Risk threshold for replacing a drive")
        axes.set_ylabel("Net benefit per 1,000 drives")
        axes.legend(frameon=False, loc="upper right", fontsize=profile.font_points - 2)
        chrome(axes)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    results = json.loads(args.results.read_text(encoding="utf-8"))
    args.output.mkdir(parents=False, exist_ok=False)
    figure_ranking_accuracy(results, args.output)
    figure_auc(results, args.output)
    figure_calibration(results, args.output)
    figure_oracle(results, args.output)
    figure_net_benefit(results, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
