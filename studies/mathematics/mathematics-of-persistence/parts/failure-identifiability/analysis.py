"""Run the prespecified identifiability study through the shared research runner."""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict
from pathlib import Path

from power import power_curve, sample_requirements
from simulation import Config, histories, interventions, load_config, observations


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    """Write a deterministic, explicitly ordered table of analysis results."""
    if not rows:
        raise ValueError(f"Cannot write an empty result table: {path.name}")
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run(config: Config, seed: int, output: Path, *, numerical_only: bool = False) -> None:
    """Produce seeded numerical evidence and publication figures without external inputs."""
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    observation_rows = observations(config, seed)
    intervention_rows = interventions(config, seed)
    history_rows = histories(config, seed)
    power_rows = power_curve(config, seed)
    tables: dict[str, list[dict[str, object]]] = {
        "observations": [asdict(row) for row in observation_rows],
        "interventions": [asdict(row) for row in intervention_rows],
        "histories": [asdict(row) for row in history_rows],
        "sample-requirements": [asdict(row) for row in sample_requirements(config)],
        "power": [asdict(row) for row in power_rows],
    }
    for name, rows in tables.items():
        write_csv(output / f"{name}.csv", rows)

    summary = {
        "schema_version": 1,
        "data_kind": "synthetic",
        "seed": seed,
        "configuration": asdict(config),
        "observation_identifiability": {
            "likelihood_ratio": 1,
            "kl_divergence": 0,
            "total_variation": 0,
            "equal_prior_optimal_accuracy": 0.5,
            "scope": "exact common first-success law with fixed-horizon right-censoring",
        },
        "design_notes": {
            "landmark": "independent enrolled cohorts; randomize only eligible survivors",
            "latent_propensity": "draw once before baseline and retain during follow-up",
            "intervals": "pointwise Wilson and Newcombe; no simultaneous coverage claim",
            "power": "equal-size arms; two-sided pooled score test and normal approximation",
            "history": "unrestricted outcomes, including after success; group by success count",
        },
        "tables": tables,
    }
    (output / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    if not numerical_only:
        from figures import write_figures

        write_figures(output, config, observation_rows, intervention_rows, history_rows, power_rows)


def main() -> None:
    """Execute the declared part using the lab runner's standard arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--numerical-only", action="store_true",
                        help="Render tables only (direct diagnostics, not runner evidence).")
    args = parser.parse_args()
    run(load_config(args.config), args.seed, args.output_dir, numerical_only=args.numerical_only)


if __name__ == "__main__":
    main()
