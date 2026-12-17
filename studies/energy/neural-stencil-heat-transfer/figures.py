"""Render publication figures exclusively from aggregate TCWall JSON evidence."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from matplotlib.figure import Figure

from medium_research.visualisation import FigureMetadata, FigureProfile, export_pair

MODELS = (
    ("previous_day", "Previous day", "#416C74"),
    ("classical", "Classical", "#65748D"),
    ("neural", "Neural", "#C16B3F"),
)
SOURCE = "UCL TCWall (Marincioni and Altamirano, 2016); study aggregate results."


def benchmark(data: dict[str, Any], profile: FigureProfile) -> Figure:
    """Compare the three fixed primary estimators on a common zero-based scale."""
    figure = Figure(layout="constrained")
    ax = figure.subplots()
    for i, (key, label, colour) in enumerate(MODELS):
        x = [face + (i - 1) * 0.24 for face in range(2)]
        values = data["test"][key]["rmse"]
        bars = ax.bar(x, values, width=0.22, color=colour, label=label)
        ax.bar_label(bars, fmt="%.3f", padding=2, fontsize=profile.font_points - 1)
    ax.set_xticks([0, 1], ["Indoor face", "Outdoor face"])
    ax.set_ylim(0, 1.65)
    ax.set_ylabel("Holdout RMSE (W/m²)")
    ax.legend(loc="upper left", frameon=False, ncol=1)
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis="y", alpha=0.2)
    if profile.show_title:
        ax.set_title("The previous-day baseline has the lowest error", loc="left")
    return figure


def sensitivity(primary: dict[str, Any], data: dict[str, Any], profile: FigureProfile) -> Figure:
    """Plot percentage RMSE change against classical across the fixed diagnostic grid."""
    figure = Figure(layout="constrained")
    ax = figure.subplots()
    rows = data["rows"]
    x = list(range(len(rows)))
    classical = primary["test"]["classical"]["rmse"]
    for face, colour, marker in ((0, "#416C74", "o"), (1, "#C16B3F", "s")):
        changes = [
            100 * (row["test"]["rmse"][face] / classical[face] - 1)
            if row["converged"]
            else float("nan")
            for row in rows
        ]
        ax.plot(
            x,
            changes,
            marker=marker,
            color=colour,
            label=primary["face_order"][face].capitalize(),
            linewidth=1.5,
        )
    ax.axhline(0, color="#555555", linestyle="--", linewidth=1)
    # Highlight the primary setting without treating the exploratory sweep as selection.
    primary_index = next(i for i, row in enumerate(rows) if row["regularisation"] == 0.02)
    ax.axvspan(primary_index - 0.22, primary_index + 0.22, color="#D8D8D8", alpha=0.5)
    ax.set_xticks(x, [f"{row['regularisation']:g}" for row in rows])
    ax.set_xlabel("Tested L2 penalties λ (shaded: primary)")
    ax.set_ylabel("RMSE change vs classical (%)")
    ax.legend(loc="lower right", frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.2)
    if profile.show_title:
        ax.set_title("Weaker regularisation yields only modest changes", loc="left")
    return figure


def main() -> None:
    """Export reproducible Medium PNG and print PDF pairs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--primary", type=Path, required=True)
    parser.add_argument("--sensitivity", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    primary = json.loads(args.primary.read_text(encoding="utf-8"))
    diagnostic = json.loads(args.sensitivity.read_text(encoding="utf-8"))
    if primary["fingerprints"] != diagnostic["primary_fingerprints"]:
        raise ValueError("Incompatible primary and sensitivity evidence")
    export_pair(
        args.output_dir,
        FigureMetadata(
            "holdout-benchmark",
            "The previous-day baseline has the lowest error",
            "RMSE by wall face over the same exploratory held-out day (288 five-minute "
            "observations). Both physical models use observed boundary temperatures; "
            "the neural model has the primary L2 penalty of 0.02.",
            "Grouped bars show indoor RMSE 0.170, 0.335, 0.335 and outdoor RMSE "
            "1.061, 1.326, 1.326 W/m² for previous-day, classical and neural models.",
            SOURCE,
            "empirical",
        ),
        lambda profile: benchmark(primary, profile),
        height_ratio=0.66,
    )
    export_pair(
        args.output_dir,
        FigureMetadata(
            "regularisation-sensitivity",
            "Weaker regularisation yields only modest changes",
            "Percentage difference in holdout RMSE relative to the classical model "
            "(negative is better); zero is parity. The shaded setting is the fixed "
            "primary model. Settings are spaced categorically; lines guide the eye. "
            "The same previously inspected holdout is used throughout; "
            "this diagnostic is not model selection or independent validation.",
            "At five regularisation settings, indoor and outdoor error changes "
            "relative to classical remain between minus 2.1 and plus 0.4 percent.",
            SOURCE,
            "empirical",
        ),
        lambda profile: sensitivity(primary, diagnostic, profile),
        height_ratio=0.66,
    )


if __name__ == "__main__":
    main()
