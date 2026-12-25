"""Generate the three publication figures from the reviewed RCAEval aggregate outputs."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from dataclasses import dataclass
from functools import partial
from importlib.metadata import version
from pathlib import Path
from typing import Any

from medium_research.visualisation import (
    HOUSE_PALETTE,
    FigureMetadata,
    FigureProfile,
    export_pair,
    house_axes,
    house_figure,
    house_title,
)

STUDY = Path(__file__).resolve().parent
BENCHMARK_COMMIT = "71b861d9185522f513b0ce11c28e9fc24337692c"
SOURCE = (
    "Pham et al., RCAEval RE2-OB (90 cases; DOI 10.5281/zenodo.14590730). "
    f"Medium Research Lab benchmark commit {BENCHMARK_COMMIT}."
)
INPUTS = {
    "results/summary.csv": "6b0487f788180bd0723394c8bac0c18ace50584a4520a425096438c1bf064a17",
    "results/paired.csv": "0f3adb101433538d1103702221f9efefba5f2558117f38c7e4660bbc1b3cfee5",
    "results/by_fault.csv": "004fa1272cae9f7efa60b76ddb6732ca226dd4ccbdb3a7d6d1df2fdce84eeb17",
    "source-lock.json": "adedca71f4fd0bd361a460538ba5c4e350f42946808706569e4a8ed058995477",
}
HORIZONS = (30, 120, 300)
METHODS = ("fusion", "metrics", "traces", "logs", "random")
FAULTS = ("cpu", "disk", "mem", "socket", "delay", "loss")
NAMES = {
    "fusion": "Combined",
    "metrics": "Metrics",
    "traces": "Traces",
    "logs": "Logs",
    "random": "Random",
}
FAULT_LABELS = {
    "cpu": "CPU",
    "disk": "Disk",
    "mem": "Memory",
    "socket": "Socket",
    "delay": "Delay",
    "loss": "Loss",
}


@dataclass(frozen=True)
class Scores:
    """Expected tie-averaged performance (proportions)."""

    top1: float
    top3: float
    mrr: float


@dataclass(frozen=True)
class Interval:
    """Paired fusion-minus-metrics contrast in proportion units."""

    difference: float
    lower: float
    upper: float


@dataclass(frozen=True)
class Evidence:
    """Only reviewed aggregate tables, never event payloads or case labels."""

    summary: dict[tuple[int, str], Scores]
    paired: dict[tuple[int, str], Interval]
    by_fault: dict[tuple[int, str, str], Scores]


def digest(path: Path) -> str:
    """Hash the exact input or output bytes."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_rows(path: Path) -> list[dict[str, str]]:
    """Read CSV results without spreadsheet transformations."""
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def scores(row: dict[str, str], cases: int) -> Scores:
    """Validate denominator and score ranges before plotting."""
    if int(row["cases"]) != cases:
        raise ValueError(f"Unexpected denominator: {row}")
    result = Scores(*(float(row[col]) for col in ("top1", "top3", "mrr")))
    if not (0 <= result.top1 <= result.top3 <= 1 and 0 <= result.mrr <= 1):
        raise ValueError(f"Invalid scores: {row}")
    return result


