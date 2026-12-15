"""Offline synthetic checks; private workbook contents are never needed in CI."""

from __future__ import annotations

import hashlib
import runpy
from pathlib import Path

import pytest

PART = (
    Path(__file__).resolve().parents[1]
    / "studies/economics/comparative-gilded-age/parts/us-wealth-concentration"
)
AUDIT = runpy.run_path(str(PART / "historical_audit.py"))


def test_pinned_bytes(tmp_path: Path) -> None:
    raw = b"synthetic workbook identity"
    path = tmp_path / "example.xlsx"
    path.write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    assert AUDIT["verify_bytes"](path, len(raw), digest) == raw
    path.write_bytes(b"x" * len(raw))
    with pytest.raises(ValueError, match="immutable contract"):
        AUDIT["verify_bytes"](path, len(raw), digest)


def test_candidates_are_not_approved_mappings() -> None:
    rows = [
        ["Year", "Top 0.01%", "Top 0.001%"],
        [1916, 0.114, 0.03],
        [1929, 0.102, 0.04],
    ]
    report = AUDIT["inspect_grid"](rows)
    assert report["mapping_approved"] is False
    assert len(report["candidate_labels"]) == 1
    assert [row["raw_value"] for row in report["candidate_intersections"]] == [
        0.114, 0.102,
    ]
    assert [row["value_row"] for row in report["candidate_intersections"]] == [2, 3]


def test_horizontal_candidates_preserve_orientation() -> None:
    rows = [["Year", 1916, 1929], ["Top 0.01%", 0.114, 0.102]]
    report = AUDIT["inspect_grid"](rows)
    assert [row["orientation"] for row in report["candidate_intersections"]] == [
        "years-across", "years-across",
    ]
    assert [row["value_column"] for row in report["candidate_intersections"]] == [2, 3]


def test_private_output_guard(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="outside"):
        AUDIT["private_path"](PART / "private-report.json", tmp_path)
    assert AUDIT["private_path"](tmp_path.parent / "review.json", tmp_path) == (
        tmp_path.parent / "review.json"
    )


def historical_rows(dataset: str) -> list[list[object]]:
    """Construct an artificial annual table with the reviewed header geometry."""
    name, header, column, _, _ = AUDIT["SERIES_LAYOUTS"][dataset]
    rows: list[list[object]] = [[None] * column for _ in range(header)]
    rows[header - 1][column - 1] = "Top 0.01%"
    if name == "DataFig1-6-7b":
        rows[0][1] = "Top wealth shares, estimates obtained by capitalizing income"
    else:
        rows[3][0] = "Shares of total household wealth"
        rows[6][1] = "Population: equal-split individuals (20+)"
        rows[7][1] = "(% of household wealth)"
    for year in range(1913, 2013):
        row: list[object] = [None] * column
        row[0], row[column - 1] = year, 0.06
        rows.append(row)
    rows.append(["Notes"] + [None] * (column - 1))
    return rows


@pytest.mark.parametrize("dataset", AUDIT["DATASETS"])
def test_reviewed_historical_mapping(dataset: str) -> None:
    rows = historical_rows(dataset)
    result = AUDIT["extract_grid"](dataset, rows)
    assert len(result) == 100
    assert result[1913] == pytest.approx(6.0)
    assert result[2012] == pytest.approx(6.0)


def test_wrong_population_or_ranking_is_rejected() -> None:
    dataset = AUDIT["DATASETS"][1]
    rows = historical_rows(dataset)
    rows[3][0] = "Shares of total household wealth ranked by pre-tax income"
    with pytest.raises(ValueError, match="title, population or wealth unit"):
        AUDIT["extract_grid"](dataset, rows)
    rows = historical_rows(dataset)
    rows[6][1] = "Tax units"
    with pytest.raises(ValueError, match="title, population or wealth unit"):
        AUDIT["extract_grid"](dataset, rows)


def test_historical_gap_and_missing_share() -> None:
    dataset = AUDIT["DATASETS"][0]
    rows = historical_rows(dataset)
    rows[3][8] = None
    assert AUDIT["extract_grid"](dataset, rows)[1914] is None
    rows[3][0] = None
    result = AUDIT["extract_grid"](dataset, rows)
    assert 1914 not in result
    assert result[1915] == pytest.approx(6.0)
    rows[3][8] = 0.06
    with pytest.raises(ValueError, match="unexpected annual key at row 4"):
        AUDIT["extract_grid"](dataset, rows)


