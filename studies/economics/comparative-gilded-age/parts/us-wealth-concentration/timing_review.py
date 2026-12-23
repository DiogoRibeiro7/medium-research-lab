"""Bound the effect of mixing adjacent annual DINA shares in the private comparison.

This diagnostic cannot model record-level re-ranking, revaluation or revisions.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import descriptive_review as review

START, END = 2012, 2019
FIRST_PAIR = 1977  # The first common year, 1976, has no prior common observation.
Series = Mapping[int, float]


def signed_distance(value: float, lower: float, upper: float) -> float:
    """Return zero inside the closed interval, otherwise the signed excess in pp."""
    return value - min(upper, max(lower, value))


def compare(dina: Series, realtime: Series) -> dict[str, Any]:
    """Allow a different convex weight on the current annual share in each year."""
    gaps: dict[str, float] = {}
    for year in range(FIRST_PAIR, END + 1):
        low, high = sorted((dina[year - 1], dina[year]))
        gaps[str(year)] = signed_distance(realtime[year], low, high)

    # The two endpoints can move independently, even in opposite directions.
    start_low, start_high = sorted((dina[START - 1], dina[START]))
    end_low, end_high = sorted((dina[END - 1], dina[END]))
    lower, upper = end_low - start_high, end_high - start_low
    change = realtime[END] - realtime[START]
    return {
        "realtime_change_pp": change,
        "change_lower_pp": lower,
        "change_upper_pp": upper,
        "signed_change_excess_pp": signed_distance(change, lower, upper),
        "signed_level_excess_pp_by_year": gaps,
    }


def diagnose(receipt: dict[str, Any]) -> dict[str, Any]:
    """Check the input contract and compare each annual convention separately."""
    review.describe_receipt(receipt)

    def common(values: Mapping[str, float]) -> dict[int, float]:
        return {y: values[str(y)] for y in range(FIRST_PAIR - 1, END + 1)}

    dina = common(receipt["datasets"][review.UPDATED]["annual_share_percent"])

    def linear_mean(year: int) -> float:
        # Mean of m/12 for calendar months m = 1,...,12, applied only to shares.
        return (11 * dina[year - 1] + 13 * dina[year]) / 24

    return {
        "registry_commit": review.REGISTRY_COMMIT,
        "dina_vintage": review.UPDATED,
        "primary_convention": review.PRIMARY,
        "window": [START, END],
        "model": "convex combinations of previous and current annual DINA shares only",
        "linear_monthly_mean_change_pp": linear_mean(END) - linear_mean(START),
        "conventions": {
            name: compare(dina, common(receipt["modern"]["annual"][name]))
            for name in review.CONVENTIONS
        },
        "population_checks_passed": False,
        "mapping_approved": False,
        "chart_splice_verified": False,
        "publication_approved": False,
    }


def run(report: Path, output: Path) -> None:
    """Read only the verified comparison and exclusively create a private report."""
    report, output = review.private_path(report), review.private_path(output)
    raw = report.read_bytes()
    if hashlib.sha256(raw).hexdigest() != review.REPORT_SHA256:
        raise ValueError("Unexpected comparison report SHA-256")
    receipt = json.loads(raw)
    if not isinstance(receipt, dict):
        raise TypeError("Expected comparison report object")
    result = diagnose(receipt)
    result["comparison_report_sha256"] = review.REPORT_SHA256
    result["analysis_script_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    result["review_script_sha256"] = hashlib.sha256(Path(review.__file__).read_bytes()).hexdigest()
    data = json.dumps(result, indent=2, allow_nan=False, sort_keys=True) + "\n"
    output.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(data)


def main() -> None:
    """Run the timing diagnostic without printing any source or derived values."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comparison-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.comparison_report, args.output)
    print("Private timing review created. Publication and splice remain unapproved.")


if __name__ == "__main__":
    main()
