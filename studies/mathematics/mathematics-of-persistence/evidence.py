"""Publication tables and paired figures from the persistence experiment."""

from __future__ import annotations

import csv
import math
from collections.abc import Callable, Iterable, Sequence
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING, cast

from hazards import FirstSuccessDistribution, inverse_square_eventual_success
from stopping import fixed_horizon_values, optimal_stopping

from medium_research.visualisation import (
    ExportableFigure,
    FigureMetadata,
    FigureProfile,
    export_pair,
)

if TYPE_CHECKING:
    from analysis import HorizonSummary, Scenario

TARGETS = (0.5, 0.9, 0.95, 0.99, 0.999)
LEARNING = ("constant", "additive", "relative")
DIMINISHING = ("constant", "power-half", "power-one", "power-two")
MIXTURES = ("beta-high-heterogeneity", "beta-moderate-heterogeneity", "beta-low-heterogeneity")
LABELS = {
    "constant": "Constant",
    "additive": "Additive learning",
    "relative": "Relative learning",
    "power-half": "Power 0.5",
    "power-one": "Power 1",
    "power-two": "Power 2",
    "perfect-dependence": "Perfect dependence",
    "beta-high-heterogeneity": "High heterogeneity",
    "beta-moderate-heterogeneity": "Moderate heterogeneity",
    "beta-low-heterogeneity": "Low heterogeneity",
}
FIGURE_IDS = (
    "learning", "diminishing-returns", "log-survival",
    "heterogeneity", "survivorship-selection", "optimal-stopping",
)


def _write_csv(
    path: Path, header: Sequence[str], rows: Iterable[Sequence[object]]
) -> None:
    """Write a deterministic, platform-independent table."""
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def eventual_success(scenario: Scenario) -> float:
    """Return exact infinite-horizon success for the declared model families.

    This is not inferred by extrapolating their finite simulated horizons.
    """
    if scenario.name == "power-two":
        return inverse_square_eventual_success(0.01)
    if scenario.name == "perfect-dependence":
        return 0.01
    if scenario.name in LABELS:
        return 1.0
    raise ValueError(f"Unknown scenario: {scenario.name}")


def write_tables(directory: Path, cases: Sequence[Scenario]) -> None:
    """Export finite threshold searches and exact eventual-success benchmarks."""
    rows: list[tuple[object, ...]] = []
    for case in cases:
        distribution = FirstSuccessDistribution(case.hazards)
        limit = eventual_success(case)
        for target in TARGETS:
            hit = distribution.quantile(target)
            if hit is not None:
                status = "reached"
            elif target >= limit:
                status = "unattainable"
            else:
                status = "beyond-search-horizon"
            rows.append((case.name, target, hit, distribution.horizon, limit, status))
    _write_csv(
        directory / "thresholds.csv",
        ("scenario", "target", "first_attempt", "search_horizon", "eventual_success", "status"),
        rows,
    )
    decisions: list[tuple[object, ...]] = []
    for case in cases:
        hazards = case.hazards[:100]
        for cost in (0.5, 1.0, 2.0, 5.0):
            reward = 100.0
            policy = optimal_stopping(hazards, reward, cost)
            values = fixed_horizon_values(hazards, reward, cost)
            for attempt, value in enumerate(values):
                decisions.append(
                    (case.name, reward, cost, attempt, value,
                     policy.attempt_limit, policy.initial_value)
                )
    _write_csv(
        directory / "stopping.csv",
        ("scenario", "reward", "cost", "cutoff", "expected_utility",
         "optimal_cutoff", "optimal_utility"),
        decisions,
    )


def _export_lines(
    directory: Path,
    figure_id: str,
    title: str,
    caption: str,
    alt: str,
    ylabel: str,
    curves: Sequence[tuple[str, Sequence[float], Sequence[float]]],
    *,
    probability_axis: bool = False,
) -> None:
    """Draw the same reviewed curves for Medium and print."""
    metadata = FigureMetadata(
        figure_id, title, caption, alt,
        "Analytical conditional probability models; no external data.", "theoretical",
    )

    def draw(profile: FigureProfile) -> ExportableFigure:
        figure = import_module("matplotlib.figure").Figure(
            figsize=(profile.width_inches, profile.height_inches), layout="constrained"
        )
        axes = figure.add_subplot(111)
        for index, (label, x, y) in enumerate(curves):
            axes.plot(
                x, y, label=label, linewidth=1.6, linestyle=("-", "--", "-.", ":")[index % 4]
            )
        axes.set(xlabel="Attempts", ylabel=ylabel)
        if probability_axis:
            axes.set_ylim(0, 100)
        axes.grid(alpha=0.2)
        axes.legend(loc="best")
        if profile.show_title:
            axes.set_title(title)
        return cast(ExportableFigure, figure)

    export_pair(directory, metadata, draw, height_ratio=0.68)


