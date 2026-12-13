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
import re
import subprocess
from collections.abc import Sequence
from importlib import import_module
from pathlib import Path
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


def main() -> None:
    """Write a private receipt from the two locally restored, immutable files."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry-checkout", type=Path, required=True)
    parser.add_argument("--restore-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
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
        reports[dataset] = {
            "sha256": pin["sha256"],
            "bytes": len(raw),
            **inspect_workbook(dataset, raw),
        }
    receipt = {
        "registry_commit": REGISTRY_COMMIT,
        "source": "private-restore",
        "identity_verified": True,
        "mapping_approved": False,
        "publication_approved": False,
        "datasets": reports,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print("Private workbook review aid created; no extraction mapping approved.")


if __name__ == "__main__":
    main()