def read_evidence(root: Path) -> Evidence:
    """Fail closed on changed bytes, missing contrasts or incompatible aggregates."""
    for name, expected in INPUTS.items():
        if digest(root / name) != expected:
            raise ValueError(f"Reviewed benchmark input changed: {name}")

    summary_rows = read_rows(root / "results/summary.csv")
    summary = {(int(row["horizon_s"]), row["method"]): scores(row, 90) for row in summary_rows}
    expected_summary = {(h, m) for h in HORIZONS for m in METHODS}
    if set(summary) != expected_summary or len(summary) != len(summary_rows):
        raise ValueError("Incomplete or duplicate summary")

    fault_rows = read_rows(root / "results/by_fault.csv")
    by_fault = {
        (int(row["horizon_s"]), row["method"], row["fault"]): scores(row, 15) for row in fault_rows
    }
    expected_fault = {(h, m, f) for h, m in expected_summary for f in FAULTS}
    if set(by_fault) != expected_fault or len(by_fault) != len(fault_rows):
        raise ValueError("Incomplete or duplicate fault breakdown")

    for (h, m), overall in summary.items():
        for measure in ("top1", "top3", "mrr"):
            average = sum(getattr(by_fault[h, m, f], measure) for f in FAULTS) / len(FAULTS)
            if not math.isclose(average, getattr(overall, measure), abs_tol=1e-12):
                raise ValueError("Fault strata do not reconcile with the summary")

    paired: dict[tuple[int, str], Interval] = {}
    for row in read_rows(root / "results/paired.csv"):
        if row["comparison"] != "fusion-minus-metrics":
            continue
        h, measure = int(row["horizon_s"]), row["measure"]
        if (h, measure) in paired or int(row["clusters"]) != 30:
            raise ValueError("Invalid or duplicate paired cluster contrast")
        interval = Interval(*(float(row[col]) for col in ("difference", "lower_95", "upper_95")))
        difference = getattr(summary[h, "fusion"], measure) - getattr(
            summary[h, "metrics"], measure
        )
        if not (
            -1 <= interval.lower <= interval.difference <= interval.upper <= 1
            and math.isclose(interval.difference, difference, abs_tol=1e-12)
        ):
            raise ValueError("Paired contrast does not reconcile with the summary")
        paired[h, measure] = interval
    if set(paired) != {(h, m) for h in HORIZONS for m in ("top1", "top3", "mrr")}:
        raise ValueError("Incomplete fusion-minus-metrics contrasts")
    return Evidence(summary, paired, by_fault)


def benchmark(data: Evidence, profile: FigureProfile) -> Any:
    """Display absolute expected top-one and top-three rates on a common scale."""
    figure, ax = house_figure(profile)
    y = list(range(len(METHODS)))
    first = [100 * data.summary[120, m].top1 for m in METHODS]
    third = [100 * data.summary[120, m].top3 for m in METHODS]
    ax.hlines(y, first, third, color="#B5C4D5", linewidth=1.6, zorder=1)
    ax.scatter(
        first,
        y,
        marker="o",
        facecolors="white",
        edgecolors=HOUSE_PALETTE[0],
        linewidths=1.7,
        s=35,
        zorder=3,
        label="Top-1",
    )
    ax.scatter(third, y, marker="D", color=HOUSE_PALETTE[0], s=30, zorder=3, label="Top-3")
    for pos, a, b in zip(y, first, third, strict=True):
        ax.annotate(
            f"{a:.1f}%",
            (a, pos),
            xytext=(-8, 0),
            textcoords="offset points",
            va="center",
            ha="right",
            fontsize=profile.font_points - 1,
        )
        ax.annotate(
            f"{b:.1f}%",
            (b, pos),
            xytext=(8, 0),
            textcoords="offset points",
            va="center",
            ha="left",
            fontsize=profile.font_points - 1,
        )
    ax.set_yticks(y, [NAMES[m] for m in METHODS])
    ax.set_ylim(len(y) - 0.25, -0.75)
    # Space for endpoint annotations while keeping labelled tick values within 0-100%.
    ax.set_xlim(-6, 112)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xlabel("Expected cases correctly localised (%)")
    ax.legend(loc="lower right", ncol=2, frameon=False)
    house_axes(ax, "x")
    return house_title(figure, profile, "Fault localisation after 120 seconds")


def uncertainty(data: Evidence, profile: FigureProfile) -> Any:
    """Show paired uncertainty without making a significance claim across cutoffs."""
    figure, ax = house_figure(profile)
    entries = [(h, measure) for measure in ("top1", "top3") for h in HORIZONS]
    positions = [0, 1, 2, 3.4, 4.4, 5.4]
    for (h, measure), y in zip(entries, positions, strict=True):
        point = data.paired[h, measure]
        color = HOUSE_PALETTE[0] if measure == "top1" else HOUSE_PALETTE[2]
        ax.errorbar(
            100 * point.difference,
            y,
            xerr=[
                [100 * (point.difference - point.lower)],
                [100 * (point.upper - point.difference)],
            ],
            marker="o" if measure == "top1" else "D",
            color=color,
            capsize=3,
            markersize=4,
            linewidth=1.5,
            zorder=3,
        )
    ax.axvline(0, color="#666666", linestyle="--", linewidth=1, zorder=2)
    ax.set_yticks(
        positions, [f"{'Top-1' if m == 'top1' else 'Top-3'}  ·  {h} s" for h, m in entries]
    )
    ax.set_ylim(6.05, -0.65)
    ax.set_xlim(-13, 21)
    ax.set_xticks([-10, -5, 0, 5, 10, 15, 20])
    ax.set_xlabel("Combined minus metrics (percentage points)")
    house_axes(ax, "x")
    return house_title(figure, profile, "The fusion advantage is uncertain")


