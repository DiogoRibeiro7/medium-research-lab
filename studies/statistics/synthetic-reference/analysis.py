"""Known-target Monte Carlo reference study, not empirical research."""

import argparse
import csv
import json
import math
from dataclasses import asdict, dataclass
from importlib import import_module
from pathlib import Path
from random import Random
from statistics import NormalDist, fmean
from typing import cast

from medium_research.statistics import MonteCarloSummary, summarize_estimates
from medium_research.visualisation import (
    ExportableFigure,
    FigureMetadata,
    FigureProfile,
    export_pair,
)


@dataclass(frozen=True, slots=True)
class Config:
    """Parameters of the known-variance normal sampling experiment."""

    mean: float
    sigma: float
    sample_sizes: tuple[int, ...]
    replications: int
    confidence: float


@dataclass(frozen=True, slots=True)
class Replication:
    """A single independent sample mean and its known-variance interval."""

    sample_size: int
    replication: int
    estimate: float
    lower: float
    upper: float


@dataclass(frozen=True, slots=True)
class Scenario:
    """Monte Carlo summary and the exact normal-theory benchmark."""

    sample_size: int
    attempted: int
    successful: int
    failed: int
    theoretical_sd: float
    theoretical_coverage: float
    metrics: MonteCarloSummary


def load_config(path: Path) -> Config:
    """Validate the finite, bounded configuration before any simulation."""
    raw: object = json.loads(path.read_text(encoding="utf-8"))
    keys = {"mean", "sigma", "sample_sizes", "replications", "confidence"}
    if not isinstance(raw, dict) or set(raw) != keys:
        raise ValueError("Invalid reference configuration keys")
    values = (raw["mean"], raw["sigma"], raw["confidence"])
    if not all(
        type(value) in (int, float) and abs(value) <= 1e6 and math.isfinite(value)
        for value in values
    ):
        raise ValueError("Expected finite numeric parameters")
    mean, sigma, confidence = (float(value) for value in values)
    if sigma <= 0 or not 0.01 <= confidence <= 0.999:
        raise ValueError("Invalid sigma or confidence level")
    sizes = raw["sample_sizes"]
    count = raw["replications"]
    if (
        not isinstance(sizes, list)
        or not 2 <= len(sizes) <= 10
        or any(type(n) is not int or not 2 <= n <= 1000 for n in sizes)
        or sizes != sorted(set(sizes))
        or type(count) is not int
        or not 2 <= count <= 10000
        or count * sum(sizes) > 1_000_000
    ):
        raise ValueError("Invalid or oversized simulation design")
    return Config(mean, sigma, tuple(sizes), count, confidence)


def simulate(config: Config, seed: int) -> tuple[list[Replication], list[Scenario]]:
    """Sample independently and compare known-variance intervals with theory."""
    rng = Random(seed)
    critical = NormalDist().inv_cdf((1 + config.confidence) / 2)
    replications: list[Replication] = []
    scenarios: list[Scenario] = []
    for size in config.sample_sizes:
        standard_error = config.sigma / math.sqrt(size)
        margin = critical * standard_error
        rows: list[Replication] = []
        for index in range(1, config.replications + 1):
            estimate = fmean(rng.normalvariate(config.mean, config.sigma) for _ in range(size))
            rows.append(Replication(size, index, estimate, estimate - margin, estimate + margin))
        metrics = summarize_estimates(
            [row.estimate for row in rows],
            config.mean,
            intervals=[(row.lower, row.upper) for row in rows],
        )
        replications.extend(rows)
        scenarios.append(
            Scenario(
                size, config.replications, len(rows), 0, standard_error, config.confidence, metrics
            )
        )
    return replications, scenarios


def write_outputs(
    directory: Path, config: Config, seed: int, rows: list[Replication], scenarios: list[Scenario]
) -> None:
    """Persist all estimates, aggregate results and both publication formats."""
    with (directory / "replications.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["sample_size", "replication", "estimate", "lower", "upper"])
        for row in rows:
            writer.writerow([row.sample_size, row.replication, row.estimate, row.lower, row.upper])
    document = {
        "schema_version": 1,
        "data_kind": "synthetic",
        "seed": seed,
        "configuration": asdict(config),
        "scenarios": [asdict(scenario) for scenario in scenarios],
    }
    (directory / "summary.json").write_text(
        json.dumps(document, sort_keys=True, indent=2, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    figure_module = import_module("matplotlib.figure")
    metadata = FigureMetadata(
        figure_id="sampling-error",
        title="Sampling error of the normal sample mean",
        caption="Synthetic Monte Carlo RMSE compared with the exact standard error.",
        alt_text="Two lines compare observed RMSE and theoretical sampling error by sample size.",
        source="Synthetic normal samples generated by this reference study.",
        data_kind="synthetic",
    )

    def draw(profile: FigureProfile) -> ExportableFigure:
        figure = figure_module.Figure(
            figsize=(profile.width_inches, profile.height_inches), layout="constrained"
        )
        axes = figure.add_subplot(111)
        sizes = [scenario.sample_size for scenario in scenarios]
        axes.plot(sizes, [s.metrics.rmse for s in scenarios], marker="o", label="Monte Carlo RMSE")
        axes.plot(
            sizes,
            [s.theoretical_sd for s in scenarios],
            linestyle="--",
            label="Exact standard error",
        )
        axes.set(
            xlabel="Sample size", ylabel="Sampling error (units)", xticks=sizes, ylim=(0, None)
        )
        axes.legend()
        if profile.show_title:
            axes.set_title(metadata.title)
        return cast(ExportableFigure, figure)

    figures = directory / "figures"
    figures.mkdir()
    export_pair(figures, metadata, draw)


def main() -> None:
    """Execute the reference study through the standard runner interface."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    args = parser.parse_args()
    config = load_config(args.config)
    rows, scenarios = simulate(config, args.seed)
    write_outputs(args.output_dir, config, args.seed, rows, scenarios)


if __name__ == "__main__":
    main()
