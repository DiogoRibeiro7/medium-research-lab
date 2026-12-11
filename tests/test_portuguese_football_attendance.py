"""Test matched comparisons with synthetic fixtures, never provider data."""

import runpy
from pathlib import Path
from typing import Any

import pytest

STUDY = (
    Path(__file__).resolve().parents[1]
    / "studies/economics/portuguese-football-attendance/analysis.py"
)


def test_matching_baseline_and_ties() -> None:
    """Unbalanced visitor observations cannot enter the pooled comparison."""
    module = runpy.run_path(str(STUDY))
    match = module["Match"]
    rows = [
        match(1, 2025, 1, 294, 100),
        match(2, 2025, 1, 720, 90),
        match(3, 2025, 1, 336, 100),
        match(4, 2025, 2, 294, 300),
        match(5, 2025, 2, 720, 100),
        match(6, 2025, 2, 336, None),
        match(7, 2025, 3, 294, 120),
        match(8, 2025, 3, 720, 120),
        match(9, 2025, 3, 336, 80),
        match(10, 2019, 1, 294, 900),
        match(11, 2019, 1, 720, 900),
        match(12, 2019, 1, 336, 900),
    ]
    rows.extend(match(100 + i, 2025, 1, 10 + i, 50) for i in range(14))
    rows.extend(match(200 + i, 2025, 3, 10 + i, 60) for i in range(13))
    blocks = module["complete_blocks"](rows)
    summary = module["summarize"](blocks, [2025])
    assert summary["matched_host_seasons"] == 2
    assert summary["baseline_complete_host_seasons"] == 1
    assert summary["clubs"]["Benfica"]["total"] == 220
    assert summary["clubs"]["Porto"]["total"] == 210
    assert summary["clubs"]["Sporting"]["total"] == 180
    assert summary["clubs"]["Benfica"]["mean_increment_above_other_visitors"] == 50
    assert summary["clubs"]["Porto"]["mean_increment_above_other_visitors"] == 40
    assert summary["clubs"]["Benfica"]["tied_highest"] == 2
    assert summary["pairwise"][0]["mean_difference"] == 5
    assert summary["pairwise"][0]["ties"] == 1
    assert module["summarize"](blocks, [2020])["clubs"]["Benfica"]["mean"] is None


def test_missing_and_zero_are_distinct() -> None:
    """A reported zero is not missing in the comparison method."""
    module = runpy.run_path(str(STUDY))
    assert module["attendance_value"]("0.0") == 0
    assert module["attendance_value"]("") is None
    with pytest.raises(ValueError):
        module["attendance_value"]("1.5")
    match = module["Match"]
    rows = [
        match(1, 2025, 1, 294, 0),
        match(2, 2025, 1, 720, 10),
        match(3, 2025, 1, 336, 20),
    ]
    blocks = module["complete_blocks"](rows)
    assert len(blocks) == 1
    assert blocks[0].counts == (0, 10, 20)
    with pytest.raises(ValueError, match="Duplicate"):
        module["complete_blocks"](rows + rows[:1])


def test_rejects_unverified_input(tmp_path: Path) -> None:
    """The real-data entry point fails before reading any unpinned file."""
    module = runpy.run_path(str(STUDY))
    path = tmp_path / "fake.csv.gz"
    path.write_bytes(b"synthetic")
    with pytest.raises(ValueError, match="size"):
        module["load_matches"](path)
    with pytest.raises(ValueError, match="schedule"):
        module["validate_schedule"]([])


FIGURES = STUDY.parent / "figures.py"


def synthetic_summary(module: dict[str, Any]) -> dict[str, Any]:
    """An aggregate summary in the analysis schema, built from synthetic blocks only."""
    block = module["HostBlock"]
    summarize = module["summarize"]
    blocks = [
        block(season, host, (900 + host, 800 + season % 7, 700 + host), 400.0)
        for season in range(2016, 2026)
        if season not in (2019, 2020)
        for host in range(15)
    ]
    blocks += [block(2019, host, (500, 400, 300), None) for host in range(4)]
    primary = [s for s in range(2016, 2026) if s not in (2019, 2020)]
    return {
        "schema_version": 1,
        "source_sha256": module["SOURCE_SHA256"],
        "source_bytes": module["SOURCE_BYTES"],
        "primary": summarize(blocks, primary),
        "sensitivity_excluding_2021": summarize(blocks, [s for s in primary if s != 2021]),
        "by_season": [summarize(blocks, [s]) for s in range(2016, 2026)],
    }


def test_figures_from_aggregate_summary(tmp_path: Path) -> None:
    """Every figure renders from the aggregate schema, never from match rows."""
    pytest.importorskip("matplotlib")
    import json

    analysis = runpy.run_path(str(STUDY))
    figures = runpy.run_path(str(FIGURES))
    summary_path = tmp_path / "summary.json"
    summary_path.write_text(json.dumps(synthetic_summary(analysis)), encoding="utf-8")
    output = tmp_path / "figures"
    assert figures["main"](["--summary", str(summary_path), "--output", str(output)]) == 0
    expected = {
        "attendance-coverage",
        "seasonal-means",
        "paired-outcomes",
        "benfica-gap-by-season",
        "increment-over-ordinary",
    }
    assert {path.name for path in output.iterdir()} == expected
    for name in expected:
        assert (output / name / "medium.png").stat().st_size > 0
        assert (output / name / "print.pdf").stat().st_size > 0


def test_figures_reject_unpinned_summary(tmp_path: Path) -> None:
    """A summary from any other source file is refused before drawing."""
    import json

    figures = runpy.run_path(str(FIGURES))
    path = tmp_path / "summary.json"
    path.write_text(json.dumps({"schema_version": 1, "source_sha256": "0" * 64}), "utf-8")
    with pytest.raises(ValueError, match="pinned source"):
        figures["load_summary"](path)
