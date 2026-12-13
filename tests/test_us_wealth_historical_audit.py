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
