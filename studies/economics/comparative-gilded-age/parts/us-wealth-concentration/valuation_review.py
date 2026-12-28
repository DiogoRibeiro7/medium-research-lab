"""Private sensitivity analysis for matched populations with positive balances.

Annual shares are targets for hypothetical valuations. The report contains
synthetic portfolios and no estimate of actual asset prices or turnover.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import descriptive_review as review

YEARS = range(2012, 2020)
ADULTS = 10_000  # One equally weighted adult represents the top 0.01%.
Profile = tuple[float, float, float]  # A, B and each of the other 9,998 adults.


def minimum_ratio(source: float, target: float) -> float:
    """Return the sharp lower bound on largest / smallest valuation multiplier."""
    for value in (source, target):
        if (
            isinstance(value, bool)
            or not isinstance(value, int | float)
            or not 100 / ADULTS <= value < 100
        ):
            raise ValueError("Infeasible top share for the positive-balance model")
    low, high = sorted((source, target))
    return (high * (100 - low)) / (low * (100 - high))


def profile(a: float, b: float) -> Profile:
    """Normalise total wealth to 100 and check the remaining adults' balances."""
    other = (100 - a - b) / (ADULTS - 2)
    if not (min(a, b, other) > 0 and max(a, b) > other):
        raise ValueError("Two-candidate construction is infeasible for these shares")
    return a, b, other


def examples(source: float, target: float, common_effect: float) -> dict[str, Profile]:
    """Construct two valuations of the same initial distribution with the same top share."""
    gap = target - source
    if not (100 / ADULTS < source < 100 and 100 / ADULTS < target < 100):
        raise ValueError("The examples require top shares strictly above equal division")
    if common_effect > gap:
        raise ValueError("The fixed group's share cannot exceed the new top share")
    # Keep B below A both initially and when everybody except A scales together.
    scale = (100 - target) / (100 - source)
    mean_other = (100 - source) / (ADULTS - 1)
    ceiling = min(source, target / scale)
    b = (mean_other + ceiling) / 2
    before = profile(source, b)
    unchanged = profile(target, b * scale)
    if not (source > max(before[1:]) and target > max(unchanged[1:])):
        raise ValueError("The examples require a unique initial leader and a feasible rescaling")

    # At the smallest gap, A can stay first. Otherwise B displaces A.
    alternative = unchanged if gap == common_effect else profile(source + common_effect, target)
    if not math.isclose(max(alternative), target, rel_tol=0, abs_tol=1e-12):
        raise ValueError("Synthetic top share does not match the target")
    return {"before": before, "same_leader": unchanged, "constant_fixed_effect": alternative}


def compare(dina: Mapping[int, float], modern: Mapping[int, float]) -> dict[str, Any]:
    """Calculate bounds and alternative allocations for each same-year comparison."""
    gaps = {y: modern[y] - dina[y] for y in YEARS}
    common = min(gaps.values())
    annual: dict[str, Any] = {}
    for year in YEARS:
        source, target = dina[year], modern[year]
        # The odds ratio is closest to one at the nearest feasible share.
        nearest = sorted((dina[year - 1], source, target))[1]
        annual[str(year)] = {
            "gap_pp": gaps[year],
            "minimum_multiplier_ratio": minimum_ratio(source, target),
            "minimum_ratio_allowing_adjacent_years": minimum_ratio(nearest, target),
            "synthetic_profiles": examples(source, target, common),
        }

    # Measure each contribution from the constructed balances, before rounding.
    change = gaps[YEARS[-1]] - gaps[YEARS[0]]
    scenarios = {}
    for name in ("same_leader", "constant_fixed_effect"):
        fixed: list[float] = []
        ranking: list[float] = []
        for year in YEARS:
            portfolios = annual[str(year)]["synthetic_profiles"]
            after = portfolios[name]
            fixed.append(after[0] - portfolios["before"][0])
            ranking.append(max(after) - after[0])
            if not math.isclose(fixed[-1] + ranking[-1], gaps[year], rel_tol=0, abs_tol=1e-12):
                raise ValueError("Synthetic balances do not reproduce the annual gap")
        fixed_change = fixed[-1] - fixed[0]
        rank_change = ranking[-1] - ranking[0]
        if not math.isclose(fixed_change + rank_change, change, rel_tol=0, abs_tol=1e-12):
            raise ValueError("Synthetic contributions do not reconcile")
        scenarios[name] = {
            "fixed_group_contribution_pp": fixed_change,
            "ranking_contribution_pp": rank_change,
        }
    return {"annual": annual, "gap_change_pp": change, "synthetic_scenarios": scenarios}


def diagnose(receipt: dict[str, Any]) -> dict[str, Any]:
    """Retain the reviewed source, calendar, measurement and population checks."""
    review.describe_receipt(receipt)
    raw = receipt["datasets"][review.UPDATED]["annual_share_percent"]
    dina = {y: float(raw[str(y)]) for y in range(YEARS[0] - 1, YEARS[-1] + 1)}
    comparisons = {}
    for name in review.CONVENTIONS:
        values = receipt["modern"]["annual"][name]
        comparisons[name] = compare(dina, {y: float(values[str(y)]) for y in YEARS})
    return {
        "registry_commit": review.REGISTRY_COMMIT,
        "dina_vintage": review.UPDATED,
        "primary_convention": review.PRIMARY,
        "model": "same weighted adults, fixed nonnegative holdings, positive wealth and prices",
        "synthetic_profile_order": ["A", "B", f"each of {ADULTS - 2} other adults"],
        "conventions": comparisons,
        "empirical_attribution_identified": False,
        "population_checks_passed": False,
        "mapping_approved": False,
        "chart_splice_verified": False,
        "publication_approved": False,
    }


def run(report: Path, output: Path) -> None:
    """Read the exact comparison and write one private, non-overwriting report."""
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
    """Run offline without logging observations or estimates."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comparison-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.comparison_report, args.output)
    print("Private valuation review created. Synthetic scenarios only.")


if __name__ == "__main__":
    main()
