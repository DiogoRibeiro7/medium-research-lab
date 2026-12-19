"""Synthetic-only tests for the pinned, private descriptive review."""

from __future__ import annotations

import hashlib
import json
import os
import runpy
from pathlib import Path
from typing import Any

import pytest

PART = (
    Path(__file__).resolve().parents[1]
    / "studies/economics/comparative-gilded-age/parts/us-wealth-concentration"
)
REVIEW = runpy.run_path(str(PART / "descriptive_review.py"))


def synthetic_annual(
    first: int, last: int, scale: float = 0.1
) -> dict[str, float | None]:
    return {str(year): 5.0 + scale * (year - first) for year in range(first, last + 1)}


@pytest.fixture
def receipt() -> dict[str, Any]:
    """Build a full synthetic grid rather than include source-derived observations."""
    original = synthetic_annual(1913, 2012)
    updated = synthetic_annual(1913, 2020)
    updated["2020"] = None
    return {
        "registry_commit": REVIEW["REGISTRY_COMMIT"],
        "source": "private-restore",
        "identity_verified": True,
        "reviewed_column_extraction": True,
        "mapping_approved": False,
        "chart_splice_verified": False,
        "publication_approved": False,
        "datasets": {
            REVIEW["ORIGINAL"]: {
                "population": "family-tax-units",
                "stored_unit": "fraction-of-household-wealth",
                "annual_share_percent": original,
            },
            REVIEW["UPDATED"]: {
                "population": "equal-split-individuals-20-plus",
                "stored_unit": "fraction-of-household-wealth",
                "annual_share_percent": updated,
            },
        },
        "modern": {
            "population_checks_passed": False,
            "aggregate_share_arithmetic_verified": True,
            "annual": {
                "mean_monthly_shares": synthetic_annual(1976, 2025, 0.1),
                "ratio_of_annual_sums": synthetic_annual(1976, 2025, 0.2),
                "december_share": synthetic_annual(1976, 2025, -0.01),
            },
        },
    }


def test_review_keeps_vintages_and_conventions_separate(
    receipt: dict[str, Any],
) -> None:
    result = REVIEW["describe_receipt"](receipt)
    original, updated = (
        result["historical"][REVIEW[name]] for name in ("ORIGINAL", "UPDATED")
    )
    assert original["observed_years"] == 100
    assert updated["observed_years"] == 107
    assert updated["missing_share_years"] == [2020]
    assert updated["last_observed_year"] == 2019
    assert "2012-2019" not in original["endpoint_changes"]
    modern = result["modern"]
    assert modern["primary_convention"] == "mean_monthly_shares"
    assert modern["conventions"]["mean_monthly_shares"]["observed_years"] == 50
    assert modern["conventions"]["mean_monthly_shares"]["maximum"]["years"] == [2025]
    assert modern["population_checks_passed"] is False
    long_change = modern["aggregation_sensitivity"]["1978-2025"]
    assert long_change["minimum_change_pp"] == pytest.approx(-0.47)
    assert long_change["maximum_change_pp"] == pytest.approx(9.4)
    assert long_change["spread_pp"] == pytest.approx(9.87)
    assert long_change["all_conventions_agree_on_direction"] is False
    assert result["chart_splice_verified"] is False
    assert result["publication_approved"] is False


def test_endpoint_change_handles_missing_zero_and_invalid_intervals() -> None:
    change = REVIEW["endpoint_change"]
    assert change({2000: 0.0, 2001: 1.0}, 2000, 2001)["share_ratio"] is None
    assert change({2000: 2.0, 2001: None}, 2000, 2001)["change_pp"] is None
    assert change({2000: 2.0, 2001: 3.0}, 2000, 2001)["share_ratio"] == 1.5
    with pytest.raises(ValueError):
        change({}, 2001, 2000)


def test_tied_extrema_and_missing_coverage() -> None:
    summary = REVIEW["describe_series"]({2000: 2.0, 2001: None, 2002: 2.0}, ())
    assert summary["maximum"]["years"] == [2000, 2002]
    assert summary["minimum"]["years"] == [2000, 2002]
    assert summary["missing_share_years"] == [2001]


@pytest.mark.parametrize("bad", [True, float("inf"), -0.5, None, "5.0"])
def test_invalid_annual_values(bad: object) -> None:
    with pytest.raises(ValueError, match="Unexpected annual share"):
        REVIEW["annual_series"]({"2000": bad}, 2000, 2000, set())


def test_no_partial_year_or_missing_calendar_key(receipt: dict[str, Any]) -> None:
    receipt["modern"]["annual"]["mean_monthly_shares"]["2026"] = 1.0
    with pytest.raises(ValueError, match="coverage"):
        REVIEW["describe_receipt"](receipt)
    del receipt["modern"]["annual"]["mean_monthly_shares"]["2026"]
    del receipt["modern"]["annual"]["mean_monthly_shares"]["1999"]
    with pytest.raises(ValueError, match="coverage"):
        REVIEW["describe_receipt"](receipt)


def test_gate_failures(receipt: dict[str, Any]) -> None:
    receipt["publication_approved"] = True
    with pytest.raises(ValueError, match="status"):
        REVIEW["describe_receipt"](receipt)
    receipt["publication_approved"] = False
    receipt["modern"]["population_checks_passed"] = True
    with pytest.raises(ValueError, match="accounting"):
        REVIEW["describe_receipt"](receipt)


def test_pinned_input_private_output_and_repeat(
    tmp_path: Path,
    receipt: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source, output, repeat = (
        tmp_path / name for name in ("input.json", "output.json", "repeat.json")
    )
    source.write_text(json.dumps(receipt), encoding="utf-8")
    run = REVIEW["run"]
    with pytest.raises(ValueError, match="SHA-256"):
        run(source, output)
    assert not output.exists()
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    monkeypatch.setitem(run.__globals__, "REPORT_SHA256", digest)
    run(source, output)
    run(source, repeat)
    assert output.read_bytes() == repeat.read_bytes()
    assert json.loads(output.read_text())["comparison_report_sha256"] == digest
    if os.name == "posix":
        assert output.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        run(source, output)
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    (checkout / ".git").mkdir()
    with pytest.raises(ValueError, match="Git checkouts"):
        run(source, checkout / "nested" / "output.json")
