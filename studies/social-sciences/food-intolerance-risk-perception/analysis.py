"""Summarise published NHANES aggregates; never imply a microdata reproduction."""

import argparse
import csv
import json
import math
from dataclasses import asdict, dataclass
from decimal import Decimal
from importlib import import_module
from pathlib import Path
from typing import cast

from medium_research.visualisation import (
    ExportableFigure,
    FigureMetadata,
    FigureProfile,
    export_pair,
)

CYCLES = ("2009-2010", "2011-2012", "2013-2014")
OUTCOMES = ("coeliac", "avoidance")
DOI = "10.1001/jamainternmed.2016.5254"


@dataclass(frozen=True, slots=True)
class Estimate:
    """One published prevalence and confidence interval, in percent."""

    cycle: str
    outcome: str
    sample_n: int
    estimate_pct: float
    lower_pct: float
    upper_pct: float


def numeric(value: object, maximum: float) -> float:
    """Reject nonnumeric, nonfinite and out-of-range values."""
    if type(value) not in (int, float):
        raise ValueError("Expected a numeric value")
    number = float(cast(int | float, value))
    if not math.isfinite(number) or not 0 <= number <= maximum:
        raise ValueError("Numeric value outside its allowed range")
    return number


def load_config(
    path: Path,
) -> tuple[dict[str, object], list[Estimate], dict[str, dict[str, float]]]:
    """Read the fixed source transcription and enforce units and coverage."""
    raw: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or set(raw) != {
        "source",
        "cycles",
        "reported_p_values",
        "context_evidence",
    }:
        raise ValueError("Invalid benchmark configuration")
    source = raw["source"]
    if (
        not isinstance(source, dict)
        or source.get("doi") != DOI
        or source.get("confidence_level") != 0.95
    ):
        raise ValueError("Unexpected source or confidence level")
    cycles = raw["cycles"]
    if not isinstance(cycles, list) or len(cycles) != len(CYCLES):
        raise ValueError("Expected exactly three survey cycles")
    estimates: list[Estimate] = []
    for expected, row in zip(CYCLES, cycles, strict=True):
        if not isinstance(row, dict) or row.get("cycle") != expected:
            raise ValueError("Unexpected or duplicate survey cycle")
        sample_n = row.get("sample_n")
        if type(sample_n) is not int or sample_n <= 0:
            raise ValueError("Invalid published sample size")
        for outcome in OUTCOMES:
            values = row.get(outcome)
            if not isinstance(values, dict) or set(values) != {
                "estimate_pct",
                "lower_pct",
                "upper_pct",
            }:
                raise ValueError("Incomplete prevalence interval")
            point = numeric(values["estimate_pct"], 100)
            lower = numeric(values["lower_pct"], 100)
            upper = numeric(values["upper_pct"], 100)
            if not lower <= point <= upper:
                raise ValueError("Published interval does not contain its estimate")
            estimates.append(Estimate(expected, outcome, sample_n, point, lower, upper))
    p_values = raw["reported_p_values"]
    if not isinstance(p_values, dict) or set(p_values) != set(OUTCOMES):
        raise ValueError("Missing reported comparison probabilities")
    comparisons: dict[str, dict[str, float]] = {}
    for outcome in OUTCOMES:
        values = p_values[outcome]
        if not isinstance(values, dict) or set(values) != {"middle_vs_first", "last_vs_first"}:
            raise ValueError("Unexpected reported comparison")
        comparisons[outcome] = {key: numeric(value, 1) for key, value in values.items()}
    return cast(dict[str, object], source), estimates, comparisons


def changes(
    estimates: list[Estimate], comparisons: dict[str, dict[str, float]]
) -> dict[str, dict[str, float]]:
    """Calculate descriptive first-to-last changes, with reported P values.

    The published intervals are not sufficient to recover the survey covariance.
    No new hypothesis test or contrast interval is inferred from them.
    """
    result: dict[str, dict[str, float]] = {}
    for outcome in OUTCOMES:
        rows = [row for row in estimates if row.outcome == outcome]
        if tuple(row.cycle for row in rows) != CYCLES:
            raise ValueError("Incomplete outcome")
        start = Decimal(str(rows[0].estimate_pct))
        end = Decimal(str(rows[-1].estimate_pct))
        if start <= 0:
            raise ValueError("Relative change needs a positive baseline")
        result[outcome] = {
            "absolute_change_pp": float(end - start),
            "relative_change_pct": round(float((end / start - 1) * 100), 4),
            "last_to_first_ratio": round(float(end / start), 6),
            "reported_p_value_last_vs_first": comparisons[outcome]["last_vs_first"],
        }
    return result


