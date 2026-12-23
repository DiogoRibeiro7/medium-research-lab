"""Render the frozen study through the shared UltraPlot publication exporter.

Every empirical figure consumes the committed confirmation report or the
hash-verified illustrative forecast. Rendering never trains models, accesses
raw data, runs a bootstrap, or changes the scientific analysis.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Any

import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from numpy.typing import NDArray

from medium_research import visualisation
from medium_research.visualisation import (
    HOUSE_PALETTE,
    HOUSE_TEXT,
    HOUSE_TEXT_SECONDARY,
    FigureMetadata,
    FigureProfile,
    export_pair,
    house_axes,
    house_figure,
    house_title,
)

STUDY = Path(__file__).resolve().parent
Array = NDArray[np.float64]
COUNTRIES = ("FR", "ES", "IT", "DE")
SEASONS = ("DJF", "MAM", "JJA", "SON")
COOP, IND, RIDGE, _, JOINT, MATCH = HOUSE_PALETTE
GREY = "#777777"
LIGHT = "#c7c7c7"
DARK = HOUSE_TEXT
METHOD_STYLES = {
    "cooperative": (COOP, "o", "-"),
    "independent": (IND, "s", "--"),
    "compute-matched-independent": (MATCH, "^", "-."),
    "joint-fusion": (JOINT, "D", ":"),
    "ridge": (RIDGE, "d", "--"),
    "weekly_naive": (GREY, "x", ":"),
    "daily_naive": (LIGHT, "x", ":"),
    "single": (GREY, "v", "-"),
    "wide-single": (LIGHT, "P", "-"),
    "alternating-zero": (IND, "s", "--"),
}
LABELS = {
    "cooperative": "Cooperative",
    "independent": "Independent",
    "compute-matched-independent": "Compute-matched ind.",
    "joint-fusion": "Joint fusion",
    "ridge": "Ridge",
    "weekly_naive": "Weekly naive",
    "daily_naive": "Daily naive",
    "single": "Single CNN",
    "wide-single": "Wider single CNN",
    "alternating-zero": "Alternating zero-transfer",
}
CORE = ("independent", "cooperative", "compute-matched-independent", "ridge", "weekly_naive")
SMALL_CONTRASTS = ("independent", "compute-matched-independent", "joint-fusion")
RESEARCH_SOURCE = (
    "Fraunhofer ISE Energy-Charts hourly load; frozen 2024-2025 confirmation, "
    "confirmation-results.json; data registry pinned in raw-contract.json."
)


def sha256(path: Path) -> str:
    """Hash the exact bytes for provenance receipts."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    payload: dict[str, Any] = json.loads(path.read_bytes())
    return payload


