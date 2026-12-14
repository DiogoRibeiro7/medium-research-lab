"""Summarise published NHANES aggregates; never imply a microdata reproduction."""

import argparse
import csv
import json
import math
from dataclasses import asdict, dataclass
from decimal import Decimal
from pathlib import Path
from typing import cast

CYCLES = ("2009–2010", "2011–2012", "2013–2014")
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
    if not isinstance(raw, dict) or set(raw) != {"source", "cycles", "reported_p_values"}:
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


def main() -> None:
    """Use the shared runner's configuration and output-directory interface."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    write_outputs(args.config, args.output_dir)


if __name__ == "__main__":
    main()
