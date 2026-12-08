"""Deterministic tests for study discovery and CLI behaviour."""

import json
from pathlib import Path

import pytest

from medium_research.catalogue import CatalogueError, discover
from medium_research.cli import main


def write_study(root: Path, domain: str = "economics", identifier: str = "example-study") -> Path:
    """Write a minimal valid manifest into a temporary repository."""
    folder = root / "studies" / domain / identifier
    folder.mkdir(parents=True)
    path = folder / "study.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "id": identifier,
                "domain": domain,
                "title": "Example study",
                "status": "planned",
                "questions": ["What can be measured?"],
            }
        ),
        encoding="utf-8",
    )
    return path


def test_empty_catalogue(tmp_path: Path) -> None:
    (tmp_path / "studies").mkdir()
    assert discover(tmp_path) == ()


def test_missing_studies(tmp_path: Path) -> None:
    with pytest.raises(CatalogueError, match="Missing studies directory"):
        discover(tmp_path)


def test_discover_sorted(tmp_path: Path) -> None:
    write_study(tmp_path, identifier="z-study")
    write_study(tmp_path, identifier="a-study")
    assert [entry.id for entry in discover(tmp_path)] == ["a-study", "z-study"]


@pytest.mark.parametrize("document", ["not-json", "[]", '{"schema_version": 2}', '{}'])
def test_invalid_manifest(tmp_path: Path, document: str) -> None:
    path = write_study(tmp_path)
    path.write_text(document, encoding="utf-8")
    with pytest.raises(CatalogueError, match=r"study\.json"):
        discover(tmp_path)


def test_invalid_identity(tmp_path: Path) -> None:
    path = write_study(tmp_path)
    path.parent.rename(path.parent.with_name("wrong-folder"))
    with pytest.raises(CatalogueError, match="expected"):
        discover(tmp_path)


def test_duplicate_id(tmp_path: Path) -> None:
    write_study(tmp_path, domain="economics")
    write_study(tmp_path, domain="statistics")
    with pytest.raises(CatalogueError, match="Duplicate study id"):
        discover(tmp_path)


def test_missing_manifest(tmp_path: Path) -> None:
    write_study(tmp_path).unlink()
    with pytest.raises(CatalogueError, match="Missing study manifest"):
        discover(tmp_path)


def test_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_study(tmp_path)
    assert main(["--root", str(tmp_path), "validate"]) == 0
    assert "Validated 1 studies" in capsys.readouterr().out
    assert main(["--root", str(tmp_path), "catalogue"]) == 0
    assert json.loads(capsys.readouterr().out)["studies"][0]["id"] == "example-study"
    assert main(["--root", str(tmp_path), "list"]) == 0
    assert "economics/example-study" in capsys.readouterr().out
    assert main(["--root", str(tmp_path / "absent"), "validate"]) == 1
    assert "Missing studies directory" in capsys.readouterr().err
