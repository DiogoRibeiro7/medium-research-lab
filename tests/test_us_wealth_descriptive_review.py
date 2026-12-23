"""Synthetic-only tests for the private US wealth reviews."""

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


@pytest.fixture
def paired_receipt(receipt: dict[str, Any]) -> dict[str, Any]:
    """Include the comparison producer's signed differences on the synthetic grid."""
    dina = receipt["datasets"][REVIEW["UPDATED"]]["annual_share_percent"]
    receipt["conditional_overlap"] = {
        name: {
            "status": "conditional-publisher-labelled-diagnostic",
            "same_definition_verified": False,
            "chart_splice_verified": False,
            "annual_differences_pp": {
                str(y): modern[str(y)] - dina[str(y)] for y in range(1976, 2020)
            },
        }
        for name, modern in receipt["modern"]["annual"].items()
    }
    return receipt


@pytest.fixture
def divergence(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Load the gap analysis with its sibling validation module."""
    monkeypatch.syspath_prepend(str(PART))
    return runpy.run_path(str(PART / "divergence_review.py"))


def test_annual_offsets_and_gap_crossing(divergence: dict[str, Any]) -> None:
    dina = {y: 5.0 for y in range(1976, 2020)}
    modern = {y: 4.0 for y in dina}
    modern.update({2013: 7.0, 2014: 5.0, 2019: 6.0})
    result = divergence["compare"](dina, modern)
    annual = result["annual_changes_by_end_year"]
    assert list(annual) == [str(y) for y in range(2013, 2020)]
    assert [row["gap_change_pp"] for row in annual.values()] == [3, -2, -1, 0, 0, 0, 2]
    assert (result["start_gap_pp"], result["end_gap_pp"]) == (-1, 1)
    assert result["gap_change_pp"] == 2
    assert result["opposite_direction_windows"] == []
    assert result["rolling_windows"]["2012-2019"]["direction"] == "flat_in_at_least_one"


def test_rolling_ties_and_calendar_spacing(divergence: dict[str, Any]) -> None:
    dina = {y: 50.0 - (y - 1976) for y in range(1976, 2020)}
    modern = {y: float(y - 1976) for y in dina}
    result = divergence["compare"](dina, modern)
    windows = [f"{y}-{y + 7}" for y in range(1976, 2013)]
    assert list(result["rolling_windows"]) == windows
    assert result["opposite_direction_windows"] == windows
    assert result["largest_absolute_gap_change_windows"] == windows
    trend = result["realtime_trend"]
    assert trend["change_pp"] == 7
    assert trend["last_three_minus_first_three_pp"] == 5
    assert len(trend["endpoint_changes_pp"]) == 9
    assert trend["endpoint_changes_pp"]["2014-2017"] == 3
    assert trend["slope_pp_per_year"] == 1
    assert trend["slope_pp_per_year_by_omitted_year"] == pytest.approx(
        {str(y): 1.0 for y in range(2012, 2020)}
    )


def test_divergence_checks_overlap_and_status(
    divergence: dict[str, Any], paired_receipt: dict[str, Any]
) -> None:
    receipt = paired_receipt
    diagnose = divergence["diagnose"]
    result = diagnose(receipt)
    assert result["dina_trend"]["change_pp"] == pytest.approx(0.7)
    assert result["primary_convention"] == "mean_monthly_shares"
    assert result["publication_approved"] is False
    assert result["population_checks_passed"] is False
    for name, gap in zip(REVIEW["CONVENTIONS"], (0, 0.7, -0.77), strict=True):
        assert result["conventions"][name]["gap_change_pp"] == pytest.approx(gap)
    overlap = receipt["conditional_overlap"]["december_share"]
    overlap["annual_differences_pp"]["1976"] += 1
    with pytest.raises(ValueError, match="conditional overlap"):
        diagnose(receipt)
    receipt["modern"]["annual"]["mean_monthly_shares"]["2015"] = None
    with pytest.raises(ValueError, match="annual share"):
        diagnose(receipt)


@pytest.fixture
def timing(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Load the adjacent-year share diagnostic."""
    monkeypatch.syspath_prepend(str(PART))
    return runpy.run_path(str(PART / "timing_review.py"))


@pytest.mark.parametrize(
    ("change", "excess"), [(2, -1), (3, 0), (4, 0), (8, 0), (10, 2)]
)
def test_independent_endpoint_weights(
    timing: dict[str, Any], change: int, excess: int
) -> None:
    # Fixed common weights would yield only 5 to 6 pp. Free weights allow 3 to 8.
    dina = {y: 2.0 for y in range(1976, 2020)}
    dina.update({2012: 5.0, 2018: 8.0, 2019: 10.0})
    modern = {**dina, 2012: 2.0, 2019: 2.0 + change}
    row = timing["compare"](dina, modern)
    assert (row["change_lower_pp"], row["change_upper_pp"]) == (3, 8)
    assert row["signed_change_excess_pp"] == excess
    assert list(row["signed_level_excess_pp_by_year"]) == [str(y) for y in range(1977, 2020)]


def test_level_failures_can_cancel_in_changes(timing: dict[str, Any]) -> None:
    dina = {y: 3.0 for y in range(1976, 2020)}
    modern = {**dina, 2012: 1.0, 2019: 1.0}
    row = timing["compare"](dina, modern)
    assert row["signed_change_excess_pp"] == 0
    assert row["signed_level_excess_pp_by_year"]["2012"] == -2
    assert row["signed_level_excess_pp_by_year"]["2019"] == -2


def test_timing_uses_only_observed_pairs(
    timing: dict[str, Any], receipt: dict[str, Any]
) -> None:
    dina = receipt["datasets"][REVIEW["UPDATED"]]["annual_share_percent"]
    dina.update({"2011": 4.0, "2012": 4.0, "2018": 8.0, "2019": 6.0})
    report = timing["diagnose"](receipt)
    assert report["linear_monthly_mean_change_pp"] == pytest.approx(35 / 12)
    assert set(report["conventions"]) == set(REVIEW["CONVENTIONS"])
    assert report["conventions"]["december_share"]["signed_change_excess_pp"] == pytest.approx(
        -2.07
    )
    assert report["publication_approved"] is False
    assert report["population_checks_passed"] is False
    dina["2011"] = None
    with pytest.raises(ValueError, match="annual share"):
        timing["diagnose"](receipt)


@pytest.fixture
def valuation(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Load the positive-balance valuation model."""
    monkeypatch.syspath_prepend(str(PART))
    return runpy.run_path(str(PART / "valuation_review.py"))


def test_valuation_bound_is_sharp_in_both_directions(valuation: dict[str, Any]) -> None:
    bound = valuation["minimum_ratio"]
    assert bound(10, 10) == 1
    for source, target in [(10, 12), (12, 10)]:
        profiles = valuation["examples"](source, target, target - source)
        factors = [
            new / old
            for new, old in zip(profiles["same_leader"], profiles["before"], strict=True)
        ]
        assert bound(source, target) == pytest.approx(27 / 22)
        assert max(factors) / min(factors) == pytest.approx(bound(source, target))


def test_two_valuations_reproduce_every_top_share(valuation: dict[str, Any]) -> None:
    dina = {y: 10.0 for y in range(2011, 2020)}
    dina.update({2011: 8.0, 2018: 11.0})
    modern = {y: 9.0 for y in range(2012, 2020)}
    modern.update({2014: 8.0, 2019: 12.0})  # Minimum gap occurs inside the window.
    result = valuation["compare"](dina, modern)
    rows = result["annual"]
    assert rows["2012"]["minimum_ratio_allowing_adjacent_years"] == 1
    assert rows["2019"]["minimum_ratio_allowing_adjacent_years"] == pytest.approx(
        valuation["minimum_ratio"](11, 12)
    )
    for year, target in modern.items():
        row = rows[str(year)]
        profiles = row["synthetic_profiles"]
        before = profiles["before"]
        assert before[0] == max(before) == dina[year]
        assert profiles["same_leader"][0] == target
        assert profiles["constant_fixed_effect"][0] == dina[year] - 2
        for name, (a, b, other) in profiles.items():
            assert min(a, b, other) > 0
            assert a + b + 9998 * other == pytest.approx(100)
            if name != "before":
                assert max(a, b, other) == target
                factors = [a / before[0], b / before[1], other / before[2]]
                assert max(factors) / min(factors) >= row["minimum_multiplier_ratio"] - 1e-12

    scenarios = result["synthetic_scenarios"]
    assert scenarios["same_leader"]["fixed_group_contribution_pp"] == 3
    assert scenarios["same_leader"]["ranking_contribution_pp"] == 0
    assert scenarios["constant_fixed_effect"]["fixed_group_contribution_pp"] == 0
    assert scenarios["constant_fixed_effect"]["ranking_contribution_pp"] == 3


@pytest.mark.parametrize("bad", [True, -1, 0, 0.001, 100, float("nan"), float("inf")])
def test_valuation_rejects_infeasible_shares(valuation: dict[str, Any], bad: object) -> None:
    with pytest.raises(ValueError, match="Infeasible"):
        valuation["minimum_ratio"](bad, 10)


def test_valuation_preserves_interpretation_limits(
    valuation: dict[str, Any], receipt: dict[str, Any]
) -> None:
    result = valuation["diagnose"](receipt)
    assert set(result["conventions"]) == set(REVIEW["CONVENTIONS"])
    assert result["empirical_attribution_identified"] is False
    assert result["population_checks_passed"] is False
    assert result["publication_approved"] is False
    with pytest.raises(ValueError, match="infeasible"):
        valuation["examples"](80, 90, 0)
    receipt["datasets"][REVIEW["UPDATED"]]["annual_share_percent"]["2011"] = None
    with pytest.raises(ValueError, match="annual share"):
        valuation["diagnose"](receipt)


@pytest.mark.parametrize(
    "script",
    ["descriptive_review.py", "divergence_review.py", "timing_review.py", "valuation_review.py"],
)
def test_pinned_input_private_output_and_repeat(
    script: str,
    tmp_path: Path,
    paired_receipt: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source, output, repeat = (
        tmp_path / name for name in ("input.json", "output.json", "repeat.json")
    )
    source.write_text(json.dumps(paired_receipt), encoding="utf-8")
    monkeypatch.syspath_prepend(str(PART))
    consumer = runpy.run_path(str(PART / script))
    run = consumer["run"]
    with pytest.raises(ValueError, match="SHA-256"):
        run(source, output)
    assert not output.exists()
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if script == "descriptive_review.py":
        monkeypatch.setitem(run.__globals__, "REPORT_SHA256", digest)
    else:
        monkeypatch.setattr(consumer["review"], "REPORT_SHA256", digest)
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
    with pytest.raises(ValueError, match="Git checkouts"):
        run(checkout / "input.json", tmp_path / "forbidden.json")
