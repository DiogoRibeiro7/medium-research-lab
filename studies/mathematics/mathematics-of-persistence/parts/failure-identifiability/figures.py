"""Render publication figures directly from the prespecified numerical results."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from importlib import import_module
from pathlib import Path
from typing import Any, cast

from power import PowerPoint
from simulation import Config, History, Intervention, Observation

from medium_research.visualisation import (
    ExportableFigure,
    FigureMetadata,
    FigureProfile,
    export_pair,
)

FIGURE_IDS = ("observational-equivalence", "reset-intervention", "outcome-histories", "trial-power")
STYLES = {
    "attempt_age": ("Attempt age", "#245786", "o", "-"),
    "fixed_propensity": ("Fixed propensity", "#A45124", "D", "--"),
}


def _export(
    directory: Path,
    metadata: FigureMetadata,
    xlabel: str,
    ylabel: str,
    plot: Callable[[Any], None],
) -> None:
    """Apply the shared Medium and print profiles to the same drawing."""

    def draw(profile: FigureProfile) -> ExportableFigure:
        figure = import_module("matplotlib.figure").Figure(
            figsize=(profile.width_inches, profile.height_inches), layout="constrained"
        )
        axes = figure.add_subplot(111)
        plot(axes)
        axes.set(xlabel=xlabel, ylabel=ylabel)
        axes.grid(axis="y", alpha=0.2)
        axes.spines[["top", "right"]].set_visible(False)
        axes.legend(loc="best", frameon=False)
        if profile.show_title:
            axes.set_title(metadata.title)
        return cast(ExportableFigure, figure)

    export_pair(directory, metadata, draw, height_ratio=0.74)


def _points(
    axes: Any,
    x: Sequence[int],
    estimate: Sequence[float],
    lower: Sequence[float],
    upper: Sequence[float],
    color: str,
    marker: str,
    label: str | None = None,
) -> None:
    """Plot estimates and asymmetric pointwise intervals on a percentage scale."""
    axes.errorbar(
        x, [100 * value for value in estimate],
        yerr=[
            [100 * (value - lo) for value, lo in zip(estimate, lower, strict=True)],
            [100 * (hi - value) for value, hi in zip(estimate, upper, strict=True)],
        ],
        linestyle="none", marker=marker, markersize=6.5 if marker == "o" else 4,
        markerfacecolor="none",
        markeredgecolor=color, color=color, capsize=2, label=label,
    )


def _observation(directory: Path, config: Config, rows: Sequence[Observation]) -> None:
    """Display a single common theoretical curve and two independent simulated cohorts."""
    metadata = FigureMetadata(
        "observational-equivalence", "Different mechanisms, identical first-success law",
        f"Both models have the same exact cumulative first-success probability. "
        f"Markers use {config.trajectories:,} synthetic trajectories per mechanism; "
        f"bars show pointwise {config.confidence:.0%} Wilson intervals. "
        "Horizons within each cohort are dependent.",
        "A single rising probability curve with nearly overlapping blue circles and orange "
        "diamonds representing two distinct mechanisms.",
        "Synthetic experiment: observations.csv; exact common first-success law.", "synthetic",
    )

    def plot(axes: Any) -> None:
        x = list(range(config.horizons[-1] + 1))
        axes.plot(x, [100 * n / (config.b + n) for n in x], color="#343A40",
                  linewidth=1.5, label="Shared exact law")
        for mechanism, (label, color, marker, _) in STYLES.items():
            group = [row for row in rows if row.mechanism == mechanism]
            _points(axes, [row.horizon for row in group], [row.simulated_success for row in group],
                    [row.lower for row in group], [row.upper for row in group],
                    color, marker, label)
        axes.set_ylim(-2, 102)
        axes.set_yticks(range(0, 101, 20))

    _export(directory, metadata, "Attempts observed", "Probability of success by horizon (%)", plot)


def _intervention(directory: Path, config: Config, rows: Sequence[Intervention]) -> None:
    """Contrast the randomized reset effect conditional on previous failures."""
    n = config.primary_landmark
    group = [row for row in rows if row.landmark == n]
    primary = next(row for row in group
                   if row.mechanism == "attempt_age" and row.followup == config.primary_followup)
    metadata = FigureMetadata(
        "reset-intervention", f"Resetting after {n} failures changes only one model",
        f"Among eligible survivors randomized after {n} failures, the exact reset-minus-control "
        f"effect at {primary.followup} additional attempts is "
        f"{100 * primary.theoretical_difference:.2f} percentage points under attempt age, "
        f"versus zero under fixed propensity. The reset retains latent propensity by assumption. "
        f"Markers show simulation estimates with pointwise {config.confidence:.0%} "
        "Newcombe intervals; lines show exact model predictions at the evaluated horizons.",
        "Blue risk differences rise above zero while orange estimates remain near zero.",
        "Synthetic randomized landmark experiment: interventions.csv.", "synthetic",
    )

    def plot(axes: Any) -> None:
        axes.axhline(0, color="#888888", linewidth=0.8)
        for mechanism, (label, color, marker, style) in STYLES.items():
            selected = [row for row in group if row.mechanism == mechanism]
            x = [row.followup for row in selected]
            axes.plot(x, [100 * row.theoretical_difference for row in selected],
                      color=color, linestyle=style, linewidth=1.5, label=label)
            _points(axes, x, [row.simulated_difference for row in selected],
                    [row.difference_lower for row in selected],
                    [row.difference_upper for row in selected], color, marker)
        axes.set_xticks(config.followups)

    _export(directory, metadata, "Additional attempts", "Reset - control (percentage points)", plot)


def _history(directory: Path, config: Config, rows: Sequence[History]) -> None:
    """Separate theoretical predictions from estimates in sparsely occupied histories."""
    # A display threshold limits noisy markers, not model estimation or table inclusion.
    minimum = 100
    last = min(config.history_attempts, max(
        [3] + [row.past_successes for row in rows if row.group_n >= minimum]
    ))
    metadata = FigureMetadata(
        "outcome-histories", "Success-containing histories distinguish the models",
        f"Exact next-success probabilities after {config.history_attempts} unrestricted attempts. "
        f"The display shows 0-{last} past successes; simulation markers appear only for groups "
        f"with at least {minimum} trajectories and show pointwise {config.confidence:.0%} Wilson "
        "intervals. All history groups, including sparse and empty groups, "
        "remain in histories.csv. "
        "Predictions after success require the stated unrestricted extension "
        "of the attempt-age model.",
        "The attempt-age prediction is flat while the fixed-propensity prediction "
        "rises with the number of successes.",
        "Synthetic unrestricted-outcome experiment: histories.csv.", "synthetic",
    )

    def plot(axes: Any) -> None:
        for mechanism, (label, color, marker, style) in STYLES.items():
            group = [row for row in rows
                     if row.mechanism == mechanism and row.past_successes <= last]
            axes.plot([row.past_successes for row in group],
                      [100 * row.theoretical_next_success for row in group],
                      color=color, linestyle=style, linewidth=1.5, label=label)
            selected = [row for row in group if row.group_n >= minimum]
            # Nonempty groups have defined estimates and interval bounds.
            _points(axes, [row.past_successes for row in selected],
                    [cast(float, row.simulated_next_success) for row in selected],
                    [cast(float, row.lower) for row in selected],
                    [cast(float, row.upper) for row in selected], color, marker)
        axes.set_xticks(range(last + 1) if last <= 10 else range(0, last + 1, 5))
        axes.set_ylim(bottom=0)

    _export(directory, metadata, "Past successes", "Next-success probability (%)", plot)


def _power(directory: Path, config: Config, rows: Sequence[PowerPoint]) -> None:
    """Show approximate power and simulated rejection rates, including the null."""
    metadata = FigureMetadata(
        "trial-power", "How many randomized participants are needed?",
        f"Landmark: {config.primary_landmark} failures, {config.primary_followup} additional "
        f"attempts. Two-sided pooled score test, alpha = {1 - config.confidence:.1%}. "
        "Lines show normal-approximation rejection probabilities at the evaluated sizes; "
        f"markers show {config.power_replications:,} simulated trials per point with "
        f"{config.confidence:.0%} pointwise Wilson intervals. Under fixed propensity the "
        "rejection probability is type-I error, not power against an alternative. "
        "Sizes count eligible participants per arm, not initial enrollment.",
        "The power curve rises toward 100 percent under attempt age; the null rejection "
        "frequency remains near the nominal significance level.",
        "Synthetic power experiment: power.csv.", "synthetic",
    )

    def plot(axes: Any) -> None:
        axes.axhline(80, color="#777777", linestyle=":", linewidth=1, label="80% power target")
        for mechanism, (label, color, marker, style) in STYLES.items():
            group = [row for row in rows if row.mechanism == mechanism]
            x = [row.per_arm for row in group]
            name = "Fixed propensity (null)" if mechanism == "fixed_propensity" else label
            axes.plot(x, [100 * row.approximate_rejection_probability for row in group],
                      color=color, linestyle=style, linewidth=1.5, label=name)
            _points(axes, x, [row.simulated_rejection_probability for row in group],
                    [row.lower for row in group], [row.upper for row in group], color, marker)
        axes.set_ylim(-2, 102)
        axes.set_yticks(range(0, 101, 20))

    _export(directory, metadata, "Eligible participants per arm", "Rejection probability (%)", plot)


def write_figures(
    output: Path, config: Config, observations: Sequence[Observation],
    interventions: Sequence[Intervention], histories: Sequence[History],
    power: Sequence[PowerPoint],
) -> None:
    """Export all four figure pairs from the exact rows used for numerical evidence."""
    directory = output / "figures"
    directory.mkdir()
    _observation(directory, config, observations)
    _intervention(directory, config, interventions)
    _history(directory, config, histories)
    _power(directory, config, power)
