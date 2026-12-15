"""Inspect privately restored historical wealth workbooks without acquiring data.

The output is a private review aid, not a validated extraction or public
publication artifact. Read only the registry-pinned bytes and never infer
a share's population, denominator or scaling from its numerical value.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import re
import subprocess
from collections.abc import Sequence
from importlib import import_module
from pathlib import Path
from statistics import fmean, median
from typing import Any

REGISTRY_COMMIT = "0c031cc2187ab8fabf7a99f80481d8bef3949d63"
RESEARCH_ROOT = Path(__file__).resolve().parents[5]
DATASETS = ("saez-zucman-us-wealth-2016", "piketty-saez-zucman-us-dina-2022")
TARGET_YEARS = frozenset({1916, 1929, 1975, 1976, 1978, 2012})
MAX_BYTES = 16 * 1024 * 1024
MAX_ROWS = 600
MAX_COLUMNS = 200
HEADER_ROWS = 24
LABEL = re.compile(r"(?<![\d.])0?\.01\s*%|p99\.99p100", re.IGNORECASE)


def verify_bytes(path: Path, size: int, sha256: str) -> bytes:
    """Fail closed on a malformed pin, truncated file or changed workbook."""
    if type(size) is not int or not 0 < size <= MAX_BYTES:
        raise ValueError("Invalid pinned workbook size")
    if not isinstance(sha256, str) or re.fullmatch(r"[a-f0-9]{64}", sha256) is None:
        raise ValueError("Invalid SHA-256 pin")
    with path.open("rb") as stream:
        raw = stream.read(size + 1)
    if len(raw) != size or hashlib.sha256(raw).hexdigest() != sha256:
        raise ValueError("Restored workbook does not match the immutable contract")
    return raw


def contract(registry: Path, dataset: str) -> dict[str, Any]:
    """Read the exact existing registry contract from local Git, offline."""
    if dataset not in DATASETS:
        raise ValueError("Unexpected dataset")
    locator = f"{REGISTRY_COMMIT}:acquisitions/contracts/{dataset}.json"
    result = subprocess.run(
        ["git", "-C", str(registry), "show", locator],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    document = json.loads(result.stdout)
    if (
        not isinstance(document, dict)
        or document.get("dataset") != dataset
        or document.get("layer") != "external"
        or not isinstance(document.get("files"), list)
        or len(document["files"]) != 1
        or not isinstance(document["files"][0], dict)
    ):
        raise ValueError("Unexpected historical workbook contract")
    return document["files"][0]


def private_path(path: Path, registry: Path) -> Path:
    """Keep restored inputs and private review output outside both Git trees."""
    resolved = path.resolve()
    if any(resolved.is_relative_to(root) for root in (RESEARCH_ROOT, registry.resolve())):
        raise ValueError("Private files must be outside the research and registry checkouts")
    return resolved


def select_sheet(dataset: str, name: str) -> bool:
    """Select plausible wealth-related tables, not confirmed extraction mappings."""
    if dataset == DATASETS[0]:
        return name.startswith("DataFig") or name == "Table1"
    if dataset == DATASETS[1]:
        return name in {"Index", "Wealth"} or re.fullmatch(r"TE\d+[a-z]?", name) is not None
    raise ValueError("Unexpected dataset")


def year_value(value: object) -> int | None:
    """Recognize only explicit integer years, not amounts rounded to a year."""
    if type(value) is int and value in TARGET_YEARS:
        return value
    if isinstance(value, str) and value.strip().isdigit():
        year = int(value.strip())
        if year in TARGET_YEARS:
            return year
    return None


def inspect_grid(rows: Sequence[Sequence[object]]) -> dict[str, Any]:
    """Locate candidate labels and year cells, preserving their one-based coordinates."""
    labels: list[dict[str, object]] = []
    years: list[dict[str, int]] = []
    headers: list[dict[str, object]] = []
    for row_index, row in enumerate(rows, 1):
        for column_index, value in enumerate(row, 1):
            if isinstance(value, str) and value.strip():
                if row_index <= HEADER_ROWS:
                    headers.append({
                        "row": row_index, "column": column_index, "text": value[:1000],
                    })
                if LABEL.search(value):
                    labels.append({
                        "row": row_index, "column": column_index, "text": value[:1000],
                    })
            year = year_value(value)
            if year is not None:
                years.append({"row": row_index, "column": column_index, "year": year})
    # Intersections are review candidates only. Multiple table sections or
    # orientations can produce several matches; no automatic choice is made.
    candidates: list[dict[str, object]] = []
    for label in labels:
        label_row, label_column = int(str(label["row"])), int(str(label["column"]))
        for match in years:
            year_row, year_column = match["row"], match["column"]
            cells: list[tuple[int, int, str]] = []
            if label_row < year_row and year_column < label_column:
                cells.append((year_row, label_column, "years-down"))
            if label_column < year_column and year_row < label_row:
                cells.append((label_row, year_column, "years-across"))
            for r, c, orientation in cells:
                value = rows[r - 1][c - 1]
                if type(value) in (int, float) or isinstance(value, str):
                    candidates.append({
                        "year": match["year"],
                        "orientation": orientation,
                        "label_row": label_row,
                        "label_column": label_column,
                        "year_row": year_row,
                        "year_column": year_column,
                        "value_row": r,
                        "value_column": c,
                        "raw_value": value,
                    })
                if len(candidates) >= 500:
                    break
            if len(candidates) >= 500:
                break
        if len(candidates) >= 500:
            break
    return {
        "header_text": headers,
        "candidate_labels": labels,
        "candidate_year_cells": years,
        "candidate_intersections": candidates,
        "intersections_capped": len(candidates) >= 500,
        "mapping_approved": False,
    }


def inspect_workbook(dataset: str, raw: bytes) -> dict[str, Any]:
    """Use openpyxl in a private environment; do not evaluate Excel formulas."""
    try:
        openpyxl = import_module("openpyxl")
    except ModuleNotFoundError as exc:
        raise RuntimeError("Private inspection requires openpyxl==3.1.5") from exc
    workbook = openpyxl.load_workbook(
        io.BytesIO(raw), read_only=True, data_only=True, keep_links=False,
    )
    try:
        names = list(workbook.sheetnames)
        reports = {}
        for name in names:
            if not select_sheet(dataset, name):
                continue
            sheet = workbook[name]
            max_row = sheet.max_row or MAX_ROWS
            max_column = sheet.max_column or MAX_COLUMNS
            rows = list(sheet.iter_rows(
                min_row=1,
                max_row=min(max_row, MAX_ROWS),
                min_col=1,
                max_col=min(max_column, MAX_COLUMNS),
                values_only=True,
            ))
            reports[name] = {
                "declared_rows": sheet.max_row,
                "declared_columns": sheet.max_column,
                "scan_rows": len(rows),
                "scan_columns": min(max_column, MAX_COLUMNS),
                **inspect_grid(rows),
            }
        return {"sheet_names": names, "candidate_sheets": reports}
    finally:
        workbook.close()



# Mappings reviewed against the private audit (run 49303808586).
# Keep the original tax-unit series separate from equal-split adults.
SERIES_LAYOUTS: dict[str, tuple[str, int, int, int, str]] = {
    DATASETS[0]: ("DataFig1-6-7b", 2, 9, 2012, "family-tax-units"),
    DATASETS[1]: ("TE1", 9, 10, 2022, "equal-split-individuals-20-plus"),
}
MODERN = "realtime-inequality-us-wealth"
MODERN_RECEIPT = (
    "external/realtime-inequality-us-wealth/capture-2026-12-12/"
    "wealth-population-diagnostics-receipt.json"
)
CHART_BENCHMARKS = {1916: 11.8, 1929: 10.4, 1978: 2.5, 2025: 12.1}
Annual = dict[int, float | None]
FIRST_HISTORICAL_YEAR = 1913
LAST_REVIEWED_YEAR = 2012
REVIEWED_YEAR_ANCHORS = (1916, 1929, 1975, 1976, 1978, 2012)


def cell(rows: Sequence[Sequence[object]], row: int, column: int) -> object:
    """Return a one-based cell; an unexpected layout is an error."""
    if row < 1 or column < 1 or row > len(rows) or column > len(rows[row - 1]):
        raise ValueError("Missing reviewed workbook cell")
    return rows[row - 1][column - 1]


def finite_number(value: object) -> float:
    """Reject booleans, strings and nonfinite numeric values."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError("Expected finite numeric source value")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("Expected finite numeric source value")
    return result