def faults(data: Evidence, profile: FigureProfile) -> Any:
    """Annotate each cell so interpretation does not depend on colour perception."""
    figure, ax = house_figure(profile)
    methods = METHODS[:-1]
    values = [[100 * data.by_fault[120, m, f].top1 for m in methods] for f in FAULTS]
    ax.imshow(values, cmap="Blues", vmin=0, vmax=100, aspect="auto", interpolation="nearest")
    ax.set_xticks(range(len(methods)), [NAMES[m] for m in methods])
    ax.set_yticks(range(len(FAULTS)), [FAULT_LABELS[f] for f in FAULTS])
    for i, row in enumerate(values):
        for j, value in enumerate(row):
            ax.text(
                j,
                i,
                f"{value:.0f}%",
                ha="center",
                va="center",
                color="white" if value >= 65 else "#191919",
                fontsize=profile.font_points,
            )
    ax.tick_params(length=0)
    ax.set_xlim(-0.5, len(methods) - 0.5)
    ax.set_ylim(len(FAULTS) - 0.5, -0.5)
    ax.spines[:].set_visible(False)
    ax.set_xlabel("Signal used to rank services")
    house_axes(ax, "none")
    return house_title(figure, profile, "Top-1 localisation varies by injected fault")


def generate(root: Path, destination: Path) -> None:
    """Export paired Medium and print figures and a hash-verified publication receipt."""
    data = read_evidence(root)
    destination.mkdir(parents=True, exist_ok=False)
    exports = (
        (
            FigureMetadata(
                "localisation-at-120s",
                "Fault localisation after 120 seconds",
                "Expected top-1 and top-3 hits across the identical 90 cases and pre-injection "
                "candidate inventories. Tied services receive their expected rank under random "
                "ordering; the random baseline uses those same candidates. Oracle injection time.",
                "Combined: 67.2% top-1 and 92.8% top-3; metrics: 63.7% and 87.9%; traces: "
                "32.9% and 84.8%; logs: 6.7% and 27.1%; random: 7.7% and 23.0%.",
                SOURCE,
                "empirical",
            ),
            benchmark,
            0.64,
        ),
        (
            FigureMetadata(
                "fusion-uncertainty",
                "The fusion advantage is uncertain",
                "Paired difference (combined minus metrics-only) in percentage points at three "
                "fixed diagnostic cutoffs, with exploratory 95% percentile bootstrap intervals "
                "over 30 injected-service/fault clusters (three repeats per cluster). Intervals "
                "are not multiplicity-adjusted; zero is parity.",
                "At 120 seconds top-1 increases by 3.5 points, with an interval from -8.7 to "
                "+15.7. All three top-1 intervals cross zero. Top-3 intervals are narrower.",
                SOURCE,
                "empirical",
            ),
            uncertainty,
            0.67,
        ),
        (
            FigureMetadata(
                "top1-by-fault",
                "Top-1 localisation varies by injected fault",
                "Expected top-1 localisation at 120 seconds for each of the six injected fault "
                "types (15 cases each). The cells show rounded percentages on one 0-100% colour "
                "scale. These exploratory strata are small, not separate validation samples.",
                "Metrics outperform fusion on CPU and delay; fusion has higher top-1 on disk, "
                "memory, socket and loss. Logs score poorly for all six fault types in this "
                "simple count-and-keyword representation.",
                SOURCE,
                "empirical",
            ),
            faults,
            0.70,
        ),
    )
    for metadata, drawing, ratio in exports:
        export_pair(
            destination,
            metadata,
            partial(drawing, data),
            height_ratio=ratio,
            backend="ultraplot",
        )
    receipt = {
        "schema_version": 1,
        "benchmark_commit": BENCHMARK_COMMIT,
        "inputs": INPUTS,
        "renderer": {package: version(package) for package in ("matplotlib", "ultraplot", "numpy")},
        "artifacts": {
            path.relative_to(destination).as_posix(): digest(path)
            for path in sorted(destination.glob("*/*"))
            if path.is_file()
        },
    }
    (destination / "manifest.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def main() -> None:
    """Render from exact committed evidence; refuse overwrites."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study-dir", type=Path, default=STUDY)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    generate(args.study_dir, args.output_dir)


if __name__ == "__main__":
    main()
