"""Reconcile federal debt and reverse isolated, finite statutory score windows."""

import argparse
import csv
import hashlib
import json
import runpy
from decimal import Decimal
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
BASE = runpy.run_path(str(HERE / "prepare_baseline.py"))
ZERO = Decimal(0)
YEARS = range(1980, 2026)
OTA = "legislative-scores-ota.csv"
JCT = "legislative-scores-jct.csv"


def scores(folder: Path) -> dict[str, dict[int, Decimal]]:
    """Read only the anchored ERTA package and the ATRA bracket revenue line."""
    paths: dict[str, dict[int, Decimal]] = {"control": {}, "erta-1981": {}, "atra-rates": {}}
    with (folder / OTA).open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["law_id"] != "erta-1981":
                continue
            index = int(row["post_enactment_fiscal_year_index"])
            year = 1982 + index - 1
            if row["source_row"] != "9" or year in paths["erta-1981"]:
                raise ValueError("Invalid or duplicate ERTA line")
            paths["erta-1981"][year] = Decimal(row["estimated_revenue_usd_bn"])

    with (folder / JCT).open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["provision_id"] != "atra-rates":
                continue
            year = int(row["fiscal_year"])
            key = tuple(
                row[k] for k in ("source_id", "law_id", "source_item", "unit", "measure", "role")
            )
            if (
                key
                != (
                    "jcx-1-13",
                    "atra-2012",
                    "I.A.1.a.1",
                    "USD_million",
                    "revenue_score",
                    "selected_component",
                )
                or year in paths["atra-rates"]
            ):
                raise ValueError("Invalid or duplicate ATRA line")
            paths["atra-rates"][year] = Decimal(row["amount"]) / 1000

    for name, window in (("erta-1981", range(1982, 1986)), ("atra-rates", range(2013, 2023))):
        if set(paths[name]) != set(window) or any(
            not q.is_finite() or q >= 0 for q in paths[name].values()
        ):
            raise ValueError(f"Invalid score window for {name}")
    return paths


def simulate(history: list[dict[str, Any]], shock: dict[int, Decimal]) -> list[dict[str, Any]]:
    """Reverse signed receipts scores, holding the observed financing rate fixed."""
    if [r["fiscal_year"] for r in history] != list(YEARS) or not shock.keys() <= set(YEARS[1:]):
        raise ValueError("Invalid fiscal years")
    direct = carry = ZERO
    opening = counter = history[0]["debt_held_public_usd_bn"]
    result = []
    for row in history:
        year = row["fiscal_year"]
        debt = row["debt_held_public_usd_bn"]
        gdp = row["nominal_gdp_usd_bn"]
        receipts = row["receipts_usd_bn"]
        interest = row["net_interest_usd_bn"]
        primary = row["primary_outlays_usd_bn"]
        error = receipts - row["outlays_usd_bn"] - row["reported_balance_usd_bn"]
        if (
            min(debt, gdp) <= 0
            or abs(error) > Decimal("0.0015")
            or primary + interest != row["outlays_usd_bn"]
        ):
            raise ValueError(f"Invalid fiscal accounts in FY{year}")
        q = shock.get(year, ZERO)
        saved = ZERO
        rate = None
        if year > YEARS.start:
            residual = row["stock_flow_residual_usd_bn"]
            if opening + interest + primary - receipts + residual != debt:
                raise ValueError(f"Debt identity failed in FY{year}")
            rate = interest / opening
            # Current receipts only affect financing costs from the following year.
            saved = rate * (opening - counter)
            direct -= q
            carry += saved
            counter += interest - saved + primary - (receipts - q) + residual
            if abs(debt - counter - direct - carry) > Decimal("1e-18"):
                raise ValueError(f"Debt decomposition failed in FY{year}")
        result.append(
            {
                "fiscal_year": year,
                "in_window": year in shock,
                "score_usd_bn": q,
                "balance_error_usd_bn": error,
                "effective_rate": rate,
                "stock_flow_residual_usd_bn": row["stock_flow_residual_usd_bn"],
                "interest_saved_usd_bn": saved,
                "cumulative_direct_usd_bn": direct,
                "cumulative_interest_usd_bn": carry,
                "observed_debt_usd_bn": debt,
                "counterfactual_debt_usd_bn": counter,
                "debt_avoided_usd_bn": debt - counter,
                "observed_debt_gdp_pct": 100 * debt / gdp,
                "counterfactual_debt_gdp_pct": 100 * counter / gdp,
            }
        )
        opening = debt
    return result


def digest(path: Path) -> str:
    """Identify exact input and output bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(workspace: Path, destination: Path) -> None:
    """Verify all canonical inputs before producing annual CSVs and a receipt."""
    root, contract = BASE["verified_inputs"](workspace)
    history = BASE["omb_history"](root / "raw/omb/hist_fy2027.zip")
    runs = {name: simulate(history, path) for name, path in scores(HERE).items()}
    destination.mkdir(parents=True, exist_ok=True)
    outputs = {}
    for name, rows in runs.items():
        path = destination / f"{name}.csv"
        BASE["write_csv"](path, rows)
        outputs[path.name] = digest(path)
    inputs = [OTA, JCT, "baseline-inputs.json", "prepare_baseline.py", "m0.py"]
    receipt = {
        "data_commit": contract["commit"],
        "inputs": {f: digest(HERE / f) for f in inputs},
        "outputs": outputs,
    }
    (destination / "receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    run(args.workspace, args.destination)