def load_evidence(study: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Fail closed on changed science or illustrative forecast provenance."""
    report_path = study / "confirmation-results.json"
    report = read_json(report_path)
    if (
        not report["holdout_scored"]
        or report["model_runs"] != 70
        or report["metadata"]["test"] != {"complete_days": 705, "rejected_days": 26}
        or sha256(study / "confirmation-plan.json") != report["confirmation_plan_sha256"]
        or sha256(study / "confirmation_analysis.py") != report["analysis_sha256"]
        or sha256(study / "confirmation.py") != report["metadata"]["runner_sha256"]
    ):
        raise ValueError("unexpected frozen confirmation identity")
    for filename, digest in report["evidence_sha256"].items():
        if Path(filename).name != filename:
            raise ValueError("unsafe evidence filename")
        if sha256(study / "evidence" / "confirmation" / filename) != digest:
            raise ValueError(f"paired evidence changed: {filename}")
    if set(report["scores"]) != set(LABELS):
        raise ValueError("missing or unexpected benchmark")
    for name in LABELS:
        score = report["scores"][name]
        values = [score["mean_nmae"], *score["horizon_nmae"]]
        if len(values) != 25 or any(not math.isfinite(x) or x < 0 for x in values):
            raise ValueError(f"invalid scores: {name}")
    example = read_json(study / "evidence" / "example-forecast.json")
    receipt = read_json(study / "evidence" / "confirmation" / "seed-00.json")
    if (
        example["report_sha256"] != sha256(report_path)
        or example["seed"] != 0
        or example["origin_utc"] != "2024-01-01"
        or example["countries"] != list(COUNTRIES)
        or example["utc_hours"] != list(range(24))
        or example["unit"] != "MW"
    ):
        raise ValueError("unexpected example identity or geometry")
    for name in ("cooperative", "compute-matched-independent"):
        if (
            example["full_test_prediction_sha256"][name]
            != receipt["runs"][name]["prediction_sha256"]
        ):
            raise ValueError(f"unverified example predictions: {name}")
    if set(example["values"]) != {"actual", "ridge", "cooperative", "compute-matched-independent"}:
        raise ValueError("invalid example series")
    for name, values in example["values"].items():
        array = np.asarray(values, dtype=np.float64)
        if array.shape != (24, 4) or not np.isfinite(array).all():
            raise ValueError(f"invalid example series: {name}")
    # The excerpt must also reproduce the committed origin loss, not merely cite a hash.
    scales = np.asarray(
        [report["metadata"]["training_scales_mw"][country] for country in COUNTRIES],
        dtype=np.float64,
    )
    actual = np.asarray(example["values"]["actual"], dtype=np.float64)
    directory = study / "evidence" / "confirmation"
    for filename, names in (
        ("baselines.csv", ("ridge",)),
        ("seed-00.csv", ("cooperative", "compute-matched-independent")),
    ):
        with (directory / filename).open(encoding="utf-8", newline="") as stream:
            row = next(csv.DictReader(stream))
        if row["origin_utc"] != example["origin_utc"]:
            raise ValueError("example does not use the first eligible origin")
        for name in names:
            prediction = np.asarray(example["values"][name], dtype=np.float64)
            loss = float(np.mean(np.abs(prediction - actual) / scales))
            if not math.isclose(loss, float(row[name]), rel_tol=0, abs_tol=1e-12):
                raise ValueError(f"example daily loss differs from receipt: {name}")
    return report, example


def pct(values: Any) -> Array:
    """Convert dimensionless normalized MAE to percentage points exactly once."""
    return np.asarray(values, dtype=np.float64) * 100.0


def score_pct(report: dict[str, Any], method: str) -> float:
    return float(report["scores"][method]["mean_nmae"]) * 100.0


def line_style(method: str) -> dict[str, Any]:
    color, marker, linestyle = METHOD_STYLES[method]
    return {
        "color": color,
        "marker": marker,
        "linestyle": linestyle,
        "linewidth": 1.6,
        "markersize": 3.8,
        "label": LABELS[method],
    }


def diagram(profile: FigureProfile) -> Any:
    """Draw the bidirectional alternating feature mechanism, not the paper's model."""
    fig, ax = house_figure(profile)
    ax.set_axis_off()
    ax.set_xlim(-2.2, 102.2)
    ax.set_ylim(0, 100)

    def block(
        x: float,
        y: float,
        width: float,
        height: float,
        label: str,
        color: str,
        dashed: bool = False,
    ) -> None:
        ax.add_patch(
            FancyBboxPatch(
                (x, y),
                width,
                height,
                boxstyle="round,pad=0.4,rounding_size=1.3",
                facecolor="white",
                edgecolor=color,
                linewidth=1.6,
                linestyle="--" if dashed else "-",
                zorder=2,
            )
        )
        ax.text(
            x + width / 2,
            y + height / 2,
            label,
            ha="center",
            va="center",
            color=DARK,
            fontsize=profile.font_points - 0.3,
            zorder=3,
        )

    def arrow(
        start: tuple[float, float], end: tuple[float, float], color: str, dashed: bool = False
    ) -> None:
        ax.add_patch(
            FancyArrowPatch(
                start,
                end,
                arrowstyle="-|>",
                mutation_scale=10,
                linewidth=1.3,
                color=color,
                linestyle="--" if dashed else "-",
                shrinkA=1,
                shrinkB=1,
                zorder=1,
            )
        )

    # One active branch is drawn at a time; the partner is evaluation-only.
    for y, active, frozen in ((68.0, "A", "B"), (23.0, "B", "A")):
        ax.text(
            0,
            y + 22,
            f"Block {active} active",
            fontsize=profile.font_points,
            color=COOP,
            weight="bold",
            va="center",
        )
        block(0, y, 22, 14, "Same 168 h\nload history", GREY)
        block(30, y + 6, 24, 13, f"Encoder {active}\ntrainable", COOP)
        block(30, y - 10, 24, 13, f"Encoder {frozen}\nfrozen", GREY, True)
        block(63, y, 17, 14, f"Head {active}\n+ calendar", COOP)
        block(86, y, 14, 14, "24 x 4\nforecast", COOP)
        arrow((22, y + 7), (30, y + 12.5), GREY)
        arrow((22, y + 7), (30, y - 3.5), GREY)
        arrow((54, y + 12.5), (63, y + 9.5), COOP)
        arrow((54, y - 3.5), (63, y + 4), GREY, True)
        arrow((80, y + 7), (86, y + 7), COOP)
    ax.text(
        0,
        51,
        "Swap roles after one active epoch; frozen embedding has no gradient.",
        fontsize=profile.font_points - 0.7,
        color=HOUSE_TEXT_SECONDARY,
    )
    ax.text(
        0,
        3,
        "Inference: both encoders and heads; average the two forecasts.",
        fontsize=profile.font_points - 0.3,
        color=DARK,
    )
    return house_title(fig, profile, "Alternating feature exchange in a temporal CNN pair")


def benchmark(profile: FigureProfile, report: dict[str, Any]) -> Any:
    """Show every frozen method on a zero-based, common error scale."""
    fig, ax = house_figure(profile)
    ordered = sorted(LABELS, key=lambda method: score_pct(report, method), reverse=True)
    values = [score_pct(report, key) for key in ordered]
    colors = [
        METHOD_STYLES[key][0]
        if key
        in (
            "cooperative",
            "ridge",
            "compute-matched-independent",
            "independent",
            "alternating-zero",
        )
        else LIGHT
        for key in ordered
    ]
    ax.barh(list(range(len(ordered))), values, color=colors, width=0.65)
    ax.set_yticks(range(len(ordered)), [LABELS[key] for key in ordered])
    ax.set_xlim(0, 7.6)
    ax.set_xlabel("Held-out nMAE (%) — lower is better")
    house_axes(ax, "x")
    for i, value in enumerate(values):
        ax.text(
            value + 0.10,
            i,
            f"{value:.2f}",
            va="center",
            fontsize=profile.font_points - 0.2,
            color=DARK,
        )
    return house_title(fig, profile, "Ridge and weekly naive beat all seven CNNs")


def contrasts(profile: FigureProfile, report: dict[str, Any]) -> Any:
    """Plot all four contrasts with explicit separate ranges for ridge and CNNs."""
    fig, axes = house_figure(profile, nrows=2, hratios=(3, 1))
    colors = {7: GREY, 28: COOP, 56: MATCH}
    offsets = {7: -0.18, 28: 0.0, 56: 0.18}
    for ax, methods, xlim in (
        (axes[0], SMALL_CONTRASTS, (-0.12, 0.18)),
        (axes[1], ("ridge",), (0.0, 3.0)),
    ):
        ax.axvline(0, color=GREY, linewidth=1, linestyle="--", zorder=0)
        for i, key in enumerate(methods):
            row = report["contrasts"][key]
            point = 100.0 * row["mean_difference"]
            for block in (7, 28, 56):
                interval = row["intervals"][str(block)]
                low, high = 100.0 * interval["lower"], 100.0 * interval["upper"]
                y = i + offsets[block]
                ax.plot([low, high], [y, y], color=colors[block], linewidth=2)
                ax.scatter(
                    [point],
                    [y],
                    color=colors[block],
                    marker="o",
                    s=22 if block == 28 else 11,
                    zorder=3,
                )
        ax.set_yticks(range(len(methods)), [LABELS[key] for key in methods])
        ax.set_ylim(len(methods) - 0.5, -0.5)
        ax.set_xlim(*xlim)
        house_axes(ax, "x")
    axes[0].set_xlabel("Cooperative minus comparator (percentage points)")
    axes[1].set_xlabel("Same contrast; separate ridge scale (percentage points)")
    handles = [
        Line2D(
            [0],
            [0],
            color=colors[b],
            linewidth=2,
            marker="o",
            label=f"{b} days" + (" (main)" if b == 28 else ""),
        )
        for b in (7, 28, 56)
    ]
    axes[0].legend(
        handles=handles,
        loc="upper center",
        bbox_to_anchor=(0.5, 1.27),
        ncol=3,
        frameon=False,
        handlelength=1.6,
        columnspacing=0.8,
    )
    return house_title(fig, profile, "Cooperation loses its advantage at similar compute")


def seed_effects(profile: FigureProfile, report: dict[str, Any]) -> Any:
    """Distinguish between-seed heterogeneity from temporal bootstrap uncertainty."""
    fig, ax = house_figure(profile)
    ax.axhline(0, color=GREY, linewidth=1, linestyle="--")
    for key, offset in (("independent", -0.11), ("compute-matched-independent", 0.11)):
        row = report["contrasts"][key]
        color, marker, _ = METHOD_STYLES[key]
        wins = row["cooperative_better_seeds"]
        ax.scatter(
            np.arange(10) + offset,
            pct(row["seed_differences"]),
            color=color,
            marker=marker,
            s=35,
            label=f"vs {LABELS[key]} ({wins}/10 wins)",
        )
        ax.axhline(100.0 * row["mean_difference"], linewidth=1.1, color=color, linestyle=":")
    ax.set_xticks(range(10))
    ax.set_xlabel("Paired confirmation seed")
    ax.set_ylabel("Coop minus comparator (pp)")
    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, 1.19),
        ncol=2,
        frameon=False,
        fontsize=profile.font_points - 0.5,
        columnspacing=0.8,
    )
    house_axes(ax)
    return house_title(fig, profile, "The small mean effect varies substantially by seed")


