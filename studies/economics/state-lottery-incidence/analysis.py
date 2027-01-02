"""Reproduce the fiscal scale and geographic variation of US state lotteries.

Read only committed, digest-verified registry inputs. No survey inference,
new acquisition, or extrapolation from state sales to individual income.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

YEARS = tuple(range(2012, 2025))
STATES = frozenset((
    "01", "02", "04", "05", "06", "08", "09", "10", "12", "13",
    "15", "16", "17", "18", "19", "20", "21", "22", "23", "24",
    "25", "26", "27", "28", "29", "30", "31", "32", "33", "34",
    "35", "36", "37", "38", "39", "40", "41", "42", "44", "45",
    "46", "47", "48", "49", "50", "51", "53", "54", "55", "56",
))
POP_VINTAGES = {"population_2020": tuple(range(2012, 2020)),
                "population_2025": tuple(range(2020, 2025))}
PIN_FILE = Path(__file__).with_name("inputs.json")
MONEY = ("sales", "prizes", "administration", "proceeds", "retention", "residual")
SOURCE_FIELDS = (
    "ticket_sales", "prizes", "administration", "published_proceeds",
    "sales_less_prizes", "accounting_residual",
)


@dataclass(frozen=True)
class Account:
    """Published amounts in thousands of nominal US dollars."""

    year: int
    fips: str
    name: str
    sales: int
    prizes: int
    administration: int
    proceeds: int
    retention: int
    residual: int

    def __post_init__(self) -> None:
        if min(self.sales, self.prizes, self.administration, self.proceeds) < 0:
            raise ValueError("Negative published amount")
        if self.retention != self.sales - self.prizes:
            raise ValueError("Incorrect gross retention")
        if self.residual != self.retention - self.administration - self.proceeds:
            raise ValueError("Incorrect accounting residual")


def verified(root: Path, entry: dict[str, str]) -> Path:
    """Reject missing, changed or non-local inputs before parsing."""
    path = (root / entry["path"]).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("Input escapes registry root")
    if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
        raise ValueError(f"Digest mismatch: {entry['path']}")
    return path


def accounts(path: Path) -> dict[tuple[int, str], Account]:
    """Validate the complete four-account panel and national/state reconciliation."""
    result: dict[tuple[int, str], Account] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            item = Account(
                int(row["fiscal_year"]), row["state_fips"], row["geography"],
                *(int(row[f"{field}_usd_thousands"]) for field in SOURCE_FIELDS),
            )
            key = item.year, item.fips
            if key in result:
                raise ValueError(f"Duplicate account: {key}")
            result[key] = item
    expected = {(year, state) for year in YEARS for state in STATES | {"00"}}
    if set(result) != expected:
        raise ValueError("Incomplete or unexpected account coverage")
    for year in YEARS:
        for amount in MONEY:
            reported = getattr(result[year, "00"], amount)
            total = sum(getattr(result[year, state], amount) for state in STATES)
            if reported != total:
                raise ValueError(f"National reconciliation failed for {year}, {amount}")
    return result


def population(path: Path, years: Sequence[int]) -> dict[tuple[int, str], int]:
    """Read July 1 estimates for exactly the 50 fiscal-panel states."""
    result: dict[tuple[int, str], int] = {}
    with path.open(encoding="latin-1", newline="") as handle:
        for row in csv.DictReader(handle):
            state = row["STATE"].zfill(2)
            if row["SUMLEV"].zfill(3) != "040" or state not in STATES:
                continue
            for year in years:
                key = year, state
                value = int(row[f"POPESTIMATE{year}"])
                if value <= 0 or key in result:
                    raise ValueError(f"Invalid population observation: {key}")
                result[key] = value
    if set(result) != {(year, state) for year in years for state in STATES}:
        raise ValueError("Incomplete population coverage")
    return result


def cpi(path: Path) -> dict[int, float]:
    """Load national calendar-year CPI; 2024 index is used as the real base."""
    document = json.loads(path.read_bytes())
    result: dict[int, float] = {}
    for item in document[1]:
        if item["countryiso3code"] != "USA":
            continue
        year = int(item["date"])
        if year not in YEARS:
            continue
        value = float(item["value"])
        if (
            item["indicator"]["id"] != "FP.CPI.TOTL" or year in result
            or not math.isfinite(value) or value <= 0
        ):
            raise ValueError(f"Invalid CPI observation: {year}")
        result[year] = value
    if set(result) != set(YEARS):
        raise ValueError("Incomplete CPI coverage")
    return result


def rate(numerator: float, denominator: float) -> float | None:
    """A zero denominator is undefined, never a zero retention rate."""
    return numerator / denominator if denominator else None


def growth(first: float, last: float) -> float:
    """Percent change, not percentage-point change."""
    if first <= 0:
        raise ValueError("Growth requires a positive baseline")
    return 100 * (last / first - 1)


def percentile(values: Sequence[float], share: float) -> float:
    """Linear-interpolated empirical quantile (Hyndman-Fan type 7)."""
    if not values or not 0 <= share <= 1:
        raise ValueError("Invalid quantile input")
    ordered = sorted(values)
    position = (len(ordered) - 1) * share
    lower = math.floor(position)
    upper = math.ceil(position)
    return ordered[lower] + (position - lower) * (ordered[upper] - ordered[lower])


def year_metrics(
    panel: dict[tuple[int, str], Account],
    pop: dict[tuple[int, str], int],
    prices: dict[int, float],
    year: int,
) -> dict[str, Any]:
    """Ratio-of-totals estimands; never average state ratios nationally."""
    total = panel[year, "00"]
    denominator = sum(pop[year, state] for state in STATES)
    positive = [
        state for state in sorted(STATES) if panel[year, state].sales > 0
    ]
    positive_population = sum(pop[year, state] for state in positive)
    factor = prices[2024] / prices[year]
    result: dict[str, Any] = {
        "year": year,
        "population_vintage": 2020 if year < 2020 else 2025,
        "resident_population_50_states": denominator,
        "positive_sales_states": len(positive),
        "positive_sales_population": positive_population,
        "cpi_index": prices[year],
        "payout_share": rate(total.prizes, total.sales),
        "gross_retention_share": rate(total.retention, total.sales),
        "published_proceeds_share": rate(total.proceeds, total.sales),
        "positive_sales_retention_2024_usd_per_resident": (
            sum(panel[year, s].retention for s in positive)
            * 1000 * factor / positive_population
        ),
    }
    for key in MONEY:
        nominal = getattr(total, key) * 1000
        result[f"{key}_nominal_usd"] = nominal
        result[f"{key}_2024_usd"] = nominal * factor
        result[f"{key}_2024_usd_per_resident"] = nominal * factor / denominator
    return result


def state_metrics(
    panel: dict[tuple[int, str], Account], pop: dict[tuple[int, str], int]
) -> list[dict[str, Any]]:
    """One row per state in 2024; place-of-sale aggregates, not personal losses."""
    result = []
    for state in sorted(STATES):
        row = panel[2024, state]
        residents = pop[2024, state]
        result.append({
            "state_fips": state, "state": row.name, "population": residents,
            "positive_sales": row.sales > 0,
            "sales_usd": row.sales * 1000,
            "retention_usd": row.retention * 1000,
            "proceeds_usd": row.proceeds * 1000,
            "sales_usd_per_resident": row.sales * 1000 / residents,
            "retention_usd_per_resident": row.retention * 1000 / residents,
            "proceeds_usd_per_resident": row.proceeds * 1000 / residents,
            "gross_retention_share": rate(row.retention, row.sales),
            "published_proceeds_share": rate(row.proceeds, row.sales),
        })
    return result


def analyse(
    panel: dict[tuple[int, str], Account],
    pop: dict[tuple[int, str], int],
    prices: dict[int, float],
) -> dict[str, Any]:
    """Summarize scale, trends, geographic dispersion and robustness."""
    national = [year_metrics(panel, pop, prices, year) for year in YEARS]
    by_year = {row["year"]: row for row in national}
    states = state_metrics(panel, pop)
    active = [row for row in states if row["positive_sales"]]
    rates = [row["retention_usd_per_resident"] for row in active]
    first, last = by_year[2012], by_year[2024]
    summary: dict[str, Any] = {
        "national": national,
        "states_2024": states,
        "real_total_change_2012_2024_percent": {
            key: growth(first[f"{key}_2024_usd"], last[f"{key}_2024_usd"])
            for key in ("sales", "retention", "proceeds")
        },
        "nominal_total_change_2012_2024_percent": {
            key: growth(first[f"{key}_nominal_usd"], last[f"{key}_nominal_usd"])
            for key in ("sales", "retention", "proceeds")
        },
        # Do not compute a per-resident change across the 2020 rebasing boundary.
        "real_per_resident_change_percent": {
            f"{start}_{end}": {
                key: growth(
                    by_year[start][f"{key}_2024_usd_per_resident"],
                    by_year[end][f"{key}_2024_usd_per_resident"],
                )
                for key in ("sales", "retention", "proceeds")
            }
            for start, end in ((2012, 2019), (2020, 2024))
        },
        "positive_sales_states_2024_retention_per_resident": {
            "n": len(rates), "min": min(rates), "q1": percentile(rates, 0.25),
            "median": statistics.median(rates), "q3": percentile(rates, 0.75),
            "max": max(rates),
        },
        "largest_panel_accounting_residuals": [
            {
                "state": row.name, "residual_usd": row.residual * 1000,
                "year": row.year,
            }
            for row in sorted(
                (r for r in panel.values() if r.fips != "00"),
                key=lambda r: (-abs(r.residual), r.year, r.fips),
            )[:5]
        ],
    }
    # Keep the fixed-state comparison separate from the changing positive-sales denominator.
    fixed_states = sorted(
        s for s in STATES if all(panel[y, s].sales > 0 for y in range(2020, 2025))
    )
    fixed_values = {
        str(y): sum(panel[y, s].retention for s in fixed_states)
        * 1000 * prices[2024] / prices[y] / sum(pop[y, s] for s in fixed_states)
        for y in range(2020, 2025)
    }
    summary["fixed_positive_sales_states_2020_2024"] = {
        "n": len(fixed_states), "fips": fixed_states,
        "real_retention_per_resident": fixed_values,
        "change_percent": growth(fixed_values["2020"], fixed_values["2024"]),
    }
    return summary


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """Save deterministic machine-readable aggregate tables."""
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv: Sequence[str] | None = None) -> int:
    """Verify all registry source identities and produce a fresh result directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    pins = json.loads(PIN_FILE.read_text(encoding="utf-8"))
    files = {key: verified(args.registry, entry) for key, entry in pins["files"].items()}
    pop = {}
    for key, years in POP_VINTAGES.items():
        pop.update(population(files[key], years))
    result = analyse(accounts(files["accounts"]), pop, cpi(files["cpi"]))
    result["input_pins"] = pins
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "summary.json").write_text(
        json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )
    write_csv(args.output / "national.csv", result["national"])
    write_csv(args.output / "states_2024.csv", result["states_2024"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
