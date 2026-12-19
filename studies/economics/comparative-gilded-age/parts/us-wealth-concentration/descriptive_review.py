"""Private, within-vintage description of the verified US wealth comparison.

This consumer operates on the pinned comparison receipt, not raw workbooks.
It is intentionally offline and cannot approve a source splice or publication.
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

REPORT_SHA256 = "fa7a7a51006b5ca6c3ac0f379280083e2cc0552b339ddf014658f5704c6429e7"
REGISTRY_COMMIT = "0c031cc2187ab8fabf7a99f80481d8bef3949d63"
ORIGINAL = "saez-zucman-us-wealth-2016"
UPDATED = "piketty-saez-zucman-us-dina-2022"
PRIMARY = "mean_monthly_shares"
CONVENTIONS = (PRIMARY, "ratio_of_annual_sums", "december_share")
HISTORICAL_WINDOWS = ((1916, 1929), (1929, 1978), (1978, 2012))
MODERN_WINDOWS = ((1978, 2012), (2012, 2019), (2019, 2025), (1978, 2025))
Annual = dict[int, float | None]


def annual_series(raw: object, first: int, last: int, missing: set[int]) -> Annual:
    """Validate exact calendar coverage and finite percent values, preserving missingness."""
    if not isinstance(raw, dict) or set(raw) != {
        str(y) for y in range(first, last + 1)
    }:
        raise ValueError("Unexpected annual year coverage")
    result: Annual = {}
    for year in range(first, last + 1):
        value = raw[str(year)]
        if value is None and year in missing:
            result[year] = None
        elif (
            year not in missing
            and isinstance(value, int | float)
            and not isinstance(value, bool)
            and math.isfinite(value)
            and value >= 0
        ):
            result[year] = float(value)
        else:
            raise ValueError(f"Unexpected annual share for {year}")
    return result


def endpoint_change(
    annual: Mapping[int, float | None], start: int, end: int
) -> dict[str, Any]:
    """Describe two observed endpoints, without imputing a missing observation."""
    if end <= start:
        raise ValueError("Change requires increasing years")
    left, right = annual.get(start), annual.get(end)
    if left is None or right is None:
        return {
            "start_year": start,
            "end_year": end,
            "start_percent": left,
            "end_percent": right,
            "change_pp": None,
            "share_ratio": None,
            "observed_endpoints": False,
        }
    return {
        "start_year": start,
        "end_year": end,
        "start_percent": left,
        "end_percent": right,
        "change_pp": right - left,
        "share_ratio": right / left if left > 0 else None,
        "observed_endpoints": True,
    }


def describe_series(
    annual: Annual, windows: tuple[tuple[int, int], ...]
) -> dict[str, Any]:
    """Report observed extrema and pre-specified endpoint changes in one vintage."""
    observed = {year: value for year, value in annual.items() if value is not None}
    if not observed:
        raise ValueError("No observed shares")
    minimum, maximum = min(observed.values()), max(observed.values())
    return {
        "observed_years": len(observed),
        "first_observed_year": min(observed),
        "last_observed_year": max(observed),
        "missing_share_years": sorted(
            year for year, value in annual.items() if value is None
        ),
        "minimum": {
            "percent": minimum,
            "years": sorted(
                year for year, value in observed.items() if value == minimum
            ),
        },
        "maximum": {
            "percent": maximum,
            "years": sorted(
                year for year, value in observed.items() if value == maximum
            ),
        },
        "endpoint_changes": {
            f"{start}-{end}": endpoint_change(annual, start, end)
            for start, end in windows
        },
    }


def describe_receipt(receipt: dict[str, Any]) -> dict[str, Any]:
    """Compute separate-vintage estimates from the expected private receipt schema."""
    expected = {
        "registry_commit": REGISTRY_COMMIT,
        "source": "private-restore",
        "identity_verified": True,
        "reviewed_column_extraction": True,
        "mapping_approved": False,
        "chart_splice_verified": False,
        "publication_approved": False,
    }
    if any(
        receipt.get(key) != value or type(receipt.get(key)) is not type(value)
        for key, value in expected.items()
    ):
        raise ValueError("Unexpected comparison status")
    datasets = receipt["datasets"]
    if set(datasets) != {ORIGINAL, UPDATED}:
        raise ValueError("Unexpected historical vintages")
    for name, population in (
        (ORIGINAL, "family-tax-units"),
        (UPDATED, "equal-split-individuals-20-plus"),
    ):
        if (
            datasets[name]["population"] != population
            or datasets[name]["stored_unit"] != "fraction-of-household-wealth"
        ):
            raise ValueError("Unexpected historical population or wealth unit")

    original = annual_series(
        datasets[ORIGINAL]["annual_share_percent"], 1913, 2012, set()
    )
    updated = annual_series(
        datasets[UPDATED]["annual_share_percent"], 1913, 2020, {2020}
    )
    modern = receipt["modern"]
    if (
        modern["population_checks_passed"] is not False
        or modern["aggregate_share_arithmetic_verified"] is not True
        or set(modern["annual"]) != set(CONVENTIONS)
    ):
        raise ValueError("Unexpected modern accounting status")

    by_convention = {
        name: annual_series(modern["annual"][name], 1976, 2025, set())
        for name in CONVENTIONS
    }
    sensitivity: dict[str, Any] = {}
    for start, end in MODERN_WINDOWS:
        key = f"{start}-{end}"
        changes = {
            name: endpoint_change(series, start, end)["change_pp"]
            for name, series in by_convention.items()
        }
        low, high = min(changes.values()), max(changes.values())
        sensitivity[key] = {
            "change_pp_by_convention": changes,
            "minimum_change_pp": low,
            "maximum_change_pp": high,
            "spread_pp": high - low,
            "all_conventions_agree_on_direction": (
                low > 0 or high < 0 or low == high == 0
            ),
        }
    return {
        "registry_commit": REGISTRY_COMMIT,
        "publication_approved": False,
        "chart_splice_verified": False,
        "historical": {
            ORIGINAL: {
                "population": datasets[ORIGINAL]["population"],
                **describe_series(original, HISTORICAL_WINDOWS),
            },
            UPDATED: {
                "population": datasets[UPDATED]["population"],
                **describe_series(updated, (*HISTORICAL_WINDOWS, (2012, 2019))),
            },
        },
        "modern": {
            "population_checks_passed": False,
            "interpretation": "ratio of publisher-labelled group wealth to national wealth",
            "primary_convention": PRIMARY,
            "conventions": {
                name: describe_series(series, MODERN_WINDOWS)
                for name, series in by_convention.items()
            },
            "aggregation_sensitivity": sensitivity,
        },
        "interpretation": "within-source descriptive statistics; no causal or harmonized trend",
    }


def private_path(path: Path) -> Path:
    """Refuse paths inside Git checkouts (including linked worktrees)."""
    resolved = path.resolve()
    if any((parent / ".git").exists() for parent in (resolved, *resolved.parents)):
        raise ValueError("Private inputs and outputs must remain outside Git checkouts")
    return resolved


def run(report: Path, output: Path) -> None:
    """Check the verified input digest and create a private report, without overwriting."""
    report, output = private_path(report), private_path(output)
    raw = report.read_bytes()
    if hashlib.sha256(raw).hexdigest() != REPORT_SHA256:
        raise ValueError(
            "Comparison report SHA-256 does not match the reviewed receipt"
        )
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise TypeError("Expected comparison report object")
    result = describe_receipt(payload)
    result["comparison_report_sha256"] = REPORT_SHA256
    result["analysis_script_sha256"] = hashlib.sha256(
        Path(__file__).read_bytes()
    ).hexdigest()
    data = json.dumps(result, indent=2, allow_nan=False, sort_keys=True) + "\n"
    output.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation and user-only permissions; never overwrite a private report.
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(data)


def main() -> None:
    """Run the pinned comparison receipt consumer."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comparison-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.comparison_report, args.output)
    print(
        "Private descriptive review created; publication and splice remain unapproved."
    )


if __name__ == "__main__":
    main()
