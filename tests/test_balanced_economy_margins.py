"""Test the margin, return and supplier-credit accounting of the margins part, synthetic rows."""

import json
import math
import runpy
from pathlib import Path
from typing import Any

import pytest

STUDY = (
    Path(__file__).resolve().parents[1]
    / "studies/economics/balanced-economy-portugal/parts/margins-returns/analysis.py"
)
CONFIG = STUDY.parent / "config.json"


def module() -> dict[str, Any]:
    return runpy.run_path(str(STUDY))


def sbs(nace: str, indicator: str, geo: str, year: int, value: float | None) -> dict[str, Any]:
    return {"nace_r2": nace, "indic_sbs": indicator, "geo": geo, "time": year, "value": value}


def account(segment: str, item: str, year: int, value: float) -> dict[str, Any]:
    return {
        "entity": "Jeronimo Martins SGPS",
        "segment": segment,
        "year": year,
        "item": item,
        "value": value,
    }


PD = "Portugal Retail (Pingo Doce)"


def tables() -> dict[str, list[dict[str, Any]]]:
    """A supermarket keeps 3 of 100 sold, a segment earns 2 on sales of 100 with 10 net assets."""
    rows = [
        sbs("G4711", "NETTUR_MEUR", "PT", 2023, 100.0),
        sbs("G4711", "GOS_MEUR", "PT", 2023, 3.0),
        sbs("G4711", "AV_MEUR", "PT", 2023, 12.0),
        sbs("G4711", "EXPN_SAL_BEN_MEUR", "PT", 2023, 9.0),
        sbs("G4711", "GM_GD_RS_MEUR", "PT", 2023, 22.0),
        sbs("G4711", "NETTUR_MEUR", "EU27_2020", 2023, None),
    ]
    accounts = []
    for year, net_assets in ((2022, 10.0), (2023, 10.0)):
        accounts += [
            account(PD, "net_sales_services", year, 100.0),
            account(PD, "external_customers", year, 90.0),
            account(PD, "ebitda", year, 6.0),
            account(PD, "ebit", year, 2.0),
            account(PD, "total_assets", year, 50.0),
            account(PD, "total_liabilities", year, 50.0 - net_assets),
        ]
    for year in (2022, 2023):
        accounts += [
            account("Group", "net_sales_services", year, 365.0),
            account("Group", "net_income_attributable", year, 7.3),
            account("Group", "equity_attributable", year, 36.5),
            account("Group", "invested_capital", year, 20.0),
            account("Group", "total_working_capital", year, -36.5),
            account("Group", "ebit", year, 10.0),
            account("Group", "shares_total", year, 2_000_000.0),
            account("Group", "own_shares", year, 0.0),
            account("Group", "dividend_per_share", year, 2.0),
            account("Group", "gross_margin", year, 65.0),
            account("Group", "inventories", year, 30.0),
            account("Group", "trade_creditors_current", year, 90.0),
        ]
    accounts.append(account("Group", "dividends_paid", 2023, 4.0))
    return {"sbs": rows, "sbs_old": [], "accounts": accounts}


def test_sector_rates_come_from_levels_and_gaps_stay_gaps() -> None:
    m = module()
    data = m["load_data"](tables())
    rates = m["sector_rates"](data, "G4711", "PT", 2023)
    assert rates["surplus_pct_turnover"] == pytest.approx(3.0)
    assert rates["surplus_pct_value_added"] == pytest.approx(25.0)
    assert rates["personnel_pct_value_added"] == pytest.approx(75.0)
    assert rates["resale_margin_pct_turnover"] == pytest.approx(22.0)
    assert m["sector_rates"](data, "G4711", "EU27_2020", 2023) is None


def test_segment_return_is_margin_times_turnover_of_average_net_assets() -> None:
    m = module()
    rows = m["segment_returns"](m["load_data"](tables()), PD, [2022, 2023])
    first, second = rows
    assert first["average_net_assets_meur"] is None
    assert first["ebit_pct_year_end_net_assets"] == pytest.approx(20.0)
    assert second["ebit_margin_pct"] == pytest.approx(2.0)
    assert second["ebit_pct_average_net_assets"] == pytest.approx(20.0)
    assert second["sales_to_average_net_assets"] == pytest.approx(10.0)
    assert second["liabilities_pct_assets"] == pytest.approx(80.0)


def test_group_view_measures_supplier_credit_and_dividends() -> None:
    m = module()
    view = m["group_view"](m["load_data"](tables()), [2022, 2023], 2023)
    last = view["years"][-1]
    assert last["working_capital_days_of_sales"] == pytest.approx(-36.5)
    assert last["return_on_average_equity_pct"] == pytest.approx(20.0)
    assert last["dividends_paid_meur"] == pytest.approx(4.0)
    credit = view["supplier_credit"]["2023"]
    assert credit["inventory_days"] == pytest.approx(36.5)
    assert credit["creditor_days"] == pytest.approx(109.5)
    assert view["dividends"]["paid_pct_income"] == pytest.approx(100.0 * 8.0 / 14.6)


def test_stated_dividend_must_match_dividend_per_share() -> None:
    m = module()
    bad = tables()
    bad["accounts"] = [
        r for r in bad["accounts"] if not (r["item"] == "dividends_paid" and r["year"] == 2023)
    ] + [account("Group", "dividends_paid", 2023, 9.0)]
    with pytest.raises(ValueError, match="dividend"):
        m["group_view"](m["load_data"](bad), [2022, 2023], 2023)


def test_duplicate_rows_are_refused() -> None:
    m = module()
    dup = tables()
    dup["sbs"].append(sbs("G4711", "GOS_MEUR", "PT", 2023, 3.0))
    with pytest.raises(ValueError, match="duplicate"):
        m["load_data"](dup)


def test_configuration_names_the_portuguese_segments() -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert config["food_retail"] == "G4711"
    assert PD in config["segments"]
    assert config["comparison_year"] <= config["last_year"]
    assert math.isfinite(float(config["segment_first_year"]))
