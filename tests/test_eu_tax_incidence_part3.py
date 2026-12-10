"""Offline tests for the Part 3 fuel excise analysis of the eu-tax-incidence study."""

import importlib.util
import json
import math
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path
from random import Random
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
PART = ROOT / "studies" / "economics" / "eu-tax-incidence" / "parts" / "fuel-excise-pass-through"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("fuel_excise_pass_through", PART / "analysis.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


analysis = _load()

CONFIG: dict[str, Any] = {
    "treated": "IT",
    "spell_tolerance": 2.0,
    "step_threshold": 20.0,
    "tax_screen": 10.0,
    "rigidity_change": 1.0,
    "minimum_donors": 5,
    "step_window": 3,
    "within_italy": {"treated_product": "diesel", "comparison_product": "heating_oil"},
}
EPISODE: dict[str, Any] = {
    "id": "cut",
    "products": ["diesel"],
    "onset_search": ["2024-06-01", "2024-08-31"],
    "pre_weeks": 26,
    "pre_from_previous_step": False,
    "primary_post_weeks": 8,
    "extended_end": None,
    "sensitivity_pre_end": None,
}
VAT = 0.22


def _panel(pass_through: float, *, seed: int = 1, extra: dict[str, str] | None = None) -> Any:
    """Weekly prices for Italy and ten donors; Italy cuts excise by 200 at week 30."""
    rng = Random(seed)
    weeks = [date(2024, 1, 1) + timedelta(days=7 * t) for t in range(52)]
    common = [800 + 40 * math.sin(t / 5.0) + 2 * t for t in range(52)]
    with_tax: dict[tuple[str, str], list[float | None]] = {}
    net: dict[tuple[str, str], list[float | None]] = {}
    geos = ["IT"] + [f"D{j}" for j in range(10)]
    for k, geo in enumerate(geos):
        level = 20.0 * k
        loading = 0.8 + 0.04 * k
        for product, excise in (("diesel", 600.0), ("heating_oil", 400.0)):
            n_path: list[float | None] = []
            p_path: list[float | None] = []
            for t in range(52):
                n = level + loading * common[t] + rng.gauss(0, 1.0)
                e = excise
                if geo == "IT" and product == "diesel" and t >= 30:
                    e = excise - 200.0
                    n += (1 - pass_through) * 200.0
                if extra and extra.get(geo) == "tax" and t >= 32:
                    e = excise - 50.0
                if extra and extra.get(geo) == "rigid":
                    n = 700.0
                n_path.append(n)
                p_path.append((n + e) * (1 + VAT))
            net[(geo, product)] = n_path
            with_tax[(geo, product)] = p_path
    vat = {(g, p): VAT for g in geos for p in ("diesel", "heating_oil")}
    return analysis.Panel(weeks, with_tax, net), vat


def _excise(panel: Any) -> dict[str, list[float | None]]:
    return {
        p: analysis.recovered_excise(panel.with_tax[("IT", p)], panel.net[("IT", p)], VAT)
        for p in ("diesel", "heating_oil")
    }


@pytest.mark.parametrize("truth", [1.0, 0.6, 0.0])
def test_recovers_pass_through(truth: float) -> None:
    panel, vat = _panel(truth)
    record = analysis.run_episode(panel, vat, _excise(panel), EPISODE, "diesel", CONFIG)
    assert record["status"] == "estimated"
    assert record["onset_week"] == "2024-07-29"
    assert record["delta_excise"] == pytest.approx(-200.0, abs=1e-6)
    assert record["theta"] == pytest.approx(truth, abs=0.05)
    assert record["first_week_gap"] == pytest.approx((1 - truth) * 200.0, abs=8.0)


def test_screens_exclude_tax_change_and_rigid_donors() -> None:
    panel, vat = _panel(0.8, extra={"D0": "tax", "D1": "rigid"})
    record = analysis.run_episode(panel, vat, _excise(panel), EPISODE, "diesel", CONFIG)
    assert record["excluded"]["D0"].startswith("tax change in week")
    assert record["excluded"]["D1"] == "rigid net price"
    assert "D0" not in record["donors"] and "D1" not in record["donors"]


def test_too_few_donors_is_reported_not_estimated() -> None:
    panel, vat = _panel(0.8)
    config = CONFIG | {"minimum_donors": 50}
    record = analysis.run_episode(panel, vat, _excise(panel), EPISODE, "diesel", config)
    assert record["status"] == "too few donors"
    assert "theta" not in record


def test_within_italy_and_heating_oil_placebo() -> None:
    panel, vat = _panel(0.5)
    excise = _excise(panel)
    record = analysis.run_episode(panel, vat, excise, EPISODE, "diesel", CONFIG)
    within = analysis.within_italy(panel, excise, record, CONFIG)
    assert within["heating_oil_excise_change"] == pytest.approx(0.0, abs=1e-9)
    assert within["theta"] == pytest.approx(0.5, abs=0.05)
    placebo = analysis.placebo_product(panel, vat, record, CONFIG)
    assert placebo["status"] == "estimated"
    assert abs(placebo["tau"]) < 10.0


def test_spells_and_steps() -> None:
    path = [600.0] * 5 + [500.0] + [400.0] * 4 + [None] + [400.0, 600.0, 600.0]
    found, partial = analysis.spells(path, 2.0)
    assert [(s.level, s.first, s.last) for s in found] == [
        (600.0, 0, 4),
        (400.0, 6, 9),
        (600.0, 12, 13),
    ]
    assert partial == [5, 11]
    changes = [step.change for step in analysis.steps(found, 20.0)]
    assert changes == [pytest.approx(-200.0), pytest.approx(200.0)]


def test_recovered_excise() -> None:
    values = analysis.recovered_excise([1220.0, None], [400.0, 400.0], 0.22)
    assert values[0] == pytest.approx(600.0)
    assert values[1] is None


def test_column_and_date_helpers() -> None:
    assert analysis.column_index("A1") == 0
    assert analysis.column_index("Z9") == 25
    assert analysis.column_index("AA10") == 26
    assert analysis.excel_date(45658.0) == date(2025, 1, 1)
    with pytest.raises(ValueError):
        analysis.column_index("12")


def _workbook(path: Path, sheet_xml: str) -> None:
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "xl/workbook.xml",
            f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>'
            '<sheet name="Data" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="worksheets/sheet1.xml" Type="worksheet"/>'
            "</Relationships>",
        )
        archive.writestr(
            "xl/sharedStrings.xml",
            f'<sst xmlns="{main}"><si><t>IT_price_wo_tax_diesel</t></si></sst>',
        )
        archive.writestr("xl/worksheets/sheet1.xml", sheet_xml)


