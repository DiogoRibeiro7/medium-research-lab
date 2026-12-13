"""Offline integrity checks for the selected US legislative source ledger."""

from __future__ import annotations

import csv
from collections import Counter
from decimal import Decimal
from pathlib import Path

STUDY = (
    Path(__file__).resolve().parents[1]
    / "studies/economics/us-tax-policy-counterfactuals"
)


def read_rows(name: str) -> list[dict[str, str]]:
    """Read the study-specific transcription without fetching sources."""
    with (STUDY / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def test_ota_annual_indices_and_anchor() -> None:
    rows = read_rows("legislative-scores-ota.csv")
    assert len(rows) == 84
    keys = [(r["law_id"], r["post_enactment_fiscal_year_index"]) for r in rows]
    assert len(set(keys)) == len(keys)
    assert set(Counter(r["law_id"] for r in rows).values()) == {4}
    assert {r["post_enactment_fiscal_year_index"] for r in rows} == {
        "1", "2", "3", "4"
    }
    erta = [r for r in rows if r["law_id"] == "erta-1981"]
    assert [Decimal(r["estimated_revenue_usd_bn"]) for r in erta] == [
        Decimal("-38.3"), Decimal("-91.6"), Decimal("-139"), Decimal("-176.7")
    ]
    assert Decimal(erta[-1]["estimated_revenue_pct_forecast_calendar_gdp"]) == (
        Decimal("-4.15")
    )


def test_provision_links_and_selected_score_keys() -> None:
    provisions = read_rows("provision-ledger.csv")
    ids = {r["provision_id"] for r in provisions}
    assert len(ids) == len(provisions)
    for row in provisions:
        parent = row["depends_on"]
        if parent:
            assert parent in ids
            assert parent != row["provision_id"]
    rows = read_rows("legislative-scores-jct.csv")
    keys = [(r["source_id"], r["source_item"], r["fiscal_year"]) for r in rows]
    assert len(set(keys)) == len(keys)
    for row in rows:
        assert row["unit"] in {"USD_million", "USD_billion"}
        assert Decimal(row["amount"]).is_finite()
        if row["role"] == "selected_component":
            assert row["provision_id"] in ids
        else:
            assert row["role"] == "aggregate_reference"
            assert not row["provision_id"]


def test_jct_aggregate_rounding_not_component_addition() -> None:
    rows = read_rows("legislative-scores-jct.csv")
    for source, expected, tolerance in (
        ("jcx-67-17", Decimal("-1456.0"), Decimal("0.5")),
        ("jcx-35-25", Decimal("-4474972"), Decimal("5")),
    ):
        total = [
            r for r in rows
            if r["source_id"] == source and r["role"] == "aggregate_reference"
        ]
        assert len(total) == 10
        assert all(r["measure"] == "budget_effect" for r in total)
        actual = sum((Decimal(r["amount"]) for r in total), Decimal(0))
        assert abs(actual - expected) <= tolerance