def annual_year(value: object) -> int | None:
    """Recognize calendar years without truncating numeric cells."""
    if type(value) in (int, float):
        if math.isfinite(value) and 1900 <= value <= 2022 and int(value) == value:
            return int(value)
        return None
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}", value.strip()):
        year = int(value.strip())
        return year if 1900 <= year <= 2022 else None
    return None


def extract_grid(
    dataset: str, rows: Sequence[Sequence[object]]
) -> Annual:
    """Extract the reviewed wealth-ranked column; retain missing shares."""
    if dataset not in SERIES_LAYOUTS:
        raise ValueError("Unexpected historical dataset")
    _, header, column, max_year, _ = SERIES_LAYOUTS[dataset]
    if cell(rows, header, column) != "Top 0.01%":
        raise ValueError("Unexpected percentile header")
    if dataset == DATASETS[0]:
        title = cell(rows, 1, 2)
        if not isinstance(title, str) or not title.startswith(
            "Top wealth shares, estimates obtained by capitalizing income"
        ):
            raise ValueError("Unexpected tax-unit table title")
    elif (
        cell(rows, 4, 1) != "Shares of total household wealth"
        or cell(rows, 7, 2) != "Population: equal-split individuals (20+)"
        or cell(rows, 8, 2) != "(% of household wealth)"
    ):
        raise ValueError("Unexpected DINA title, population or wealth unit")

    # The private inspection fixes the physical rows through 2012. Do not
    # continue reading worksheet footnotes as if they were annual observations.
    core_last_row = header + LAST_REVIEWED_YEAR - FIRST_HISTORICAL_YEAR + 1
    if len(rows) < core_last_row:
        raise ValueError(f"{dataset}: reviewed annual table is truncated")
    last_candidate_row = min(len(rows), header + max_year - FIRST_HISTORICAL_YEAR + 1)
    result: Annual = {}
    tail_started = False

    for row_number in range(header + 1, last_candidate_row + 1):
        expected_year = FIRST_HISTORICAL_YEAR + row_number - header - 1
        raw_year = cell(rows, row_number, 1)
        value = cell(rows, row_number, column)
        year = annual_year(raw_year)
        in_core = row_number <= core_last_row

        # A completely empty year/value pair is an absent source key, not a
        # zero or an inferred observation. An unlabelled value inside the
        # reviewed block is ambiguous and must fail closed.
        if raw_year in (None, "") and value in (None, ""):
            continue
        if not in_core and (year is None or year <= LAST_REVIEWED_YEAR):
            # The later DINA rows may end before the worksheet dimension.
            # Ignore footer material, but reject subsequent annual data.
            tail_started = True
            continue
        if year != expected_year or tail_started:
            raise ValueError(
                f"{dataset}: unexpected annual key at row {row_number}; "
                f"expected year {expected_year}"
            )
        if value is None or value == "":
            result[year] = None
        else:
            share = finite_number(value)
            if share < 0:
                raise ValueError(f"{dataset}: negative top-group share at row {row_number}")
            result[year] = 100.0 * share

    if not all(year in result for year in REVIEWED_YEAR_ANCHORS):
        raise ValueError(f"{dataset}: reviewed annual anchor missing")
    return result


