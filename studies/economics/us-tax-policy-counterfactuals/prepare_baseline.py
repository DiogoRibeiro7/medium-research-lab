"""Build the study's observed baseline from verified, immutable local inputs only."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

CONTRACT = Path(__file__).with_name("baseline-inputs.json")
NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
YEARS = range(1980, 2026)
QUARTERLY = (
    "GDP", "GDPC1", "GPDIC1", "PCECC96", "GDPDEF",
    "W006RC1Q027SBEA", "A074RC1Q027SBEA", "B075RC1Q027SBEA",
)
MONTHLY = ("PAYEMS", "FEDFUNDS")
ANNUAL = ("FYGFDPUB", "FYFR", "FYONET")
MILLION = Decimal(1_000_000)
THOUSAND = Decimal(1_000)


def number(value: str) -> Decimal:
    """Reject missing or non-finite numeric values instead of filling them."""
    result = Decimal(value)
    if not result.is_finite():
        raise ValueError(f"Nonfinite observation: {value}")
    return result


def verified_inputs(workspace: Path) -> tuple[Path, dict[str, Any]]:
    """Independently verify every materialised canonical file against its pin."""
    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    root = workspace / contract["target"]
    for entry in contract["files"]:
        path = root / entry["path"]
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"Missing regular input: {entry['path']}")
        payload = path.read_bytes()
        if (
            len(payload) != entry["bytes"]
            or hashlib.sha256(payload).hexdigest() != entry["sha256"]
        ):
            raise ValueError(f"Input identity mismatch: {entry['path']}")
    return root, contract


def read_series(path: Path, series: str) -> dict[date, Decimal | None]:
    """Preserve native observation dates and explicit missing values."""
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ["observation_date", series]:
            raise ValueError(f"Unexpected header for {series}")
        result: dict[date, Decimal | None] = {}
        for row in reader:
            day = date.fromisoformat(row["observation_date"])
            if day in result or (result and day <= next(reversed(result))):
                raise ValueError(f"Duplicate or unordered date in {series}: {day}")
            value = row[series]
            result[day] = None if value in ("", ".") else number(value)
    if not result:
        raise ValueError(f"Empty series: {series}")
    return result


def quarter_months(start: date) -> tuple[date, date, date]:
    """A calendar-quarter observation is dated on its first day."""
    if start.month not in (1, 4, 7, 10) or start.day != 1:
        raise ValueError(f"Not a quarter start: {start}")
    return tuple(date(start.year, start.month + i, 1) for i in range(3))  # type: ignore[return-value]


def complete_mean(values: list[Decimal | None]) -> Decimal | None:
    """Do not silently turn an incomplete period into a complete one."""
    if not values or any(value is None for value in values):
        return None
    return sum((value for value in values if value is not None), Decimal(0)) / len(values)


def fiscal_gdp(series: dict[date, Decimal | None], year: int) -> Decimal | None:
    """Convert four quarterly SAAR GDP observations to a fiscal-year USD flow."""
    quarters = [date(year - 1, 10, 1), *(date(year, m, 1) for m in (1, 4, 7))]
    return complete_mean([series.get(day) for day in quarters])


def worksheet(archive: zipfile.ZipFile, member: str) -> dict[str, str]:
    """Read cached literal values from a known, pinned OMB one-sheet workbook.

    This is a study-specific extractor for the observed archive layout, not a
    general spreadsheet adapter. Formula caches are read as published, not
    recalculated; an absent numeric value will fail the fiscal coverage check.
    """
    with zipfile.ZipFile(io.BytesIO(archive.read(member))) as workbook:
        if workbook.testzip() is not None:
            raise ValueError(f"Corrupt workbook: {member}")
        book = ET.fromstring(workbook.read("xl/workbook.xml"))
        sheets = book.findall("s:sheets/s:sheet", NS)
        if len(sheets) != 1 or sheets[0].get("name") != "Table":
            raise ValueError(f"Unexpected workbook layout: {member}")
        strings: list[str] = []
        if "xl/sharedStrings.xml" in workbook.namelist():
            root = ET.fromstring(workbook.read("xl/sharedStrings.xml"))
            strings = [
                "".join(t.text or "" for t in entry.findall(".//s:t", NS))
                for entry in root.findall("s:si", NS)
            ]
        sheet = ET.fromstring(workbook.read("xl/worksheets/sheet1.xml"))
        cells: dict[str, str] = {}
        for cell in sheet.findall(".//s:sheetData/s:row/s:c", NS):
            address = cell.attrib["r"]
            if address in cells:
                raise ValueError(f"Duplicate cell: {address}")
            value = cell.findtext("s:v", default="", namespaces=NS)
            if cell.get("t") == "s" and value:
                value = strings[int(value)]
            elif cell.get("t") == "inlineStr":
                value = "".join(t.text or "" for t in cell.findall(".//s:t", NS))
            cells[address] = value
        return cells


def year_rows(cells: dict[str, str], years: range) -> dict[int, str]:
    """Locate only exact historical fiscal-year labels, excluding estimates."""
    rows: dict[int, str] = {}
    for address, value in cells.items():
        if re.fullmatch(r"A\d+", address) and re.fullmatch(r"\d{4}", value):
            year = int(value)
            if year in years:
                if year in rows:
                    raise ValueError(f"Duplicate fiscal year: {year}")
                rows[year] = address[1:]
    if set(rows) != set(years):
        raise ValueError("Incomplete OMB fiscal-year coverage")
    return rows


def omb_history(path: Path) -> list[dict[str, object]]:
    """Use one coherent OMB actuals vintage, FY1980–FY2025, in billions USD."""
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise ValueError("Corrupt OMB archive")
        budget = worksheet(archive, "hist01z1.xlsx")
        debt = worksheet(archive, "hist07z1.xlsx")
        interest = worksheet(archive, "hist03z1.xlsx")
        gdp = worksheet(archive, "hist10z1.xlsx")

    if (
        not budget.get("A1", "").startswith("Table 1.1")
        or "millions of dollars" not in budget.get("A2", "").lower()
        or budget.get("B4") != "Receipts"
        or budget.get("C4") != "Outlays"
        or not debt.get("A1", "").startswith("Table 7.1")
        or "millions of dollars" not in debt.get("B2", "").lower()
        or debt.get("D3") != "Equals: Held by the Public"
        or debt.get("D4") != "Total"
        or not interest.get("A1", "").startswith("Table 3.1")
        or "millions of dollars" not in interest.get("A3", "").lower()
        or interest.get("A22", "").strip() != "Net interest"
        or not gdp.get("A1", "").startswith("Table 10.1")
        or "billions of" not in gdp.get("B3", "").lower()
    ):
        raise ValueError("Unexpected OMB table identity, units or field layout")

    budget_rows = year_rows(budget, YEARS)
    debt_rows = year_rows(debt, YEARS)
    gdp_rows = year_rows(gdp, YEARS)
    interest_cols: dict[int, str] = {}
    for address, value in interest.items():
        match = re.fullmatch(r"([A-Z]+)2", address)
        if match and value.isdigit() and int(value) in YEARS:
            year = int(value)
            if year in interest_cols:
                raise ValueError(f"Duplicate interest year: {year}")
            interest_cols[year] = match[1]
    if set(interest_cols) != set(YEARS):
        raise ValueError("Incomplete net interest coverage")

    result: list[dict[str, object]] = []
    previous_debt: Decimal | None = None
    for year in YEARS:
        br, dr, gr = budget_rows[year], debt_rows[year], gdp_rows[year]
        receipts = number(budget[f"B{br}"]) / THOUSAND
        outlays = number(budget[f"C{br}"]) / THOUSAND
        reported_balance = number(budget[f"D{br}"]) / THOUSAND
        public_debt = number(debt[f"D{dr}"]) / THOUSAND
        gross_debt = number(debt[f"B{dr}"]) / THOUSAND
        internal_debt = number(debt[f"C{dr}"]) / THOUSAND
        net_interest = number(interest[f"{interest_cols[year]}22"]) / THOUSAND
        nominal_gdp = number(gdp[f"B{gr}"])
        if (
            abs(receipts - outlays - reported_balance) > Decimal("0.0015")
            or abs(gross_debt - internal_debt - public_debt) > Decimal("0.0015")
            or nominal_gdp <= 0
            or public_debt <= 0
            or net_interest < 0
        ):
            raise ValueError(f"OMB accounting or sign check failed in FY{year}")
        # Debt change and the cash deficit are not identical; retain the residual.
        residual = None if previous_debt is None else public_debt - previous_debt + (
            receipts - outlays
        )
        result.append({
            "fiscal_year": year,
            "receipts_usd_bn": receipts,
            "outlays_usd_bn": outlays,
            "reported_balance_usd_bn": reported_balance,
            "net_interest_usd_bn": net_interest,
            "primary_outlays_usd_bn": outlays - net_interest,
            "debt_held_public_usd_bn": public_debt,
            "nominal_gdp_usd_bn": nominal_gdp,
            "debt_gdp_pct": 100 * public_debt / nominal_gdp,
            "stock_flow_residual_usd_bn": residual,
        })
        previous_debt = public_debt
    return result


def treasury_rows(path: Path) -> list[dict[str, str]]:
    """Reject incomplete pages and rows not belonging to the requested FY end."""
    document = json.loads(path.read_text(encoding="utf-8"))
    rows = document["data"]
    meta = document["meta"]
    if (
        not rows
        or meta["count"] != len(rows)
        or meta["total-count"] != len(rows)
        or meta["total-pages"] != 1
        or any(row["record_date"] != "2026-09-30" for row in rows)
    ):
        raise ValueError(f"Incomplete or unexpected Treasury response: {path.name}")
    return rows  # type: ignore[no-any-return]


def one_amount(rows: list[dict[str, str]], description: str, column: str) -> Decimal:
    """Select the named total exactly once; never aggregate subtotals."""
    matches = [row for row in rows if row.get("classification_desc") == description]
    if len(matches) != 1:
        raise ValueError(f"Expected one Treasury total: {description}")
    return number(matches[0][column])


def treasury_partial(root: Path) -> dict[str, object]:
    """Treasury API actual amounts are dollars, unlike OMB's million-dollar tables."""
    debt = treasury_rows(root / "debt_to_penny_2026-09-30.json")
    tables = {
        n: treasury_rows(root / f"mts_table_{n}_2026-09-30.json")
        for n in (2, 3, 5, 6)
    }
    if len(debt) != 1:
        raise ValueError("Expected one fiscal-year-end debt observation")
    receipts = one_amount(tables[2], "Total Receipts", "current_fytd_budget_amt")
    outlays = one_amount(tables[2], "Total Outlays", "current_fytd_budget_amt")
    balance = one_amount(
        tables[2], "Total Surplus (+) or Deficit (-)", "current_fytd_budget_amt"
    )
    public = number(debt[0]["debt_held_public_amt"])
    gross = number(debt[0]["tot_pub_debt_out_amt"])
    internal = number(debt[0]["intragov_hold_amt"])
    if (
        abs(receipts - outlays - balance) > Decimal("0.02")
        or abs(gross - internal - public) > Decimal("0.02")
        or receipts != one_amount(tables[3], "Total Receipts", "current_fytd_rcpt_outly_amt")
        or outlays != one_amount(tables[3], "Total Outlays", "current_fytd_rcpt_outly_amt")
        or outlays != one_amount(tables[5], "Total Outlays", "current_fytd_net_outly_amt")
    ):
        raise ValueError("Treasury fiscal totals do not reconcile")
    divisor = MILLION * THOUSAND
    return {
        "fiscal_year": 2026,
        "status": "partial_net_interest_unverified",
        "receipts_usd_bn": receipts / divisor,
        "outlays_usd_bn": outlays / divisor,
        "reported_balance_usd_bn": balance / divisor,
        "debt_held_public_usd_bn": public / divisor,
        "net_interest_usd_bn": None,
        "primary_outlays_usd_bn": None,
    }


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    """Write deterministic CSV with missing fields left blank."""
    if not rows:
        raise ValueError(f"Empty output: {path.name}")
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def prepare(workspace: Path, destination: Path) -> None:
    """Validate all inputs and produce the fiscal, macro and coverage outputs."""
    root, contract = verified_inputs(workspace)
    series = {
        name: read_series(root / f"raw/fred/{name}.csv", name)
        for name in (*QUARTERLY, *MONTHLY, *ANNUAL)
    }
    quarters = [date(y, m, 1) for y in range(1947, 2027) for m in (1, 4, 7, 10)]
    quarters = [day for day in quarters if day <= date(2026, 7, 1)]
    for name in QUARTERLY:
        if set(series[name]) != set(quarters):
            raise ValueError(f"Unexpected quarterly coverage: {name}")
    for name in MONTHLY:
        if any(day.day != 1 for day in series[name]):
            raise ValueError(f"Unexpected monthly dates: {name}")

    macro: list[dict[str, object]] = []
    complete: list[date] = []
    for day in quarters:
        measures = {name: series[name][day] for name in QUARTERLY}
        for name in MONTHLY:
            measures[name] = complete_mean([
                series[name].get(month) for month in quarter_months(day)
            ])
        macro.append({"quarter_start": day.isoformat(), **measures})
        if all(value is not None for value in measures.values()):
            complete.append(day)
    if not complete:
        raise ValueError("No complete macro observations")

    fiscal = omb_history(root / "raw/omb/hist_fy2027.zip")
    partial = treasury_partial(root / "raw/treasury")
    # Keep vintage differences visible; never replace the coherent OMB panel
    # with a mixture of latest-vintage FRED or Treasury data.
    crosschecks: list[dict[str, object]] = []
    for row in fiscal:
        year = int(str(row["fiscal_year"]))
        day = date(year, 9, 30)
        crosschecks.append({
            "fiscal_year": year,
            "fred_receipts_usd_m": series["FYFR"].get(day),
            "fred_outlays_usd_m": series["FYONET"].get(day),
            "fred_debt_usd_bn": series["FYGFDPUB"].get(day),
            "bea_fy_nominal_gdp_usd_bn": fiscal_gdp(series["GDP"], year),
            "omb_receipts_usd_bn": row["receipts_usd_bn"],
            "omb_outlays_usd_bn": row["outlays_usd_bn"],
            "omb_debt_usd_bn": row["debt_held_public_usd_bn"],
            "omb_nominal_gdp_usd_bn": row["nominal_gdp_usd_bn"],
        })
    partial["bea_fy_nominal_gdp_usd_bn"] = fiscal_gdp(series["GDP"], 2026)
    coverage = {
        "registry_commit": contract["commit"],
        "contract_sha256": hashlib.sha256(CONTRACT.read_bytes()).hexdigest(),
        "verified_source_count": len(contract["files"]),
        "fiscal_actuals": {"start": 1980, "end": 2025, "rows": len(fiscal)},
        "quarterly_rows": len(macro),
        "complete_quarters": [day.isoformat() for day in complete],
        "series": {
            name: {
                "start": min(values).isoformat(),
                "end": max(values).isoformat(),
                "observations": len(values),
                "missing": sum(value is None for value in values.values()),
            }
            for name, values in series.items()
        },
        "fy2026": partial,
    }
    destination.mkdir(parents=False, exist_ok=False)
    write_csv(destination / "fiscal-actuals.csv", fiscal)
    write_csv(destination / "quarterly-macro.csv", macro)
    write_csv(destination / "vintage-crosschecks.csv", crosschecks)
    (destination / "coverage.json").write_text(
        json.dumps(coverage, indent=2, sort_keys=True, default=str) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    prepare(args.workspace, args.destination)


if __name__ == "__main__":
    main()