def test_read_sheet(tmp_path: Path) -> None:
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    path = tmp_path / "book.xlsx"
    _workbook(
        path,
        f'<worksheet xmlns="{main}"><sheetData>'
        '<row r="1"><c r="B1" t="s"><v>0</v></c></row>'
        '<row r="2"><c r="A2"><v>45658</v></c><c r="B2"><v>612.5</v></c>'
        '<c r="C2" t="inlineStr"><is><t>note</t></is></c></row>'
        "</sheetData></worksheet>",
    )
    rows = analysis.read_sheet(path, "Data")
    assert rows[0] == [None, "IT_price_wo_tax_diesel"]
    assert rows[1] == [45658.0, 612.5, "note"]
    with pytest.raises(KeyError):
        analysis.read_sheet(path, "Missing")


def test_read_sheet_refuses_doctype(tmp_path: Path) -> None:
    path = tmp_path / "bad.xlsx"
    _workbook(path, '<!DOCTYPE x [<!ENTITY a "b">]><worksheet/>')
    with pytest.raises(ValueError):
        analysis.read_sheet(path, "Data")


def test_missing_weeks() -> None:
    weeks = [date(2024, 1, 1), date(2024, 1, 8), date(2024, 1, 22)]
    assert analysis.missing_weeks(weeks) == ["2024-01-15"]


def test_first_week_averaging_and_without_first_week() -> None:
    panel, vat = _panel(1.0)
    episode = EPISODE | {"legal_date": "2024-07-25"}
    record = analysis.run_episode(panel, vat, _excise(panel), episode, "diesel", CONFIG)
    assert record["first_week_averaging"]["days_before_change"] == 3
    assert record["first_week_averaging"]["gap"] == pytest.approx(600 / 7)
    assert record["sensitivity_without_first_week"]["theta"] == pytest.approx(1.0, abs=0.05)


