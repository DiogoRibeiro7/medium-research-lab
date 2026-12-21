"""Verify canonical and offline platform replay receipts against reviewed evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any

STUDY = Path(__file__).resolve().parent
AUDIT_KEYS = (
    "country",
    "year",
    "cadence_seconds",
    "invalid_source_rows",
    "complete_hours",
    "missing_hours",
    "first_timestamp",
    "last_timestamp",
    "sha256",
    "bytes",
)


def numeric_difference(expected: Any, actual: Any) -> float:
    """Compare nested JSON exactly in structure, permitting finite numeric roundoff."""
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or expected.keys() != actual.keys():
            raise ValueError("JSON object keys differ")
        return max((numeric_difference(v, actual[k]) for k, v in expected.items()), default=0.0)
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(expected) != len(actual):
            raise ValueError("JSON list lengths differ")
        return max(
            (numeric_difference(a, b) for a, b in zip(expected, actual, strict=True)), default=0.0
        )
    if type(expected) in (float, int):
        if type(actual) not in (float, int) or not math.isfinite(actual):
            raise ValueError("nonfinite or nonnumeric replay result")
        return abs(float(expected) - float(actual))
    if type(expected) is not type(actual) or expected != actual:
        raise ValueError("JSON scalar values differ")
    return 0.0


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(
    canonical_report: Path,
    offline_report: Path,
    canonical_baseline: Path,
    offline_baseline: Path,
) -> dict[str, object]:
    contract_path = STUDY / "raw-contract.json"
    contract = json.loads(contract_path.read_bytes())
    pins = {item["sha256"]: item["bytes"] for item in contract["files"]}
    source_audit = json.loads((STUDY / "source-audit.json").read_bytes())["files"]
    reference = json.loads((STUDY / "baseline-validation.json").read_bytes())
    if len(pins) != 40:
        raise ValueError("expected independent 40-file pins")
    modes: list[dict[str, object]] = []
    for mode, receipt_path, baseline_path in (
        ("registry", canonical_report, canonical_baseline),
        ("cache", offline_report, offline_baseline),
    ):
        receipt = json.loads(receipt_path.read_bytes())
        if len(receipt["contracts"]) != 1 or receipt["unique_destinations"] != 40:
            raise ValueError("unexpected SDK contract count")
        record = receipt["contracts"][0]
        if (
            record["commit"] != contract["commit"]
            or record["repository"] != contract["repository"]
            or record["dataset"] != contract["dataset"]
            or record["contract_sha256"] != _digest(contract_path)
            or len(record["files"]) != 40
        ):
            raise ValueError("SDK receipt identity mismatch")
        if {f["sha256"]: f["size_bytes"] for f in record["files"]} != pins:
            raise ValueError("SDK receipt pins do not match")
        if any(f["transport"] != mode for f in record["files"]):
            raise ValueError("unexpected SDK transport")
        if mode == "cache" and receipt["cache_hits"] != 40:
            raise ValueError("offline replay did not use all cache entries")

        baseline = json.loads(baseline_path.read_bytes())
        actual_audit = baseline["source_files"]
        for expected, actual in zip(source_audit, actual_audit, strict=True):
            for key in AUDIT_KEYS:
                if expected[key] != actual[key]:
                    raise ValueError(f"{mode}: source audit mismatch: {key}")
        for key in ("training", "validation", "test"):
            if baseline[key] != reference[key]:
                raise ValueError(f"{mode}: split or holdout mismatch: {key}")
        max_diff = max(
            numeric_difference(reference[key], baseline[key])
            for key in ("training_scales_mw", "validation_results")
        )
        if max_diff > 1e-5:
            raise ValueError("baseline replay differs beyond absolute numerical tolerance")
        modes.append(
            {
                "transport": mode,
                "verified_files": len(record["files"]),
                "verified_bytes": sum(pins.values()),
                "cache_hits": receipt["cache_hits"],
                "receipt_sha256": _digest(receipt_path),
                "baseline_output_sha256": _digest(baseline_path),
                "source_audit_exact": True,
                "maximum_reported_baseline_absolute_difference": max_diff,
            }
        )
    return {
        "schema_version": 1,
        "registry_commit": contract["commit"],
        "raw_contract_sha256": _digest(contract_path),
        "replays": modes,
        "training": reference["training"],
        "validation": reference["validation"],
        "holdout_scored": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--canonical-report", type=Path, required=True)
    parser.add_argument("--offline-report", type=Path, required=True)
    parser.add_argument("--canonical-baseline", type=Path, required=True)
    parser.add_argument("--offline-baseline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    evidence = verify(
        args.canonical_report, args.offline_report, args.canonical_baseline, args.offline_baseline
    )
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(evidence, output, indent=2, allow_nan=False)
        output.write("\n")


if __name__ == "__main__":
    main()
