"""Offline publication evidence checks; rendering uses optional locked figure dependencies."""

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

STUDY = Path(__file__).resolve().parents[1] / "studies/data-engineering/observability-root-cause"
FIGURES = STUDY / "publication/figures"
_spec = importlib.util.spec_from_file_location("observability_figures", STUDY / "figures.py")
assert _spec is not None and _spec.loader is not None
study = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = study
_spec.loader.exec_module(study)


def test_reviewed_evidence_reconciles() -> None:
    data = study.read_evidence(STUDY)
    assert len(data.summary) == 15
    assert len(data.by_fault) == 90
    assert len(data.paired) == 9
    assert data.summary[120, "fusion"].top1 == pytest.approx(0.6722222222)
    assert data.paired[120, "top1"].lower < 0 < data.paired[120, "top1"].upper


def test_changed_evidence_rejected(tmp_path: Path) -> None:
    for name in study.INPUTS:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(STUDY / name, path)
    with (tmp_path / "results/summary.csv").open("a", encoding="utf-8") as stream:
        stream.write("\n")
    with pytest.raises(ValueError, match="Reviewed benchmark input changed"):
        study.read_evidence(tmp_path)


def test_figure_receipt_and_formats() -> None:
    receipt = json.loads((FIGURES / "manifest.json").read_text(encoding="utf-8"))
    assert receipt["benchmark_commit"] == study.BENCHMARK_COMMIT
    assert receipt["inputs"] == study.INPUTS
    expected = {
        f"{figure}/{file}"
        for figure in ("localisation-at-120s", "fusion-uncertainty", "top1-by-fault")
        for file in ("figure.json", "medium.png", "print.pdf")
    }
    assert set(receipt["artifacts"]) == expected
    for name, checksum in receipt["artifacts"].items():
        assert study.digest(FIGURES / name) == checksum
    for figure in ("localisation-at-120s", "fusion-uncertainty", "top1-by-fault"):
        metadata = json.loads((FIGURES / figure / "figure.json").read_text(encoding="utf-8"))
        assert metadata["data_kind"] == "empirical"
        assert metadata["caption"] and metadata["alt_text"]
        assert (FIGURES / figure / "medium.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
        assert (FIGURES / figure / "print.pdf").read_bytes().startswith(b"%PDF-")