def _price_table(stem: str, weeks: list[date]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for index, week in enumerate(weeks):
        for geo in ("IT", "FR", "EU"):
            rows.append(
                {
                    "date": week,
                    "geo": geo,
                    "series": f"{stem}_diesel",
                    "value": 1500.0 + index,
                }
            )
        rows.append({"date": week, "geo": "IT", "series": f"{stem}_LPG", "value": 700.0})
    rows.append({"date": weeks[1], "geo": "IT", "series": f"{stem}_euro95", "value": 0.0})
    rows.append({"date": weeks[2], "geo": "IT", "series": f"{stem}_euro95", "value": None})
    rows.append({"date": weeks[0], "geo": "IT", "series": f"{stem}_euro95", "value": 1700.0})
    return rows


PANEL_CONFIG: dict[str, Any] = {
    "products": {"euro95": "Petrol", "diesel": "Diesel"},
    "excluded_geos": ["EU"],
    "first_week": "2021-01-04",
}


def test_panel_from_curated_rows() -> None:
    weeks = [date(2020, 12, 28), date(2021, 1, 4), date(2021, 1, 11), date(2021, 1, 25)]
    panel = analysis.panel_from_rows(
        _price_table("price_with_tax", weeks),
        _price_table("price_wo_tax", weeks),
        PANEL_CONFIG,
    )
    assert panel.weeks == weeks[1:]
    assert set(panel.with_tax) == {("IT", "diesel"), ("FR", "diesel"), ("IT", "euro95")}
    assert panel.net[("FR", "diesel")] == [1501.0, 1502.0, 1503.0]
    # Zero and null prices are gaps, as in the workbook reader; the week before the
    # first one is dropped.
    assert panel.with_tax[("IT", "euro95")] == [None, None, None]


def test_panel_from_rows_refuses_mismatched_weeks() -> None:
    weeks = [date(2021, 1, 4), date(2021, 1, 11), date(2021, 1, 18)]
    other = [date(2021, 1, 4), date(2021, 1, 11), date(2021, 1, 25)]
    with pytest.raises(ValueError, match="different weeks"):
        analysis.panel_from_rows(
            _price_table("price_with_tax", weeks), _price_table("price_wo_tax", other), PANEL_CONFIG
        )
    uneven = [date(2021, 1, 4), date(2021, 1, 11), date(2021, 1, 13)]
    with pytest.raises(ValueError, match="weekly sequence"):
        analysis.panel_from_rows(
            _price_table("price_with_tax", uneven),
            _price_table("price_wo_tax", uneven),
            PANEL_CONFIG,
        )


def test_vat_from_curated_rows() -> None:
    rows = [
        {"geo": "IT", "product": "euro95", "value": 22.0},
        {"geo": "IT", "product": "diesel", "value": 22.0},
        {"geo": "IT", "product": "heating_oil", "value": 22.0},
        {"geo": "IT", "product": "fuel_oil_1", "value": 10.0},
        {"geo": "FR", "product": "diesel", "value": None},
    ]
    rates = analysis.vat_from_rows(rows, ["euro95", "diesel"])
    assert rates == {("IT", "euro95"): pytest.approx(0.22), ("IT", "diesel"): pytest.approx(0.22)}


def test_platform_rows_reads_the_report(tmp_path: Path) -> None:
    arrow = pytest.importorskip("pyarrow")
    parquet = pytest.importorskip("pyarrow.parquet")
    datasets: dict[str, dict[str, Any]] = {}
    for name in analysis.INPUT_NAMES:
        path = tmp_path / f"{name}.parquet"
        parquet.write_table(arrow.table({"geo": ["IT"], "value": [1.0], "extra": ["x"]}), path)
        datasets[name] = {"path": str(path), "selected_columns": ["geo", "value"]}
    report = tmp_path / "inputs.json"
    report.write_text(json.dumps({"datasets": datasets}), encoding="utf-8")
    rows = analysis.platform_rows(report)
    assert rows["vat"] == [{"geo": "IT", "value": 1.0}]
    del datasets["vat"]
    report.write_text(json.dumps({"datasets": datasets}), encoding="utf-8")
    with pytest.raises(ValueError, match="Expected platform inputs"):
        analysis.platform_rows(report)