def compute_tradeoff(profile: FigureProfile, report: dict[str, Any]) -> Any:
    """Compare estimated layer MACs, not measured equal wall-clock budgets."""
    fig, ax = house_figure(profile)
    score = report["scores"]
    methods = (
        "single",
        "independent",
        "cooperative",
        "joint-fusion",
        "wide-single",
        "compute-matched-independent",
    )
    offsets = {
        "single": (7, 17),
        "independent": (0, 13),
        "cooperative": (4, 12),
        "joint-fusion": (-6, -17),
        "wide-single": (5, 10),
        "compute-matched-independent": (5, -20),
    }
    for key in methods:
        x = score[key]["approx_training_macs"] / 1e9
        y = score_pct(report, key)
        color, marker, _ = METHOD_STYLES[key]
        ax.scatter([x], [y], s=40, color=color, marker=marker, zorder=3)
        label = "Independent / zero" if key == "independent" else LABELS[key]
        dx, dy = offsets[key]
        ax.annotate(
            label,
            (x, y),
            xytext=(dx, dy),
            textcoords="offset points",
            ha="right" if dx < 0 else ("center" if dx == 0 else "left"),
            va="center",
            fontsize=profile.font_points - 0.7,
            color=DARK,
        )
    for key in ("weekly_naive", "ridge"):
        y = score_pct(report, key)
        ax.axhline(y, linestyle="--", color=METHOD_STYLES[key][0], linewidth=1.5)
        ax.text(
            32,
            y + 0.045,
            f"{LABELS[key]} reference: {y:.2f}%",
            fontsize=profile.font_points - 0.5,
            va="bottom",
            color=METHOD_STYLES[key][0],
        )
    ax.set_xlim(25, 300)
    ax.set_ylim(3.35, 6.85)
    ax.set_xlabel("Estimated training MACs (billions)")
    ax.set_ylabel("Held-out nMAE (%)")
    house_axes(ax)
    return house_title(fig, profile, "More training compute did not buy superior accuracy")


