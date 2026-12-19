"""Verify the dynamic simulation's calibration, timing and accounting."""

import math
import runpy
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

STUDY = Path(__file__).resolve().parents[1] / "studies/economics/us-tax-policy-counterfactuals"
MODEL = runpy.run_path(str(STUDY / "m2.py"))


def history() -> list[dict[str, Any]]:
    """Flat fiscal system with an independently specified stock-flow adjustment."""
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
        for year in MODEL["YEARS"]
    ]


def inputs() -> tuple[list[dict[str, Any]], dict[int, Any], dict[str, list[float]]]:
    """Synthetic macro quarters with distinct levels and a constant response."""
    return (
        history(),
        {
            y: {
                s: [Decimal(100), Decimal(200), Decimal(300), Decimal(400)]
                for s in MODEL["OUTCOMES"]
            }
            for y in MODEL["YEARS"]
        },
        {s: [-2.0] * 13 for s in MODEL["OUTCOMES"]},
    )


@pytest.mark.parametrize("name", list(MODEL["CLOSURES"]))
def test_zero_shock(name: str) -> None:
    h, m, c = inputs()
    rows = MODEL["simulate"](h, m, {}, c, MODEL["CLOSURES"][name])
    assert len(rows) == 46
    for r in rows:
        for key in r:
            if key.startswith("observed_"):
                assert r[key] == r[key.replace("observed_", "counterfactual_", 1)]
        assert r["cumulative_real_gdp_diff_chained_bn"] == 0
        assert r["incremental_capital_log_gap"] == 0


def test_mechanical_equivalence() -> None:
    h, m, c = inputs()
    scores = {2023: Decimal(-2), 2024: Decimal(-1)}
    rows = MODEL["simulate"](h, m, scores, c, MODEL["CLOSURES"]["mechanical"])
    assert all(r["debt_avoided_usd_bn"] == r["m0_debt_avoided_usd_bn"] for r in rows)
    assert rows[-1]["debt_avoided_usd_bn"] == Decimal("3.52")


def test_impulses_and_weighted_flow() -> None:
    # A two-year level of 1% of GDP is one opening impulse, then one exit impulse.
    impulses = MODEL["tax_impulses"](history(), {2023: Decimal(-2), 2024: Decimal(-2)}, 1)
    assert len(impulses) == 184
    assert impulses[-12:] == [1, 0, 0, 0, 0, 0, 0, 0, -1, 0, 0, 0]
    assert sum(impulses) == 0
    smooth = MODEL["tax_impulses"](history(), {2023: Decimal(-2), 2024: Decimal(-2)})
    assert smooth[-12:] == [0.25] * 4 + [0] * 4 + [-0.25] * 4
    assert MODEL["fiscal_scale"](
        [Decimal(100), Decimal(200), Decimal(300), Decimal(400)],
        [math.log(2), 0, 0, 0],
        0,
    ) == Decimal("1.1")
    assert MODEL["extend"]([-2.0] * 13, 2)[-2:] == [-1, 0]


def test_macro_and_fiscal_feedback() -> None:
    h, m, c = inputs()
    r = MODEL["simulate"](h, m, {2024: Decimal(-2)}, c, MODEL["CLOSURES"]["frontloaded-stress"])[-2]
    scale = Decimal(str(math.exp(-0.02)))
    assert r["counterfactual_receipts_usd_bn"] == pytest.approx(Decimal(23) * scale)
    assert r["counterfactual_primary_usd_bn"] == pytest.approx(
        Decimal(10) + Decimal(10) * (1 - scale)
    )
    assert r["counterfactual_real_gdp_chained_bn"] == pytest.approx(Decimal(250) * scale)
    assert r["counterfactual_interest_usd_bn"] == 10
    assert r["counterfactual_debt_usd_bn"] == (
        Decimal(100)
        + r["counterfactual_primary_usd_bn"]
        + Decimal(10)
        - r["counterfactual_receipts_usd_bn"]
        + Decimal(1)
    )
    assert r["cumulative_direct_usd_bn"] == 2


def test_lagged_financing_and_incremental_capital() -> None:
    h, m, c = inputs()
    closure = MODEL["Closure"](
        response_scale=0,
        receipt_elasticity=0,
        spending_sensitivity=0,
        debt_rate_slope=0.02,
        rate_adjustment=1,
        demand_rate_slope=0.5,
        investment_rate_slope=2,
    )
    rows = MODEL["simulate"](h, m, {2023: Decimal(-2)}, c, closure)
    first, next_year = rows[-3:-1]
    assert first["counterfactual_debt_usd_bn"] == 98
    assert first["counterfactual_effective_rate"] == Decimal("0.1")
    assert first["incremental_capital_log_gap"] == 0
    assert next_year["counterfactual_effective_rate"] == Decimal("0.0998")
    assert next_year["counterfactual_interest_usd_bn"] == Decimal("9.7804")
    assert next_year["incremental_capital_log_gap"] == pytest.approx(0.000032)
    assert next_year["counterfactual_real_gdp_chained_bn"] > 250


def test_restricted_union_and_simulated_interaction() -> None:
    paths = MODEL["legal_paths"]()
    assert paths["joint-restricted"] == paths["erta-1981"] | paths["atra-rates"]
    assert sum(paths["joint-restricted"].values()) == Decimal("-888.241")
    h, m, c = inputs()
    closure = MODEL["CLOSURES"]["debt-rate"]
    a, b = {2023: Decimal(-2)}, {2024: Decimal(-1)}
    separate = sum(
        MODEL["simulate"](h, m, s, c, closure)[-1]["debt_avoided_usd_bn"] for s in (a, b)
    )
    joint = MODEL["simulate"](h, m, a | b, c, closure)[-1]["debt_avoided_usd_bn"]
    assert abs(joint - separate) > Decimal("0.00001")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"response_scale": float("nan")},
        {"rate_adjustment": 0},
        {"capital_retention": 1},
        {"price_retention": 1},
        {"tail_quarters": -1},
        {"receipt_elasticity": -1},
    ],
)
def test_bad_closure(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        MODEL["Closure"](**kwargs)


def test_incomplete_calibration() -> None:
    with pytest.raises(ValueError, match="Incomplete M1"):
        MODEL["calibrate"]({"local_projections": []})


def test_empirical_support_flag() -> None:
    h, m, c = inputs()
    score = {2024: Decimal(-2)}
    smooth = MODEL["simulate"](
        h, m, score, c, MODEL["CLOSURES"]["tax-stabilizers"], (-1.834, 0.682)
    )
    stress = MODEL["simulate"](
        h, m, score, c, MODEL["CLOSURES"]["frontloaded-stress"], (-1.834, 0.682)
    )
    assert smooth[-1]["cumulative_outside_shock_support_quarters"] == 0
    assert stress[-2]["outside_shock_support_quarters"] == 1
    assert stress[-1]["cumulative_outside_shock_support_quarters"] == 1