def write_outputs(config: Path, output_dir: Path) -> None:
    """Write deterministic aggregate evidence without any respondent data."""
    source, estimates, comparisons = load_config(config)
    result = {
        "schema_version": 1,
        "data_kind": "published_aggregate",
        "microdata_reproduced": False,
        "source": source,
        "changes": changes(estimates, comparisons),
        "reported_p_values": comparisons,
        "limitations": [
            "The point estimates and intervals are transcribed, not independently estimated.",
            "A nonsignificant difference is not evidence of equivalent prevalence.",
            "Avoidance without identified coeliac disease is not necessarily unnecessary.",
            "The surveys do not identify social-media exposure or its causal effects.",
            "The cycle sample counts refer to the overall survey analysis.",
        ],
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "prevalence.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=list(asdict(estimates[0])),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(asdict(row) for row in estimates)
    (output_dir / "summary.json").write_text(
        json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


@dataclass(frozen=True, slots=True)
class ContextEvidence:
    """Published aggregates for two unrelated studies, with distinct denominators."""

    allergy_n: int
    allergy_intervals: tuple[tuple[float, float, float], ...]
    posts_n: int
    classified_n: int
    influencers_n: int


def load_context(path: Path) -> ContextEvidence:
    """Validate the source identifiers, intervals and integer audit counts."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    data = raw.get("context_evidence")
    if not isinstance(data, dict):
        raise ValueError("Missing context evidence")
    allergy = data.get("food_allergy_survey")
    audit = data.get("influencer_audit")
    if not isinstance(allergy, dict) or allergy.get("doi") != "10.1001/jamanetworkopen.2018.5630":
        raise ValueError("Unexpected allergy survey source")
    if not isinstance(audit, dict) or audit.get("doi") != "10.2196/95982":
        raise ValueError("Unexpected influencer audit source")
    intervals: list[tuple[float, float, float]] = []
    for key in ("self_report", "symptom_based"):
        row = allergy.get(key)
        if not isinstance(row, dict):
            raise ValueError("Missing allergy interval")
        point = numeric(row.get("estimate_pct"), 100)
        lower = numeric(row.get("lower_pct"), 100)
        upper = numeric(row.get("upper_pct"), 100)
        if not lower <= point <= upper:
            raise ValueError("Invalid allergy interval")
        intervals.append((point, lower, upper))

    def positive_count(record: dict[str, object], key: str) -> int:
        value = record.get(key)
        if type(value) is not int or value <= 0:
            raise ValueError(f"Invalid count: {key}")
        return value

    posts = positive_count(audit, "posts_n")
    classified = positive_count(audit, "classified_misinformation_n")
    influencers = positive_count(audit, "influencers_n")
    if classified > posts or influencers > posts:
        raise ValueError("Audit counts exceed the post denominator")
    return ContextEvidence(
        positive_count(allergy, "sample_n"), tuple(intervals), posts, classified, influencers
    )


def write_figures(config: Path, output_dir: Path) -> None:
    """Export the three evidence figures using only committed source aggregates."""
    _, estimates, _ = load_config(config)
    context = load_context(config)
    figure_module = import_module("matplotlib.figure")
    directory = output_dir / "figures"
    directory.mkdir()
    blue, orange, grey = "#176B87", "#B85C23", "#D5DEE3"

    benchmark = FigureMetadata(
        figure_id="nhanes-prevalence",
        title="Gluten avoidance rose while coeliac estimates fluctuated",
        caption=(
            "US NHANES participants aged six or older, 2009-2014. Points and 95% confidence "
            "intervals are the published weighted estimates, not an independent microdata "
            "analysis. Avoidance refers to people without identified coeliac disease. "
            "Reported first-to-last comparison P values: 0.001 for avoidance, 0.49 for "
            "coeliac disease. The latter is not evidence of equivalence or of a media effect."
        ),
        alt_text=(
            "Across three survey cycles, gluten avoidance without identified coeliac disease "
            "rises from 0.52% to 0.99% to 1.69%; coeliac estimates are 0.70%, 0.77%, "
            "and 0.58%. All points have the original 95% confidence intervals."
        ),
        source="Kim et al. (2016), doi:10.1001/jamainternmed.2016.5254, published table",
        data_kind="empirical",
    )

    def draw_benchmark(profile: FigureProfile) -> ExportableFigure:
        figure = figure_module.Figure(
            figsize=(profile.width_inches, profile.height_inches), layout="constrained"
        )
        ax = figure.add_subplot(111)
        for outcome, label, colour, marker, offset in (
            ("coeliac", "Coeliac disease", blue, "o", -0.06),
            ("avoidance", "Gluten avoidance without identified coeliac disease", orange, "s", 0.06),
        ):
            rows = [row for row in estimates if row.outcome == outcome]
            points = [row.estimate_pct for row in rows]
            ax.errorbar(
                [i + offset for i in range(len(rows))],
                points,
                yerr=[
                    [row.estimate_pct - row.lower_pct for row in rows],
                    [row.upper_pct - row.estimate_pct for row in rows],
                ],
                color=colour, marker=marker, capsize=3, linewidth=1.5, label=label,
            )
        ax.set_xticks(range(len(CYCLES)), CYCLES)
        ax.set_ylabel("Estimated prevalence (%)")
        ax.set_ylim(0, 3.0)
        ax.grid(axis="y", alpha=0.25)
        ax.set_axisbelow(True)
        ax.legend(loc="upper left", frameon=False, fontsize=profile.font_points - 1)
        if profile.show_title:
            ax.set_title(benchmark.title, loc="left")
        ax.set_xlabel("US NHANES | Published estimates and 95% CIs (Kim et al., 2016)")
        return cast(ExportableFigure, figure)

    export_pair(directory, benchmark, draw_benchmark, height_ratio=0.68)

    allergy = FigureMetadata(
        figure_id="food-allergy-survey",
        title="Reported food allergy and symptom-based classification",
        caption=(
            f"Weighted estimates and 95% confidence intervals from a US adult survey "
            f"(n={context.allergy_n:,}, 2015-2016). The stricter definition is based on "
            "reported symptoms, not laboratory confirmation. Neither estimate measures "
            "lactose intolerance, coeliac disease or gluten sensitivity; the difference "
            "does not establish that the remaining respondents are lying or healthy."
        ),
        alt_text=(
            "Self-reported food allergy: 19.0% (95% CI 18.5 to 19.5). Symptom-based "
            "convincing allergy: 10.8% (95% CI 10.4 to 11.1)."
        ),
        source="Gupta et al. (2019), doi:10.1001/jamanetworkopen.2018.5630",
        data_kind="empirical",
    )

    def draw_allergy(profile: FigureProfile) -> ExportableFigure:
        figure = figure_module.Figure(
            figsize=(profile.width_inches, profile.height_inches), layout="constrained"
        )
        ax = figure.add_subplot(111)
        labels = ("Self-reported", "Symptom-based\n(not confirmed)")
        for y, (_label, interval) in enumerate(zip(labels, context.allergy_intervals, strict=True)):
            point, lower, upper = interval
            ax.errorbar(
                point, y, xerr=[[point - lower], [upper - point]], fmt="o",
                color=(orange, blue)[y], capsize=4, markersize=6,
            )
            ax.annotate(f"{point:.1f}%", (upper, y), xytext=(5, 0),
                        textcoords="offset points", va="center", color="#27333D")
        ax.set_yticks(range(len(labels)), labels)
        ax.set_ylim(1.6, -0.6)
        ax.set_xlim(0, 25)
        ax.set_xlabel("US adults (%) | 95% CIs (Gupta et al., 2019)")
        ax.grid(axis="x", alpha=0.25)
        ax.set_axisbelow(True)
        if profile.show_title:
            ax.set_title(allergy.title, loc="left")
        return cast(ExportableFigure, figure)

    export_pair(directory, allergy, draw_allergy, height_ratio=0.5)

    classified_pct = 100 * context.classified_n / context.posts_n
    remaining_pct = 100 - classified_pct
    audit = FigureMetadata(
        figure_id="influencer-content-audit",
        title="Nutrition misinformation in a selected influencer sample",
        caption=(
            f"The authors classified {context.classified_n:,}/{context.posts_n:,} posts "
            f"from {context.influencers_n} purposively selected high-reach Instagram and "
            "TikTok influencers (March 2024-March 2025) as misinformation using their "
            "quality rubric. This is not a platform-wide probability sample, a count of "
            "independently verified false statements, or evidence of effects on followers. "
            "Posts not in that classification are not necessarily verified as accurate."
        ),
        alt_text=(
            f"Of {context.posts_n:,} posts in the selected sample, "
            f"{classified_pct:.1f}% were classified as misinformation and "
            f"{remaining_pct:.1f}% were not classified as misinformation."
        ),
        source="Shine et al. (2026), doi:10.2196/95982",
        data_kind="empirical",
    )

    def draw_audit(profile: FigureProfile) -> ExportableFigure:
        figure = figure_module.Figure(
            figsize=(profile.width_inches, profile.height_inches), layout="constrained"
        )
        ax = figure.add_subplot(111)
        ax.barh([0], [classified_pct], color=orange, height=0.45)
        ax.barh([0], [remaining_pct], left=classified_pct, color=grey, height=0.45)
        for x, label, colour in (
            (classified_pct / 2, f"Classified by rubric\n{classified_pct:.1f}%", "white"),
            (
                classified_pct + remaining_pct / 2,
                f"Not classified\n{remaining_pct:.1f}%",
                "#27333D",
            ),
        ):
            ax.text(x, 0, label, ha="center", va="center", color=colour, weight="bold")
        ax.set_xlim(0, 100)
        ax.set_ylim(-0.45, 0.45)
        ax.set_yticks([])
        ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
        ax.set_xlabel(
            "Misinformation classification under the study rubric\n"
            f"Selected sample: {context.posts_n:,} posts (Shine et al., 2026)"
        )
        for spine in ax.spines.values():
            spine.set_visible(False)
        if profile.show_title:
            ax.set_title(audit.title, loc="left")
        return cast(ExportableFigure, figure)

    export_pair(directory, audit, draw_audit, height_ratio=0.42)


def main() -> None:
    """Use the shared runner's configuration and output-directory interface."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    write_outputs(args.config, args.output_dir)
    write_figures(args.config, args.output_dir)


if __name__ == "__main__":
    main()