def groups(profile: FigureProfile, report: dict[str, Any]) -> Any:
    """Show country and season results as descriptive, equally scaled dot plots."""
    fig, axes = house_figure(profile, nrows=2)
    offsets = np.linspace(-0.25, 0.25, len(CORE))
    for panel, ax, categories, field in (
        ("Country", axes[0], COUNTRIES, "country_nmae"),
        ("Season", axes[1], SEASONS, "season_nmae"),
    ):
        for method, offset in zip(CORE, offsets, strict=True):
            values = report["scores"][method][field]
            selected = (
                [values[key] for key in categories]
                if field == "country_nmae"
                else [values[key]["nmae"] for key in categories]
            )
            color, marker, _ = METHOD_STYLES[method]
            ax.scatter(
                np.arange(len(categories)) + offset,
                pct(selected),
                color=color,
                marker=marker,
                s=28,
                label=LABELS[method],
            )
        ax.set_xticks(range(len(categories)), categories)
        ax.set_xlim(-0.48, 3.48)
        ax.set_ylim(2, 8)
        ax.set_ylabel("nMAE (%)")
        ax.set_title(panel, loc="left")
        house_axes(ax)
    axes[0].legend(
        loc="upper center",
        bbox_to_anchor=(0.5, 1.35),
        ncol=3,
        frameon=False,
        fontsize=profile.font_points - 0.8,
        columnspacing=0.7,
    )
    return house_title(fig, profile, "Country and seasonal error patterns")


