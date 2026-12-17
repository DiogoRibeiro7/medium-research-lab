"""Publication figures for Part 9, drawn from results.json only.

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
SOURCE = (
    "Backblaze, Hard Drive Data and Stats (Drive Stats): hard drives in service on 1 January "
    "2024 and 1 January 2025, SMART readings that day and failures in the following 365 days"
)
ORDER = (
    "Backblaze rule (any of five)",
    "Count of the five attributes",
    "Cox: age and model",
    "Cox: age, model and the five",
    "Boosted trees: age, model and the five",
    "Cox: all features",
    "Gradient-boosted Cox trees",
    "Random survival forest",
    "Neural Cox model",
)
SHORT = {
    "Backblaze rule (any of five)": "Rule: any of the five above zero",
    "Count of the five attributes": "Rule: how many of the five",
    "Cox: age and model": "Cox, age and model",
    "Cox: age, model and the five": "Cox, age, model, five",
    "Boosted trees: age, model and the five": "Boosted trees, age, model, five",
    "Cox: all features": "Cox, all features",
    "Gradient-boosted Cox trees": "Boosted trees, all features",
    "Random survival forest": "Random survival forest",
    "Neural Cox model": "Neural Cox model",
}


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


def pct(value: float, digits: int = 0) -> str:
    return f"{100 * value:.{digits}f}%"


def figure_concordance(results: dict[str, Any], output: Path) -> None:
    models = results["models"]
    names = sorted(ORDER, key=lambda n: models[n]["c_test_2025"])
    val = [models[n]["c_validation_2024"] for n in names]
    test = [models[n]["c_test_2025"] for n in names]
    trees = ("Gradient-boosted Cox trees", "Random survival forest")
    drops = [models[n]["c_validation_2024"] - models[n]["c_test_2025"] for n in trees]
    cox_drop = (
        models["Cox: all features"]["c_validation_2024"]
        - models["Cox: all features"]["c_test_2025"]
    )
    forest_val = models["Random survival forest"]["c_validation_2024"]
    neural_test = models["Neural Cox model"]["c_test_2025"]
    title = "On held-out 2024 drives the flexible models tie, a year later the trees fall back"
    meta = FigureMetadata(
        figure_id="concordance-2024-holdout-against-2025",
        title=title,
        caption=(
            "Harrell's concordance of each model's risk score with failure within 365 days. "
            "Circles: a random fifth of the drives in service on 1 January 2024, held out from "
            "fitting. Diamonds: the drives in service on 1 January 2025, a year later. All models "
            "were fitted on the other four fifths of the 2024 drives. Source: " + SOURCE + ". "
            "Own calculations."
        ),
        alt_text=(
            "On held-out 2024 drives the neural Cox model, the boosted trees and the random "
            f"survival forest all reach about {forest_val:.2f}. On the 2025 drives the neural "
            f"model keeps {neural_test:.3f}, while the boosted trees and the forest lose "
            f"{drops[0]:.3f} and {drops[1]:.3f}, against {cox_drop:.3f} for the Cox model on all "
            "features. Boosted trees on age, model and the five warning attributes fall the most."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        ys = list(range(len(names)))
        for y, a, b in zip(ys, val, test, strict=True):
            axes.plot([a, b], [y, y], color=GRID, linewidth=2.2, zorder=1)
        axes.scatter(
            val, ys, color=PALETTE[0], marker="o", s=30, zorder=2, label="Held-out 2024 drives"
        )
        axes.scatter(
            test,
            ys,
            color=PALETTE[1],
            marker="D",
            s=30,
            zorder=3,
            label="2025 drives (a year later)",
        )
        for y, a, b in zip(ys, val, test, strict=True):
            right = b >= a
            axes.annotate(
                f"{b:.3f}",
                (b, y),
                xytext=(6 if right else -6, 0),
                textcoords="offset points",
                ha="left" if right else "right",
                va="center",
                fontsize=profile.font_points - 1.5,
                color=TEXT_SECONDARY,
            )
        axes.set_yticks(ys, [SHORT[n] for n in names], fontsize=profile.font_points - 1)
        axes.set_xlabel("Harrell's concordance (0.5 is a coin toss)")
        low = min(min(val), min(test))
        axes.set_xlim(max(0.5, low - 0.04), 0.82)
        axes.legend(frameon=False, loc="lower right", fontsize=profile.font_points - 1)
        chrome(axes, "x")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.78)


def figure_capture(results: dict[str, Any], output: Path) -> None:
    curves = results["capture_curves_test_2025"]
    models = results["models"]
    cohort = results["cohorts"]["2025"]
    lines = (
        ("Cox: age and model", PALETTE[3], ":"),
        ("Cox: all features", PALETTE[0], "--"),
        ("Gradient-boosted Cox trees", PALETTE[2], "-."),
        ("Random survival forest", PALETTE[4], (0, (5, 1, 1, 1))),
        ("Neural Cox model", PALETTE[1], "-"),
    )
    rule_x = cohort["flagged_share"]
    rule_y = cohort["failures_flagged_share"]

    def at(name: str, share: float) -> float:
        for entry in models[name]["capture_test_2025"]:
            if abs(entry["share_of_drives"] - share) < 1e-12:
                return float(entry["share_of_failures"])
        raise KeyError(share)

    title = "Ranking drives by risk: how many of next year's failures the top of the list holds"
    meta = FigureMetadata(
        figure_id="failures-caught-by-share-of-drives",
        title=title,
        caption=(
            "Share of the 2025 cohort's failures within 365 days that fall among the drives a "
            "model ranks riskiest, against the share of drives taken from the top of the "
            "ranking (logarithmic axis). The square is Backblaze's rule of thumb: any of SMART "
            "5, 187, 188, 197 or 198 above zero. Models fitted on 2024 drives. Source: "
            + SOURCE
            + ". Own calculations."
        ),
        alt_text=(
            f"The rule flags {pct(rule_x, 1)} of drives and holds {pct(rule_y)} of the "
            f"failures. At 1% of drives the neural Cox model holds "
            f"{pct(at('Neural Cox model', 0.01))} of failures and the Cox model on age and model "
            f"{pct(at('Cox: age and model', 0.01))}. At 10% of drives the models hold between "
            f"{pct(min(at(n, 0.1) for n, _, _ in lines))} and "
            f"{pct(max(at(n, 0.1) for n, _, _ in lines))}."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        for name, colour, style in lines:
            xs = [p[0] for p in curves[name] if p[0] >= 0.001]
            ys = [p[1] for p in curves[name] if p[0] >= 0.001]
            axes.plot(xs, ys, color=colour, linestyle=style, linewidth=1.6, label=SHORT[name])
        axes.scatter(
            [rule_x],
            [rule_y],
            marker="s",
            s=36,
            color=TEXT,
            zorder=4,
            label="Rule: any of the five above zero",
        )
        axes.set_xscale("log")
        axes.set_xlim(0.001, 1.0)
        axes.set_ylim(0, 1.0)
        axes.set_xticks([0.001, 0.01, 0.1, 1.0], ["0.1%", "1%", "10%", "100%"])
        axes.set_yticks([0, 0.25, 0.5, 0.75, 1.0], ["0%", "25%", "50%", "75%", "100%"])
        axes.set_xlabel("Share of drives, riskiest first")
        axes.set_ylabel("Share of next year's failures")
        axes.legend(frameon=False, loc="upper left", fontsize=profile.font_points - 1.5)
        chrome(axes, "both")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.66)


def figure_importance(results: dict[str, Any], output: Path) -> None:
    panels = (
        ("Neural Cox model", results["details"]["permutation_importance_network_test_2025"]),
        ("Boosted trees", results["details"]["permutation_importance_boosting_test_2025"]),
    )
    top = 8

    def label(name: str) -> str:
        return name.replace("SMART ", "").replace(" (years)", "").replace(" (TB)", "")

    ranked = [
        sorted(values.items(), key=lambda kv: kv[1], reverse=True)[:top] for _, values in panels
    ]
    title = "What the models lean on: age, the drive model and a few SMART counters"
    meta = FigureMetadata(
        figure_id="permutation-importance-2025",
        title=title,
        caption=(
            "Fall in Harrell's concordance on the 2025 drives when one feature, or one group of "
            "features (all the drive model indicators, all the data centre indicators), is "
            "shuffled across drives. The eight largest falls for the neural Cox model and for "
            "the gradient-boosted Cox trees. Source: " + SOURCE + ". Own calculations."
        ),
        alt_text=(
            "Neural model, largest falls: "
            + ", ".join(f"{label(k)} {v:.3f}" for k, v in ranked[0][:4])
            + ". Boosted trees: "
            + ", ".join(f"{label(k)} {v:.3f}" for k, v in ranked[1][:4])
            + "."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes_pair = figure.subplots(1, 2, sharex=True)
        limit = max(v for r in ranked for _, v in r) * 1.25
        for axes, (name, _), items, colour in zip(
            axes_pair, panels, ranked, (PALETTE[1], PALETTE[2]), strict=True
        ):
            labels = [label(k) for k, _ in items][::-1]
            values = [v for _, v in items][::-1]
            ys = list(range(len(values)))
            axes.barh(ys, values, color=colour, height=0.62)
            for y, v in zip(ys, values, strict=True):
                axes.annotate(
                    f"{v:.3f}",
                    (max(v, 0), y),
                    xytext=(3, 0),
                    textcoords="offset points",
                    va="center",
                    fontsize=profile.font_points - 2,
                    color=TEXT_SECONDARY,
                )
            axes.set_yticks(ys, labels, fontsize=profile.font_points - 2)
            axes.set_xlim(min(0.0, min(values)), limit)
            axes.set_title(name, fontsize=profile.font_points, color=TEXT, loc="left")
            axes.set_xlabel("Fall in concordance", fontsize=profile.font_points - 1)
            chrome(axes, "x")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.7)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    results = json.loads(args.results.read_text(encoding="utf-8"))
    args.output.mkdir(parents=False, exist_ok=False)
    figure_concordance(results, args.output)
    figure_capture(results, args.output)
    figure_importance(results, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
