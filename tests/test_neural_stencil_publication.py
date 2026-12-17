"""Offline publication evidence consistency checks; no raw data access."""

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

STUDY = Path(__file__).resolve().parents[1] / "studies/energy/neural-stencil-heat-transfer"
PUBLICATION = STUDY / "publication"


def read_json(path: Path) -> dict[str, Any]:
    """Read a JSON object."""
    document = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(document, dict)
    return document


def test_receipts_match_versioned_analysis() -> None:
    primary = read_json(PUBLICATION / "results.json")
    sensitivity = read_json(PUBLICATION / "sensitivity.json")
    assert primary["training_rows"] == 576
    assert primary["test_rows"] == 288
    for name, suffix in (("analysis", ".py"), ("config", ".json"), ("inputs", ".json")):
        assert primary["fingerprints"][name] == hashlib.sha256(
            (STUDY / (name + suffix)).read_bytes()
        ).hexdigest()
    assert sensitivity["primary_fingerprints"] == primary["fingerprints"]
    assert sensitivity["sensitivity_sha256"] == hashlib.sha256(
        (STUDY / "sensitivity.py").read_bytes()
    ).hexdigest()
    assert sensitivity["environment"] == primary["environment"]
    rows = sensitivity["rows"]
    assert [row["regularisation"] for row in rows] == [0, 0.0001, 0.001, 0.02, 0.1]
    assert all(row["converged"] for row in rows)
    primary_row = rows[3]
    assert primary_row["test"] == primary["test"]["neural"]
    assert primary_row["multiplier_bounds"] == pytest.approx([0.9997768, 1.0002232])
    for face in range(2):
        baseline = primary["test"]["previous_day"]["rmse"][face]
        assert baseline < primary["test"]["classical"]["rmse"][face]
        assert all(baseline < row["test"]["rmse"][face] for row in rows)


def test_publication_figures_have_both_formats() -> None:
    for name in ("holdout-benchmark", "regularisation-sensitivity"):
        directory = PUBLICATION / "figures" / name
        metadata = read_json(directory / "figure.json")
        assert metadata["figure_id"] == name
        assert metadata["data_kind"] == "empirical"
        assert {item["path"] for item in metadata["artifacts"]} == {"medium.png", "print.pdf"}
        assert (directory / "medium.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
        assert (directory / "print.pdf").read_bytes().startswith(b"%PDF-")