def test_original_worksheet_footer_is_not_an_observation() -> None:
    """The 2016 table ends at row 102 although its sheet has 109 rows."""
    dataset = AUDIT["DATASETS"][0]
    rows = historical_rows(dataset)
    rows.extend([[2013] + [0.42] * 8, [2012] + [0.99] * 8])
    result = AUDIT["extract_grid"](dataset, rows)
    assert set(result) == set(range(1913, 2013))
    assert result[2012] == pytest.approx(6.0)


def test_dina_extension_and_footer_preserve_source_coverage() -> None:
    """Retain supported later years without treating the whole sheet as data."""
    dataset = AUDIT["DATASETS"][1]
    rows = historical_rows(dataset)[:-1]
    excel_row: list[object] = [0.07] * 10
    excel_row[0] = 2013.0
    rows.append(excel_row)
    rows.append([None] * 10)
    rows.append([2015] + [0.08] * 9)
    rows.append(["Notes"] + [None] * 9)
    rows.append([2012] + [0.99] * 9)
    result = AUDIT["extract_grid"](dataset, rows)
    assert result[2013] == pytest.approx(7.0)
    assert 2014 not in result
    assert result[2015] == pytest.approx(8.0)
    assert result[2012] == pytest.approx(6.0)
    rows.append([2018] + [0.08] * 9)
    with pytest.raises(ValueError, match="unexpected annual key"):
        AUDIT["extract_grid"](dataset, rows)


def test_wrong_or_missing_reviewed_anchor_fails() -> None:
    dataset = AUDIT["DATASETS"][0]
    rows = historical_rows(dataset)
    rows[5][0] = 1917
    with pytest.raises(ValueError, match="unexpected annual key at row 6"):
        AUDIT["extract_grid"](dataset, rows)
    rows[5] = [None] * 9
    with pytest.raises(ValueError, match="reviewed annual anchor missing"):
        AUDIT["extract_grid"](dataset, rows)


def test_integral_excel_year_is_not_truncated() -> None:
    assert AUDIT["annual_year"](1916.0) == 1916
    assert AUDIT["annual_year"](1916.5) is None
    assert AUDIT["annual_year"](True) is None
    assert AUDIT["annual_year"](float("nan")) is None


def modern_rows() -> dict[str, list[dict[str, object]]]:
    """Use synthetic aggregates with differing annual weighting conventions."""
    return {"data": [
        {
            "year": year,
            "month": month,
            "unit": "adult_equal_split",
            "group": group,
            "wealth": value,
        }
        for year in range(1976, 2027)
        for month in range(1, 13 if year < 2026 else 10)
        for group, value in (("Total", 100.0 * month), ("Top 0.01%", 10.0))
    ]}


def test_complete_years_and_distinct_conventions() -> None:
    payload = modern_rows()
    result = AUDIT["modern_annual"](payload)
    assert set(result["mean_monthly_shares"]) == set(range(1976, 2026))
    assert result["mean_monthly_shares"][1976] == pytest.approx(
        sum(10 / month for month in range(1, 13)) / 12
    )
    assert result["ratio_of_annual_sums"][1976] == pytest.approx(120 / 78)
    assert result["december_share"][1976] == pytest.approx(10 / 12)
    payload["data"].pop()
    with pytest.raises(ValueError, match="grid differs"):
        AUDIT["modern_annual"](payload)


def test_overlap_is_conditional_not_a_splice() -> None:
    historical = {1975: 2.0, 1976: 3.0, 1977: None, 1978: 4.0}
    modern = {1976: 4.0, 1977: 9.0, 1978: 1.0, 1979: 1.0}
    result = AUDIT["overlap_diagnostics"](historical, modern)
    assert result["paired_years"] == 2
    assert result["median_absolute_difference_pp"] == 2.0
    assert result["root_mean_squared_difference_pp"] == pytest.approx(5 ** 0.5)
    assert result["maximum_absolute_difference_pp"] == 3.0
    assert result["annual_differences_pp"] == {1976: 1.0, 1978: -3.0}
    assert result["same_definition_verified"] is False
    assert result["chart_splice_verified"] is False