def extract_workbook(dataset: str, raw: bytes) -> dict[str, Any]:
    """Read the specific reviewed sheet with cached values, not formulas."""
    openpyxl = import_module("openpyxl")
    workbook = openpyxl.load_workbook(
        io.BytesIO(raw), read_only=True, data_only=True, keep_links=False,
    )
    try:
        name, _, column, _, population = SERIES_LAYOUTS[dataset]
        sheet = workbook[name]
        if not sheet.max_row or sheet.max_row > MAX_ROWS:
            raise ValueError("Unexpected reviewed worksheet dimensions")
        rows = list(sheet.iter_rows(
            min_row=1, max_row=sheet.max_row, min_col=1,
            max_col=column, values_only=True,
        ))
        annual = extract_grid(dataset, rows)
        return {
            "sheet": name,
            "population": population,
            "stored_unit": "fraction-of-household-wealth",
            "annual_share_percent": annual,
            "coverage": {
                "first_year_key": min(annual),
                "last_year_key": max(annual),
                "year_keys": len(annual),
                "missing_year_keys": [
                    year for year in range(FIRST_HISTORICAL_YEAR, max(annual) + 1)
                    if year not in annual
                ],
                "missing_share_years": [year for year, value in annual.items() if value is None],
                "worksheet_rows": sheet.max_row,
                "reviewed_core_last_row": SERIES_LAYOUTS[dataset][1] + 100,
                "last_accepted_year_row": (
                    SERIES_LAYOUTS[dataset][1] + max(annual) - FIRST_HISTORICAL_YEAR + 1
                ),
            },
        }
    finally:
        workbook.close()


