"""Small, offline tests of the run and evidence contracts."""

import hashlib
import json
from pathlib import Path

import pytest

from medium_research.execution import EvidenceError, capture_run, manifest_json, verify_run

COMMIT = "a" * 40
SPEC = "studies/statistics/example/run.json"


def make_run(root: Path, **overrides: object) -> Path:
    """Create an isolated synthetic run; never resolve external inputs."""
    directory = (root / SPEC).parent
    directory.mkdir(parents=True, exist_ok=True)
    (root / "poetry.lock").write_text("test fixture", encoding="utf-8")
    study = {
        "schema_version": 1,
        "id": "example",
        "domain": "statistics",
        "title": "Synthetic example",
        "status": "planned",
        "questions": ["Can evidence be reproduced?"],
    }
    (directory / "study.json").write_text(json.dumps(study), encoding="utf-8")
    (directory / "config.json").write_text("{}", encoding="utf-8")
    (directory / "result.txt").write_bytes(b"result\n")
    document = {
        "schema_version": 1,
        "study_id": "example",
        "analysis_id": "example",
        "data_mode": "synthetic",
        "seed": 7,
        "configuration": "config.json",
        "article_data": None,
        "outputs": ["result.txt"],
    } | overrides
    (directory / "run.json").write_text(json.dumps(document), encoding="utf-8")
    return directory


def test_capture_and_verify(tmp_path: Path) -> None:
    make_run(tmp_path)
    evidence = capture_run(tmp_path, SPEC, code_commit=COMMIT)
    assert evidence["outputs"] == [
        {
            "path": "studies/statistics/example/result.txt",
            "sha256": hashlib.sha256(b"result\n").hexdigest(),
            "size_bytes": 7,
        }
    ]
    assert evidence["article_data"] is None
    assert evidence["seed"] == 7
    assert str(tmp_path) not in manifest_json(evidence)
    assert manifest_json(evidence) == manifest_json(capture_run(tmp_path, SPEC, code_commit=COMMIT))
    verify_run(tmp_path, evidence)


@pytest.mark.parametrize("name", ["result.txt", "config.json", "study.json", "run.json"])
def test_changed_file_is_refused(tmp_path: Path, name: str) -> None:
    directory = make_run(tmp_path)
    evidence = capture_run(tmp_path, SPEC, code_commit=COMMIT)
    with (directory / name).open("ab") as stream:
        stream.write(b"\n")
    with pytest.raises(EvidenceError, match="does not match"):
        verify_run(tmp_path, evidence)


def test_missing_lock(tmp_path: Path) -> None:
    make_run(tmp_path)
    (tmp_path / "poetry.lock").unlink()
    with pytest.raises(EvidenceError, match="Missing regular file"):
        capture_run(tmp_path, SPEC, code_commit=COMMIT)


@pytest.mark.parametrize("path", ["../result.txt", "/etc/passwd", "a//b", "a\\b", "config.json"])
def test_invalid_output_path(tmp_path: Path, path: str) -> None:
    make_run(tmp_path, outputs=[path])
    with pytest.raises(EvidenceError, match=r"Invalid relative path|must be distinct"):
        capture_run(tmp_path, SPEC, code_commit=COMMIT)


def test_symlink_is_refused(tmp_path: Path) -> None:
    directory = make_run(tmp_path)
    output = directory / "result.txt"
    output.unlink()
    output.symlink_to(directory / "config.json")
    with pytest.raises(EvidenceError, match="Symbolic link refused"):
        capture_run(tmp_path, SPEC, code_commit=COMMIT)


def test_platform_requires_contract(tmp_path: Path) -> None:
    make_run(tmp_path, data_mode="platform")
    with pytest.raises(EvidenceError, match="Invalid run specification"):
        capture_run(tmp_path, SPEC, code_commit=COMMIT)


def test_wrong_identity(tmp_path: Path) -> None:
    make_run(tmp_path, study_id="other")
    with pytest.raises(EvidenceError, match="does not match study"):
        capture_run(tmp_path, SPEC, code_commit=COMMIT)


def test_bad_commit(tmp_path: Path) -> None:
    make_run(tmp_path)
    with pytest.raises(EvidenceError, match="source commit SHA"):
        capture_run(tmp_path, SPEC, code_commit="main")


def test_platform_pin_and_part(tmp_path: Path) -> None:
    directory = make_run(
        tmp_path, data_mode="platform", article_data="article-data.json", analysis_id="01-part"
    )
    part = directory / "parts" / "01-part"
    part.mkdir(parents=True)
    for name in ("run.json", "config.json", "result.txt"):
        (directory / name).rename(part / name)
    contract = part / "article-data.json"
    contract.write_text("{}", encoding="utf-8")
    relative = part.relative_to(tmp_path).as_posix() + "/run.json"
    evidence = capture_run(tmp_path, relative, code_commit=COMMIT)
    assert evidence["article_data"] == {
        "path": contract.relative_to(tmp_path).as_posix(),
        "sha256": hashlib.sha256(b"{}").hexdigest(),
        "size_bytes": 2,
    }
    verify_run(tmp_path, evidence)


@pytest.mark.parametrize("overrides", [{"schema_version": 1.0}, {"seed": 7.0}])
def test_exact_integers(tmp_path: Path, overrides: dict[str, object]) -> None:
    make_run(tmp_path, **overrides)
    with pytest.raises(EvidenceError, match="exact integers"):
        capture_run(tmp_path, SPEC, code_commit=COMMIT)


def test_changed_lock(tmp_path: Path) -> None:
    make_run(tmp_path)
    evidence = capture_run(tmp_path, SPEC, code_commit=COMMIT)
    (tmp_path / "poetry.lock").write_text("changed", encoding="utf-8")
    with pytest.raises(EvidenceError, match="does not match"):
        verify_run(tmp_path, evidence)
