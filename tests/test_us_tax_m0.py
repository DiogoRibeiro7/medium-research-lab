"""Offline checks for the statutory-window debt calculator."""

import runpy
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

STUDY = Path(__file__).resolve().parents[1] / "studies/economics/us-tax-policy-counterfactuals"
MODEL = runpy.run_path(str(STUDY / "m0.py"))


def history() -> list[dict[str, Any]]:
    """Construct flat debt with 10% financing and a nonzero stock-flow adjustment."""
    return [
        dict(
            fiscal_year=year,
            debt_held_public_usd_bn=Decimal(100),
            nominal_gdp_usd_bn=Decimal(200),
            receipts_usd_bn=Decimal(21),
            net_interest_usd_bn=Decimal(10),
            primary_outlays_usd_bn=Decimal(10),
            outlays_usd_bn=Decimal(20),
            reported_balance_usd_bn=Decimal(1),
            stock_flow_residual_usd_bn=None if year == 1980 else Decimal(1),
        )
        for year in range(1980, 2026)
    ]


def test_control_and_interest_timing() -> None:
    simulate = MODEL["simulate"]
    assert all(r["debt_avoided_usd_bn"] == 0 for r in simulate(history(), {}))
    rows = simulate(history(), {1981: Decimal(-10)})
    assert rows[1]["interest_saved_usd_bn"] == 0
    assert rows[2]["counterfactual_debt_usd_bn"] == 89
    assert rows[3]["debt_avoided_usd_bn"] == Decimal("12.1")
    assert rows[3]["counterfactual_debt_gdp_pct"] == Decimal("43.95")
    assert simulate(history(), {1981: Decimal(10)})[2]["debt_avoided_usd_bn"] == -11


@pytest.mark.parametrize("field", ["stock_flow_residual_usd_bn", "reported_balance_usd_bn"])
def test_accounting_errors(field: str) -> None:
    rows = history()
    rows[1][field] += Decimal("0.002")
    with pytest.raises(ValueError):
        MODEL["simulate"](rows, {})


def test_source_windows() -> None:
    paths = MODEL["scores"](STUDY)
    assert set(paths) == {"control", "erta-1981", "atra-rates"}
    assert paths["erta-1981"][1982] == Decimal("-38.3")
    assert paths["atra-rates"][2013] == Decimal("-30.723")
    assert sum(paths["atra-rates"].values()) == Decimal("-442.641")


@pytest.mark.parametrize("change", ["duplicate", "missing", "unit", "nonfinite"])
def test_invalid_scores(tmp_path: Path, change: str) -> None:
    for source in (MODEL["OTA"], MODEL["JCT"]):
        data = (STUDY / source).read_text(encoding="utf-8")
        if source == MODEL["JCT"]:
            line = next(s for s in data.splitlines(keepends=True) if "-30723" in s)
            replacement = {
                "duplicate": line * 2,
                "missing": "",
                "unit": line.replace("USD_million", "USD_billion"),
                "nonfinite": line.replace("-30723", "NaN"),
            }[change]
            data = data.replace(line, replacement)
        (tmp_path / source).write_text(data, encoding="utf-8")
    with pytest.raises(ValueError):
        MODEL["scores"](tmp_path)