def _selection_figure(directory: Path, summaries: Sequence[HorizonSummary]) -> None:
    """Contrast the same latent population before and after outcome selection."""
    final = max(row.horizon for row in summaries)
    selected = {
        row.scenario: row for row in summaries if row.horizon == final and row.scenario in MIXTURES
    }
    metadata = FigureMetadata(
        "survivorship-selection",
        f"Who succeeds by attempt {final}?",
        "Mean latent propensity in the full, successful and right-censored populations.",
        "Grouped bars show higher mean propensities among successful people in beta mixtures.",
        "Analytical conditional means; selected groups are defined by synthetic outcomes.",
        "theoretical",
    )

    def draw(profile: FigureProfile) -> ExportableFigure:
        figure = import_module("matplotlib.figure").Figure(
            figsize=(profile.width_inches, profile.height_inches), layout="constrained"
        )
        axes = figure.add_subplot(111)
        for index, (label, attribute) in enumerate((
            ("Full population", "theoretical_population_propensity"),
            ("Successful", "theoretical_success_propensity"),
            ("Right-censored", "theoretical_censored_propensity"),
        )):
            values = [getattr(selected[name], attribute) for name in MIXTURES]
            if any(value is None for value in values):
                raise ValueError("Missing mixture selection benchmark")
            axes.bar(
                [k + (index - 1) * 0.25 for k in range(len(MIXTURES))],
                [100 * float(value) for value in values],
                width=0.25, label=label,
            )
        axes.set(
            ylabel="Mean latent propensity (%)", xticks=list(range(len(MIXTURES))),
            xticklabels=["High", "Moderate", "Low"], xlabel="Population heterogeneity",
        )
        axes.legend(loc="best")
        axes.grid(axis="y", alpha=0.2)
        if profile.show_title:
            axes.set_title(metadata.title)
        return cast(ExportableFigure, figure)

    export_pair(directory, metadata, draw, height_ratio=0.72)


def write_figures(
    directory: Path, cases: Sequence[Scenario], summaries: Sequence[HorizonSummary]
) -> None:
    """Render six publication figures from the same analytical evidence."""
    directory.mkdir()
    distributions = {case.name: FirstSuccessDistribution(case.hazards) for case in cases}
    hazards = {case.name: case.hazards for case in cases}

    def curves(
        names: Sequence[str], transform: Callable[[FirstSuccessDistribution], Sequence[float]]
    ) -> list[tuple[str, Sequence[float], Sequence[float]]]:
        return [
            (LABELS[name], list(range(distributions[name].horizon + 1)),
             transform(distributions[name]))
            for name in names
        ]

    def percentage(distribution: FirstSuccessDistribution) -> list[float]:
        return [100 * value for value in distribution.cumulative_success]

    _export_lines(
        directory, "learning", "Persistence and learning",
        "Cumulative success under three different conditional hazard paths.",
        "Additive learning raises cumulative success faster than relative or constant hazards.",
        "Probability of success (%)", curves(LEARNING, percentage), probability_axis=True,
    )
    _export_lines(
        directory, "diminishing-returns", "When repeated attempts lose their value",
        "The power-law hazards decrease from the same initial probability.",
        "The constant model rises rapidly while decreasing hazards accumulate success slowly.",
        "Probability of success (%)", curves(DIMINISHING, percentage), probability_axis=True,
    )
    _export_lines(
        directory, "log-survival", "The probability of remaining unsuccessful",
        "Base-10 log survival preserves differences hidden by rounding cumulative success.",
        "Log survival curves compare constant and declining hazards over the attempt horizon.",
        "log10 probability of no success",
        curves(DIMINISHING, lambda d: [value / math.log(10) for value in d.log_survival]),
    )
    _export_lines(
        directory, "heterogeneity", "The same mean is not the same chance",
        "Three beta mixtures and independent attempts share a 1% marginal propensity.",
        "Cumulative success falls with greater heterogeneity and with perfect dependence.",
        "Probability of success (%)",
        curves(("constant", *MIXTURES, "perfect-dependence"), percentage),
        probability_axis=True,
    )
    _selection_figure(directory, summaries)
    stopping_curves: list[tuple[str, Sequence[float], Sequence[float]]] = []
    for name in LEARNING:
        values = fixed_horizon_values(hazards[name][:100], 100, 2)
        stopping_curves.append((LABELS[name], list(range(len(values))), values))
    _export_lines(
        directory, "optimal-stopping", "When is another attempt worth the cost?",
        "Expected net utility by committed cutoff, reward 100 and cost 2 per attempt.",
        "Constant attempts lose utility while learning can justify initially costly attempts.",
        "Expected net utility", stopping_curves,
    )
