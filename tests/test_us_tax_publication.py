"""Offline closeout verification and row-selection checks."""

import runpy
from pathlib import Path

import pytest

STUDY = Path(__file__).resolve().parents[1] / "studies/economics/us-tax-policy-counterfactuals"
PUB = runpy.run_path(str(STUDY / "publication.py"))


def bundle(root: Path) -> None:
    root.mkdir()
    (root / "figures").mkdir()
    (root / "tables").mkdir()
    (root / "tables/result.csv").write_text("value\n1\n", encoding="utf-8")
    PUB["write_json"](
        root / "manifest.json", {"schema_version": 1, "outputs": PUB["inventory"](root)}
    )


def test_verified_handoff(tmp_path: Path) -> None:
    first, replay, review = (tmp_path / name for name in ("first", "replay", "review"))
    bundle(first)
    bundle(replay)
    PUB["handoff"](first, replay, review)
    assert (review / "tables/result.csv").read_bytes() == b"value\n1\n"
    manifest = PUB["read_json"](review / "review-manifest.json")
    assert manifest["outputs"]["tables/result.csv"] == PUB["digest"](review / "tables/result.csv")
    assert manifest["evidence_manifest_sha256"] == PUB["digest"](review / "evidence-manifest.json")


@pytest.mark.parametrize("change", ["modified", "missing", "extra", "symlink"])
def test_inventory_rejects_changes(tmp_path: Path, change: str) -> None:
    root = tmp_path / "bundle"
    bundle(root)
    table = root / "tables/result.csv"
    if change == "modified":
        table.write_text("changed", encoding="utf-8")
    elif change == "missing":
        table.unlink()
    elif change == "extra":
        (root / "extra.csv").touch()
    else:
        table.unlink()
        table.symlink_to(tmp_path / "absent")
    with pytest.raises(ValueError):
        PUB["verify_bundle"](root)


def test_handoff_requires_replay_agreement(tmp_path: Path) -> None:
    first, replay, review = (tmp_path / name for name in ("first", "replay", "review"))
    bundle(first)
    bundle(replay)
    PUB["write_json"](
        replay / "manifest.json",
        {"schema_version": 1, "outputs": PUB["inventory"](replay), "different": True},
    )
    with pytest.raises(ValueError, match="Replay differs"):
        PUB["handoff"](first, replay, review)
    assert not review.exists()


def test_selection_rejects_missing_or_duplicate_row() -> None:
    rows = [{"closure": "mechanical", "value": "3.5"}]
    assert PUB["one"](rows, closure="mechanical")["value"] == "3.5"
    with pytest.raises(ValueError):
        PUB["one"](rows, closure="responsive")
    with pytest.raises(ValueError):
        PUB["one"](rows * 2, closure="mechanical")
    assert float(PUB["relative_change"]("100", "110")) == 10.0
