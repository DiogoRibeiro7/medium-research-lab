"""Offline synthetic checks for the US tax-policy observed baseline."""

from __future__ import annotations

import hashlib
import io
import json
import runpy
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path
from xml.sax.saxutils import escape

import pytest

STUDY = (
    Path(__file__).resolve().parents[1]
    / "studies/economics/us-tax-policy-counterfactuals"
)
BASELINE = runpy.run_path(str(STUDY / "prepare_baseline.py"))


def test_pinned_input_contract_is_complete() -> None:
    contract = json.loads((STUDY / "baseline-inputs.json").read_text(encoding="utf-8"))
    assert contract["layer"] == "canonical"
    assert len(contract["files"]) == 19
    assert len({entry["path"] for entry in contract["files"]}) == 19
    for entry in contract["files"]:
        assert len(entry["sha256"]) == 64
        assert entry["bytes"] > 0
        assert f"/{contract['commit']}/datasets/{contract['dataset']}/" in entry["url"]


def test_fiscal_year_uses_four_saar_quarters() -> None:
    data = {
        date(1979, 7, 1): Decimal(999),
        date(1979, 10, 1): Decimal(100),
        date(1980, 1, 1): Decimal(120),
        date(1980, 4, 1): Decimal(140),
        date(1980, 7, 1): Decimal(160),
        date(1980, 10, 1): Decimal(999),
    }
    assert BASELINE["fiscal_gdp"](data, 1980) == Decimal(130)
    del data[date(1980, 7, 1)]
    assert BASELINE["fiscal_gdp"](data, 1980) is None


def test_monthly_aggregation_never_fills_missing_observations() -> None:
    assert BASELINE["quarter_months"](date(1954, 7, 1)) == (
        date(1954, 7, 1),
        date(1954, 8, 1),
        date(1954, 9, 1),
    )
    assert BASELINE["complete_mean"]([Decimal(1), Decimal(2), Decimal(3)]) == 2
    assert BASELINE["complete_mean"]([Decimal(1), None, Decimal(3)]) is None
    with pytest.raises(ValueError, match="Not a quarter start"):
        BASELINE["quarter_months"](date(1954, 8, 1))


def test_reject_duplicate_observation_and_nonfinite_value(tmp_path: Path) -> None:
    path = tmp_path / "GDP.csv"
    path.write_text(
        "observation_date,GDP\n1980-01-01,100\n1980-01-01,101\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="Duplicate or unordered"):
        BASELINE["read_series"](path, "GDP")
    path.write_text("observation_date,GDP\n1980-01-01,NaN\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Nonfinite"):
        BASELINE["read_series"](path, "GDP")


def workbook(cells: dict[str, str]) -> bytes:
    """Minimal synthetic workbook using the actual OMB worksheet layout."""
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rows: dict[str, list[str]] = {}
    for address, value in cells.items():
        row = "".join(c for c in address if c.isdigit())
        cell = (
            f'<c r="{address}" t="inlineStr"><is><t>{escape(value)}</t></is></c>'
        )
        rows.setdefault(row, []).append(cell)
    sheet = "".join(
        f'<row r="{row}">{"".join(items)}</row>' for row, items in rows.items()
    )
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr(
            "xl/workbook.xml", f'<workbook xmlns="{ns}"><sheets>'
            '<sheet name="Table"/></sheets></workbook>'
        )
        archive.writestr(
            "xl/worksheets/sheet1.xml",
            f'<worksheet xmlns="{ns}"><sheetData>{sheet}</sheetData></worksheet>',
        )
    return stream.getvalue()


def test_omb_fiscal_units_and_stock_flow_residual(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(BASELINE["omb_history"].__globals__, "YEARS", range(1980, 1982))
    tables = {
        "hist01z1.xlsx": {
            "A1": "Table 1.1", "A2": "(in millions of dollars)",
            "B4": "Receipts", "C4": "Outlays",
            "A5": "1980", "B5": "1000", "C5": "1100", "D5": "-100",
            "A6": "1981", "B6": "1000", "C6": "1200", "D6": "-200",
            "A7": "1982 estimate", "B7": "999999",
        },
        "hist07z1.xlsx": {
            "A1": "Table 7.1", "B2": "In Millions of Dollars",
            "D3": "Equals: Held by the Public", "D4": "Total",
            "A5": "1980", "B5": "700", "C5": "200", "D5": "500",
            "A6": "1981", "B6": "930", "C6": "200", "D6": "730",
        },
        "hist03z1.xlsx": {
            "A1": "Table 3.1", "A3": "In millions of dollars:",
            "A22": "Net interest", "B2": "1980", "C2": "1981",
            "B22": "40", "C22": "50",
        },
        "hist10z1.xlsx": {
            "A1": "Table 10.1", "B3": "GDP (in billions of dollars)",
            "A5": "1980", "B5": "2", "A6": "1981", "B6": "2.5",
        },
    }
    path = tmp_path / "omb.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for name, cells in tables.items():
            archive.writestr(name, workbook(cells))
    rows = BASELINE["omb_history"](path)
    assert [row["fiscal_year"] for row in rows] == [1980, 1981]
    assert rows[1]["net_interest_usd_bn"] == Decimal("0.05")
    assert rows[1]["primary_outlays_usd_bn"] == Decimal("1.15")
    assert rows[1]["stock_flow_residual_usd_bn"] == Decimal("0.03")
    assert rows[0]["stock_flow_residual_usd_bn"] is None


def test_treasury_requires_complete_exact_page(tmp_path: Path) -> None:
    path = tmp_path / "table.json"
    meta = {"count": 1, "total-count": 1, "total-pages": 1}
    document = {
        "data": [{"record_date": "2026-09-30", "classification_desc": "Total Receipts",
                  "current_fytd_budget_amt": "1234567890.12"}],
        "meta": meta,
    }
    path.write_text(json.dumps(document), encoding="utf-8")
    rows = BASELINE["treasury_rows"](path)
    assert BASELINE["one_amount"](
        rows, "Total Receipts", "current_fytd_budget_amt"
    ) == Decimal("1234567890.12")
    with pytest.raises(ValueError, match="Expected one Treasury total"):
        BASELINE["one_amount"](rows + rows, "Total Receipts", "current_fytd_budget_amt")
    meta["total-pages"] = 2
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(ValueError, match="Incomplete or unexpected"):
        BASELINE["treasury_rows"](path)


def test_pinned_bytes_rechecked_offline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "inputs"
    root.mkdir()
    raw = root / "example.csv"
    raw.write_bytes(b"abc")
    contract = tmp_path / "contract.json"
    contract.write_text(json.dumps({
        "target": "inputs",
        "files": [{
            "path": "example.csv",
            "bytes": 3,
            "sha256": hashlib.sha256(b"abc").hexdigest(),
        }],
    }), encoding="utf-8")
    monkeypatch.setitem(BASELINE["verified_inputs"].__globals__, "CONTRACT", contract)
    assert BASELINE["verified_inputs"](tmp_path)[0] == root
    raw.write_bytes(b"abd")
    with pytest.raises(ValueError, match="Input identity mismatch"):
        BASELINE["verified_inputs"](tmp_path)
