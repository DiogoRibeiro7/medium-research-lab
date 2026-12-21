"""Diagnose the 2012-2019 change in the Realtime Inequality minus DINA gap offline."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from collections.abc import Mapping
from pathlib import Path
from statistics import fmean, linear_regression
from typing import Any, TypedDict

import descriptive_review as review

FIRST, START, END = 1976, 2012, 2019
SPAN = END - START
Series = Mapping[int, float]


class Change(TypedDict):
    """Signed changes in two shares and their difference over the same dates."""

    dina_pp: float
    realtime_pp: float
    gap_change_pp: float
    direction: str


def trend(series: Series) -> dict[str, Any]:
    """Check endpoint choices and fitted slopes on the original calendar scale."""
    years = range(START, END + 1)

    def slope(omit: int | None = None) -> float:
        retained = [year for year in years if year != omit]
        return linear_regression(retained, [series[y] for y in retained]).slope

    return {
        "change_pp": series[END] - series[START],
        "last_three_minus_first_three_pp": (
            fmean(series[y] for y in years[-3:]) - fmean(series[y] for y in years[:3])
        ),
        "endpoint_changes_pp": {
            f"{a}-{b}": series[b] - series[a] for a in years[:3] for b in years[-3:]
        },
        "slope_pp_per_year": slope(),
        "slope_pp_per_year_by_omitted_year": {str(y): slope(y) for y in years},
    }


def compare(dina: Series, realtime: Series) -> dict[str, Any]:
    """Account for each annual movement and compare all equal-length windows."""

    def changes(start: int, end: int) -> Change:
        d = dina[end] - dina[start]
        r = realtime[end] - realtime[start]
        if d == 0 or r == 0:
            direction = "flat_in_at_least_one"
        elif (d < 0) != (r < 0):
            direction = "opposite"
        else:
            direction = "same"
        return {"dina_pp": d, "realtime_pp": r, "gap_change_pp": r - d, "direction": direction}

    annual = {str(y): changes(y - 1, y) for y in range(START + 1, END + 1)}
    windows = {
        f"{y - SPAN}-{y}": changes(y - SPAN, y) for y in range(FIRST + SPAN, END + 1)
    }
    # The gap can cross zero. Reconcile signed changes before taking any absolute values.
    start_gap = realtime[START] - dina[START]
    end_gap = realtime[END] - dina[END]
    total = math.fsum(row["gap_change_pp"] for row in annual.values())
    if not math.isclose(total, end_gap - start_gap, abs_tol=1e-12, rel_tol=0.0):
        raise ValueError("Annual changes do not reconcile with the endpoint gaps")
    magnitudes = {key: abs(row["gap_change_pp"]) for key, row in windows.items()}
    largest = max(magnitudes.values())
    return {
        "realtime_trend": trend(realtime),
        "start_gap_pp": start_gap,
        "end_gap_pp": end_gap,
        "gap_change_pp": end_gap - start_gap,
        "annual_changes_by_end_year": annual,
        "rolling_windows": windows,
        "opposite_direction_windows": [
            key for key, row in windows.items() if row["direction"] == "opposite"
        ],
        "largest_absolute_gap_change_windows": [
            key for key, magnitude in magnitudes.items() if magnitude == largest
        ],
    }


def diagnose(receipt: dict[str, Any]) -> dict[str, Any]:
    """Reuse the reviewed population, unit, missingness and annual coverage checks."""
    review.describe_receipt(receipt)

    def common(values: Mapping[str, float]) -> dict[int, float]:
        # Only the observed overlap enters any calculation, including the slope checks.
        return {y: values[str(y)] for y in range(FIRST, END + 1)}

    dina = common(receipt["datasets"][review.UPDATED]["annual_share_percent"])
    comparisons = {}
    for name in review.CONVENTIONS:
        realtime = common(receipt["modern"]["annual"][name])
        overlap = receipt["conditional_overlap"][name]
        if (
            overlap["status"] != "conditional-publisher-labelled-diagnostic"
            or overlap["same_definition_verified"] is not False
            or overlap["chart_splice_verified"] is not False
            or overlap["annual_differences_pp"] != {str(y): realtime[y] - dina[y] for y in dina}
        ):
            raise ValueError("Inconsistent conditional overlap")
        comparisons[name] = compare(dina, realtime)
    return {
        "registry_commit": review.REGISTRY_COMMIT,
        "dina_vintage": review.UPDATED,
        "primary_convention": review.PRIMARY,
        "gap_definition": "Realtime Inequality labelled aggregate share minus DINA, pp",
        "exploratory_window": [START, END],
        "dina_trend": trend(dina),
        "conventions": comparisons,
        "population_checks_passed": False,
        "same_definition_verified": False,
        "mapping_approved": False,
        "chart_splice_verified": False,
        "publication_approved": False,
    }


def run(report: Path, output: Path) -> None:
    """Verify the private comparison and write one new, private diagnostic report."""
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
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(data)


def main() -> None:
    """Run without publishing data or logging any estimates."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comparison-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.comparison_report, args.output)
    print("Private divergence review created. Publication and splice remain unapproved.")


if __name__ == "__main__":
    main()
