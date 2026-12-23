"""Reproduce one illustrative forecast without selecting a day or seed by error.

Select the earliest eligible UTC origin and seed 0. Fit the frozen
configurations on the original training split, then verify the entire
test-prediction hash before releasing the selected 24-hour excerpt.
Never use these examples for new performance estimates or model selection.
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from confirmation import (
    STUDY,
    configure_runtime,
    diagnostics,
    fit_forecast,
    prepare_confirmation,
    read_freeze,
    settings_for,
    sha256,
    write_json,
)
from source_data import load_materialised_panel
from windows import COUNTRIES

SEED = 0
METHODS = ("cooperative", "compute-matched-independent")


def select_first(rows: list[dict[str, str]]) -> str:
    """Choose the earliest eligible date, ignoring every loss column."""
    if not rows:
        raise ValueError("no eligible dates")
    from datetime import date

    parsed = [date.fromisoformat(row["origin_utc"]) for row in rows]
    if parsed != sorted(set(parsed)):
        raise ValueError("origins must be unique and chronological")
    return parsed[0].isoformat()


def replay(workspace: Path) -> dict[str, Any]:
    """Bind the example to the existing confirmation receipts and frozen plan."""
    plan = read_freeze()
    report_path = STUDY / "confirmation-results.json"
    report = json.loads(report_path.read_bytes())
    directory = STUDY / "evidence" / "confirmation"
    if (
        report["confirmation_plan_sha256"] != sha256(STUDY / "confirmation-plan.json")
        or report["metadata"]["runner_sha256"] != sha256(STUDY / "confirmation.py")
        or not report["holdout_scored"]
    ):
        raise ValueError("confirmation report does not match the freeze")
    for filename in ("seed-00.json", "seed-00.csv", "baselines.csv"):
        if sha256(directory / filename) != report["evidence_sha256"][filename]:
            raise ValueError(f"receipt changed: {filename}")

    with (directory / "baselines.csv").open(encoding="utf-8", newline="") as file:
        baseline_rows = list(csv.DictReader(file))
    with (directory / "seed-00.csv").open(encoding="utf-8", newline="") as file:
        seed_rows = list(csv.DictReader(file))
    date = select_first(baseline_rows)
    if [r["origin_utc"] for r in baseline_rows] != [r["origin_utc"] for r in seed_rows]:
        raise ValueError("seed and baseline calendars differ")
    configure_runtime(plan)
    panel, _ = load_materialised_panel(STUDY / "raw-contract.json", workspace)
    data = prepare_confirmation(panel, plan)
    origins = [datetime.fromtimestamp(t, UTC).date().isoformat() for t in data.test.origins]
    if origins != [row["origin_utc"] for row in baseline_rows] or origins[0] != date:
        raise ValueError("eligible forecast origins changed")
    if (
        dict(zip(COUNTRIES, data.scales.tolist(), strict=True))
        != report["metadata"]["training_scales_mw"]
    ):
        raise ValueError("training-only scales differ")

    # Retain derived hourly means, not any raw API file or full prediction array.
    ridge = data.baseline_predictions["ridge"]
    ridge_daily, _ = diagnostics(ridge, data.test, data.scales)
    np.testing.assert_allclose(
        ridge_daily, [float(row["ridge"]) for row in baseline_rows], rtol=0, atol=1e-12
    )
    forecasts = {"actual": data.test.actual_mw[0].tolist(), "ridge": ridge[0].tolist()}
    hashes: dict[str, str] = {}
    receipt = json.loads((directory / "seed-00.json").read_bytes())
    for label in METHODS:
        config, mode, settings = settings_for(plan, label)
        record, prediction = fit_forecast(
            data.train, data.test, data.scales, config, mode, SEED, settings, label
        )
        digest = str(record["prediction_sha256"])
        if digest != receipt["runs"][label]["prediction_sha256"]:
            raise RuntimeError(f"full test prediction hash mismatch: {label}")
        daily, _ = diagnostics(prediction, data.test, data.scales)
        np.testing.assert_allclose(
            daily, [float(row[label]) for row in seed_rows], rtol=0, atol=1e-12
        )
        forecasts[label] = prediction[0].tolist()
        hashes[label] = digest
        print(f"Verified full prediction digest: {label}", flush=True)

    return {
        "schema_version": 1,
        "report_sha256": sha256(report_path),
        "raw_contract_sha256": plan["raw_contract_sha256"],
        "selection_rule": "earliest eligible UTC origin; seed 0; independent of losses",
        "seed": SEED,
        "origin_utc": date,
        "countries": list(COUNTRIES),
        "utc_hours": list(range(24)),
        "unit": "MW",
        "full_test_prediction_sha256": hashes,
        "values": forecasts,
        "source": "Fraunhofer ISE Energy-Charts hourly means; pinned data registry snapshot",
        "licence": "CC BY 4.0, subject to the source response terms; see raw-contract.json",
        "interpretation": "Illustrative only; not a new experiment or a representative day.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    write_json(args.output, replay(args.workspace))


if __name__ == "__main__":
    main()