def horizon(profile: FigureProfile, report: dict[str, Any]) -> Any:
    """Use lead-hour scores from the fixed full test period, not an example day."""
    fig, ax = house_figure(profile)
    for method in CORE:
        style = line_style(method)
        style.pop("marker")
        ax.plot(np.arange(24), pct(report["scores"][method]["horizon_nmae"]), **style)
    ax.set_xticks([0, 4, 8, 12, 16, 20, 23])
    ax.set_xlim(0, 23)
    ax.set_xlabel("Forecast hour (UTC, 00-23)")
    ax.set_ylabel("Held-out nMAE (%)")
    house_axes(ax)
    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, 1.23),
        ncol=3,
        frameon=False,
        fontsize=profile.font_points - 0.5,
        columnspacing=0.7,
    )
    return house_title(fig, profile, "Forecast errors vary by time of day")


def example_day(profile: FigureProfile, example: dict[str, Any]) -> Any:
    """Render the earliest eligible day and seed zero without picking by accuracy."""
    fig, axes = house_figure(profile, nrows=2, ncols=2, sharex=True)
    hours = np.arange(24)
    for i, ax in enumerate(axes):
        actual = np.asarray(example["values"]["actual"], dtype=np.float64)[:, i] / 1000.0
        ax.plot(hours, actual, label="Observed", color=DARK, linewidth=2.1)
        for method in ("cooperative", "compute-matched-independent", "ridge"):
            style = line_style(method)
            style.pop("marker")
            values = np.asarray(example["values"][method], dtype=np.float64)[:, i] / 1000.0
            ax.plot(hours, values, **style)
        ax.set_title(COUNTRIES[i], loc="left")
        ax.set_ylabel("Load (GW)")
        ax.set_xlim(0, 23)
        ax.set_xticks([0, 6, 12, 18, 23])
        if i >= 2:
            ax.set_xlabel("Hour (UTC)")
        house_axes(ax)
    axes[0].legend(
        loc="upper center",
        bbox_to_anchor=(1.03, 1.4),
        ncol=2,
        frameon=False,
        fontsize=profile.font_points - 0.8,
        columnspacing=0.8,
    )
    return house_title(fig, profile, f"Illustrative forecast: {example['origin_utc']} (seed 0)")


@dataclass(frozen=True)
class FigureSpec:
    """The rendering callback and its editorial metadata."""

    metadata: FigureMetadata
    draw: Callable[[FigureProfile], Any]
    ratio: float