def registry_json(registry: Path, path: str) -> dict[str, Any]:
    """Read an immutable registry document without refreshing the source."""
    result = subprocess.run(
        ["git", "-C", str(registry), "show", f"{REGISTRY_COMMIT}:{path}"],
        capture_output=True, text=True, check=True, timeout=30,
    )
    value = json.loads(result.stdout)
    if not isinstance(value, dict):
        raise ValueError("Expected registry JSON object")
    return value


def modern_annual(payload: object) -> dict[str, dict[int, float]]:
    """Compute complete-year aggregate-share conventions for the labelled group."""
    if not isinstance(payload, dict) or set(payload) != {"data"}:
        raise ValueError("Unexpected modern payload")
    rows = payload["data"]
    if not isinstance(rows, list):
        raise ValueError("Unexpected modern record array")
    groups = {"Total", "Top 0.01%"}
    panel: dict[tuple[int, int, str], float] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Unexpected modern record")
        if row.get("unit") != "adult_equal_split" or row.get("group") not in groups:
            continue
        year, month = row.get("year"), row.get("month")
        if type(year) is not int or type(month) is not int or not 1 <= month <= 12:
            raise ValueError("Invalid calendar key")
        group = row["group"]
        key = (year, month, group)
        if key in panel:
            raise ValueError("Duplicate modern group/month")
        value = finite_number(row.get("wealth"))
        if value < 0 or (group == "Total" and value <= 0):
            raise ValueError("Invalid modern wealth aggregate")
        panel[key] = value
    expected = {
        (year, month, group)
        for year in range(1976, 2027)
        for month in range(1, 13 if year < 2026 else 10)
        for group in groups
    }
    if set(panel) != expected:
        raise ValueError("Modern labelled-group grid differs from the pinned release")

    output: dict[str, dict[int, float]] = {
        "mean_monthly_shares": {},
        "ratio_of_annual_sums": {},
        "december_share": {},
    }
    for year in range(1976, 2026):  # September 2026 is not a complete year.
        totals = [panel[year, month, "Total"] for month in range(1, 13)]
        top = [panel[year, month, "Top 0.01%"] for month in range(1, 13)]
        monthly = [100.0 * a / b for a, b in zip(top, totals, strict=True)]
        output["mean_monthly_shares"][year] = fmean(monthly)
        output["ratio_of_annual_sums"][year] = 100.0 * math.fsum(top) / math.fsum(totals)
        output["december_share"][year] = monthly[-1]
    return output


def modern_source(registry: Path, restore: Path) -> dict[str, Any]:
    """Reuse the pinned registry accounting receipt, verifying all three file identities."""
    contract_doc = registry_json(registry, f"acquisitions/contracts/{MODERN}.json")
    receipt = registry_json(registry, MODERN_RECEIPT)
    items = contract_doc["files"]
    names = {
        "raw/online-database.json", "raw/online-database-popul-deflator.json",
        "raw/metadata.json",
    }
    if (
        contract_doc.get("dataset") != MODERN or len(items) != len(names)
        or {item["path"] for item in items} != names
    ):
        raise ValueError("Unexpected modern acquisition contract")
    pins = {item["path"]: item["sha256"] for item in items}
    if (
        receipt.get("identity_verified") is not True
        or receipt.get("aggregate_share_arithmetic_verified") is not True
        or receipt.get("source_hashes") != pins
        or receipt.get("identified_wealth_encoding", {}).get("adult_equal_split")
        != "aggregate"
        or receipt.get("population_checks_passed") is not False
    ):
        raise ValueError("Modern accounting receipt does not support conditional comparison")
    payload = None
    for item in items:
        path = (restore / MODERN / item["path"]).resolve()
        if not path.is_relative_to(restore):
            raise ValueError("Modern file leaves the private restore root")
        raw = verify_bytes(path, item["bytes"], item["sha256"])
        if item["path"] == "raw/online-database.json":
            payload = json.loads(raw)
    return {
        "source_hashes": pins,
        "population_checks_passed": False,
        "aggregate_share_arithmetic_verified": True,
        "diagnostics": receipt["diagnostics"],
        "annual": modern_annual(payload),
    }


def overlap_diagnostics(historical: Annual, modern: Annual) -> dict[str, Any]:
    """Compare nominally matched labels only; never approve a harmonized splice."""
    pairs: list[tuple[int, float]] = []
    for year in sorted(historical.keys() & modern.keys()):
        left, right = historical[year], modern[year]
        if left is not None and right is not None:
            pairs.append((year, right - left))
    if not pairs:
        return {
            "status": "no-observed-overlap",
            "same_definition_verified": False,
            "chart_splice_verified": False,
            "paired_years": 0,
        }
    absolute = [abs(diff) for _, diff in pairs]
    return {
        "status": "conditional-publisher-labelled-diagnostic",
        "same_definition_verified": False,
        "chart_splice_verified": False,
        "paired_years": len(pairs),
        "first_year": pairs[0][0],
        "last_year": pairs[-1][0],
        "median_absolute_difference_pp": median(absolute),
        "root_mean_squared_difference_pp": math.sqrt(fmean(d * d for _, d in pairs)),
        "maximum_absolute_difference_pp": max(absolute),
        "first_common_year_difference_pp": pairs[0][1],
        "boundary_differences_pp": {
            year: diff for year, diff in pairs if year in (1976, 1977, 1978)
        },
        "annual_differences_pp": dict(pairs),
    }


def benchmark_review(annual: Annual, years: Sequence[int]) -> dict[int, dict[str, Any]]:
    """Preserve unavailable benchmarks and report agreement at displayed precision."""
    output: dict[int, dict[str, Any]] = {}
    for year in years:
        value = annual.get(year)
        reference = CHART_BENCHMARKS[year]
        output[year] = {
            "chart_percent": reference,
            "source_percent": value,
            "matches_at_chart_precision": (
                round(value, 1) == reference if value is not None else None
            ),
        }
    return output


def main() -> None:
    """Write a private receipt from the two locally restored, immutable files."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry-checkout", type=Path, required=True)
    parser.add_argument("--restore-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mode", choices=("inspect", "compare"), default="inspect")
    args = parser.parse_args()
    registry = args.registry_checkout.resolve()
    restore = private_path(args.restore_root, registry)
    output = private_path(args.output, registry)
    if output.exists():
        raise FileExistsError("Choose a new private report path")
    reports = {}
    for dataset in DATASETS:
        pin = contract(registry, dataset)
        relative = Path(pin["path"])
        if (
            len(relative.parts) != 2 or relative.parts[0] != "raw"
            or relative.suffix.lower() != ".xlsx"
        ):
            raise ValueError("Unexpected workbook path")
        path = (restore / dataset / relative).resolve()
        if not path.is_relative_to(restore):
            raise ValueError("Workbook path leaves the restored data root")
        raw = verify_bytes(path, pin["bytes"], pin["sha256"])
        detail = (
            extract_workbook(dataset, raw)
            if args.mode == "compare"
            else inspect_workbook(dataset, raw)
        )
        reports[dataset] = {"sha256": pin["sha256"], "bytes": len(raw), **detail}
    receipt = {
        "registry_commit": REGISTRY_COMMIT,
        "source": "private-restore",
        "identity_verified": True,
        "mapping_approved": False,
        "publication_approved": False,
        "datasets": reports,
    }
    if args.mode == "compare":
        modern = modern_source(registry, restore)
        original = reports[DATASETS[0]]["annual_share_percent"]
        updated = reports[DATASETS[1]]["annual_share_percent"]
        primary = modern["annual"]["mean_monthly_shares"]
        receipt.update({
            "reviewed_column_extraction": True,
            "chart_splice_verified": False,
            "modern": modern,
            "historical_benchmarks": {
                DATASETS[0]: benchmark_review(original, (1916, 1929)),
                DATASETS[1]: benchmark_review(updated, (1916, 1929)),
            },
            "modern_benchmarks": benchmark_review(primary, (1978, 2025)),
            "conditional_overlap": {
                name: overlap_diagnostics(updated, annual)
                for name, annual in modern["annual"].items()
            },
            "interpretation": "separate vintages; conditional overlap; no calibration or splice",
        })
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print("Private review created; no harmonized mapping or publication approved.")


if __name__ == "__main__":
    main()