def make_specs(report: dict[str, Any], example: dict[str, Any]) -> tuple[FigureSpec, ...]:
    """Describe each figure in reading order, with scientific captions and alt text."""
    return (
        FigureSpec(
            FigureMetadata(
                "alternating-feature-exchange",
                "Alternating feature exchange",
                "The active CNN consumes its own embedding and a frozen partner embedding of "
                "the same history. Roles swap after one epoch; two heads are averaged at "
                "inference. "
                "Conceptual adaptation, not the original Co-DeepNet architecture.",
                "Two alternating training blocks show active and frozen encoders receiving "
                "the same "
                "load history, feeding the active head with calendar features.",
                "Study MODEL-CONTRACT.md and confirmation-plan.json.",
                "theoretical",
            ),
            diagram,
            0.69,
        ),
        FigureSpec(
            FigureMetadata(
                "heldout-benchmark",
                "Held-out benchmark",
                "All ten frozen methods on 705 complete 2024-2025 daily origins. Neural scores are "
                "means over ten paired seeds. Ridge is best; weekly naive beats every CNN. "
                "The alternating-zero control exactly equals the independent pair.",
                "Horizontal zero-based bars, ranging from ridge at 3.71% to daily naive at 6.61%; "
                "cooperative at 6.15% versus independent at 6.21%.",
                RESEARCH_SOURCE,
                "empirical",
            ),
            lambda profile: benchmark(profile, report),
            0.83,
        ),
        FigureSpec(
            FigureMetadata(
                "paired-block-contrasts",
                "Paired bootstrap contrasts",
                "Cooperative minus comparator nMAE (percentage points). 95% percentile moving "
                "calendar-block intervals (2,000 replicates each; 28 days main, 7 and 56 "
                "sensitivity). "
                "Negative favours cooperation. Conditional on the fixed fitted seeds; secondary "
                "contrasts are unadjusted. Ridge uses a separate horizontal scale.",
                "The independent comparison is negative, while compute-matched independent, joint "
                "fusion and ridge comparisons are positive at each block length.",
                RESEARCH_SOURCE,
                "empirical",
            ),
            lambda profile: contrasts(profile, report),
            0.77,
        ),
        FigureSpec(
            FigureMetadata(
                "paired-seed-effects",
                "Paired seed variation",
                "Each marker is one paired seed's test contrast. Dotted lines show ten-seed means; "
                "six equal-update and three approximately compute-matched comparisons favour "
                "cooperation. Seed variation is distinct from temporal bootstrap uncertainty.",
                "Ten paired seed differences on both sides of zero, with the cooperative "
                "mean below zero at equal updates, but above zero at similar estimated compute.",
                RESEARCH_SOURCE,
                "empirical",
            ),
            lambda profile: seed_effects(profile, report),
            0.61,
        ),
        FigureSpec(
            FigureMetadata(
                "accuracy-compute-tradeoff",
                "Accuracy versus compute",
                "Estimated training layer MACs, not measured FLOPs or wall-clock costs. "
                "Independent/zero-transfer coincide. Fourteen independent epochs approximate the "
                "cooperative ten-epoch budget with 5.3% higher estimated MACs. Ridge and weekly "
                "naive "
                "are accuracy-only references because their training MACs were not estimated.",
                "CNN scatter plot with the cooperative point right of equal-update independent; "
                "the compute-matched independent point has lower error. Ridge and weekly naive "
                "horizontal references lie below CNNs.",
                RESEARCH_SOURCE,
                "empirical",
            ),
            lambda profile: compute_tradeoff(profile, report),
            0.68,
        ),
        FigureSpec(
            FigureMetadata(
                "country-season-diagnostics",
                "Country and seasonal diagnostics",
                "Descriptive seed-mean nMAE in FR, ES, IT and DE and meteorological seasons "
                "(172 DJF, 175 MAM, 184 JJA and 174 SON origins). No subgroup significance claim.",
                "Five methods shown as grouped dots for four countries and seasons; cooperative "
                "is slightly below independent throughout, while compute-matched independent "
                "is lower.",
                RESEARCH_SOURCE,
                "empirical",
            ),
            lambda profile: groups(profile, report),
            0.84,
        ),
        FigureSpec(
            FigureMetadata(
                "hourly-error-profile",
                "Hour-of-day error profile",
                "nMAE by forecast hour (00-23 UTC), equally weighted over countries and eligible "
                "origins, and over the ten seeds for CNNs. Descriptive, not pointwise intervals.",
                "Five error profiles over 24 forecast hours, showing lower ridge error and "
                "time-of-day variation.",
                RESEARCH_SOURCE,
                "empirical",
            ),
            lambda profile: horizon(profile, report),
            0.61,
        ),
        FigureSpec(
            FigureMetadata(
                "illustrative-day-forecast",
                "Illustrative day forecast",
                "The earliest eligible UTC origin, 1 January 2024, and seed 0 were chosen without "
                "using errors. All three model series use frozen fits; the two neural full-test "
                "prediction hashes match the original receipts. Observed hourly means are in GW; "
                "each panel has its own vertical range. "
                "New Year's Day is illustrative, not representative evidence.",
                "Four panels of observed and forecast electricity load in GW for France, Spain, "
                "Italy and Germany, 24 hourly values each.",
                RESEARCH_SOURCE + " See evidence/example-forecast.json; CC BY 4.0.",
                "empirical",
            ),
            lambda profile: example_day(profile, example),
            0.83,
        ),
    )


def render(study: Path, output: Path) -> None:
    """Render both publication media and bind them to immutable evidence."""
    report, example = load_evidence(study)
    output.mkdir(parents=True, exist_ok=False)
    artifacts = {}
    for spec in make_specs(report, example):
        path = export_pair(
            output, spec.metadata, spec.draw, height_ratio=spec.ratio, backend="ultraplot"
        )
        for file in sorted(path.iterdir()):
            artifacts[file.relative_to(output).as_posix()] = {
                "sha256": sha256(file),
                "bytes": file.stat().st_size,
            }
    exporter_path = visualisation.__file__
    if exporter_path is None:
        raise RuntimeError("cannot identify shared exporter")
    manifest = {
        "schema_version": 1,
        "report_sha256": sha256(study / "confirmation-results.json"),
        "example_sha256": sha256(study / "evidence" / "example-forecast.json"),
        "renderer_sha256": sha256(Path(__file__)),
        "shared_exporter_sha256": sha256(Path(exporter_path)),
        "runtime_versions": {name: version(name) for name in ("matplotlib", "ultraplot", "numpy")},
        "artifacts": artifacts,
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    render(STUDY, args.output)


if __name__ == "__main__":
    main()
