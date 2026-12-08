"""Exercise the local publication handoff without optional plotting or data dependencies."""

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from medium_research.cli import main
from medium_research.execution import EvidenceError
from medium_research.inputs import ArticleInputs
from medium_research.publication import prepare_publication
from medium_research.runner import run_experiment

STUDY = Path("studies/statistics/example")
SPEC = (STUDY / "run.json").as_posix()
SCRIPT = '''import argparse
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--config", type=Path)
parser.add_argument("--output-dir", type=Path)
parser.add_argument("--inputs", type=Path)
args = parser.parse_args()
(args.output_dir / "summary.json").write_bytes(b'{"sum":4}')
(args.output_dir / "private-intermediate.csv").write_bytes(b'1,3')
'''


def git(root: Path, *args: str) -> None:
    """Operate only on the synthetic Git fixture."""
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, timeout=15)


def commit(root: Path) -> None:
    git(root, "add", ".")
    git(root, "-c", "user.name=Fixture", "-c", "user.email=test@example.com", "-c",
        "commit.gpgsign=false", "commit", "-qm", "fixture")


def create_checkout(tmp_path: Path, *, platform: bool = False) -> Path:
    root = tmp_path / "checkout"
    folder = root / STUDY
    folder.mkdir(parents=True)
    (root / "poetry.lock").write_text("fixture lock", encoding="utf-8")
    (folder / "analysis.py").write_text(SCRIPT, encoding="utf-8")
    (folder / "config.json").write_text("{}", encoding="utf-8")
    (folder / "study.json").write_text(json.dumps({
        "schema_version": 1, "id": "example", "domain": "statistics",
        "title": "Publication fixture", "status": "planned", "questions": ["Does replay match?"],
    }), encoding="utf-8")
    (folder / "run.json").write_text(json.dumps({
        "schema_version": 1, "study_id": "example", "analysis_id": "example",
        "data_mode": "platform" if platform else "synthetic", "seed": None,
        "configuration": "config.json", "article_data": "article-data.json" if platform else None,
        "outputs": ["summary.json", "private-intermediate.csv"],
    }), encoding="utf-8")
    if platform:
        (folder / "article-data.json").write_text(json.dumps({
            "schema_version": 1, "article_id": "example", "datasets": [{
                "name": "fixture", "dataset_id": "fixture.observations", "catalog_sha256": "a" * 64,
                "parquet_sha256": "b" * 64, "columns": ["value"],
            }],
        }), encoding="utf-8")
    git(root, "init", "-q")
    commit(root)
    return root


def run_pair(root: Path, tmp_path: Path) -> tuple[Path, Path, Path]:
    first, replay = tmp_path / "first", tmp_path / "replay"
    manifest = run_experiment(root, SPEC, first)
    run_experiment(root, SPEC, replay, expected=manifest)
    return root, first, replay


@pytest.fixture
def bundles(tmp_path: Path) -> tuple[Path, Path, Path]:
    return run_pair(create_checkout(tmp_path), tmp_path)


def test_select_and_package(bundles: tuple[Path, Path, Path], tmp_path: Path) -> None:
    root, first, replay = bundles
    destination = tmp_path / "publication"
    result = prepare_publication(root, first, replay, destination, include=["summary.json"])
    assert result == destination
    assert {path.name for path in result.iterdir()} == {
        "asset--summary.json", "run-manifest.json", "publication.json"
    }
    asset = result / "asset--summary.json"
    assert asset.read_bytes() == (first / STUDY / "summary.json").read_bytes()
    document = json.loads((result / "publication.json").read_bytes())
    manifest = json.loads((first / "manifest.json").read_bytes())
    assert document["source_commit"] == manifest["evidence"]["code_commit"]
    assert document["artifacts"] == [{
        "path": asset.name, "source_path": (STUDY / "summary.json").as_posix(),
        "sha256": hashlib.sha256(asset.read_bytes()).hexdigest(),
        "size_bytes": asset.stat().st_size,
    }]
    second = prepare_publication(root, first, replay, tmp_path / "again", include=["summary.json"])
    assert {p.name: p.read_bytes() for p in result.iterdir()} == {
        p.name: p.read_bytes() for p in second.iterdir()
    }


@pytest.mark.parametrize("side", [1, 2])
def test_changed_unselected_output_refused(
    bundles: tuple[Path, Path, Path], tmp_path: Path, side: int
) -> None:
    root, first, replay = bundles
    (bundles[side] / STUDY / "private-intermediate.csv").write_bytes(b"changed")
    destination = tmp_path / "publication"
    with pytest.raises(EvidenceError, match="Evidence manifest"):
        prepare_publication(root, first, replay, destination, include=["summary.json"])
    assert not destination.exists()


@pytest.mark.parametrize("include", [[], ["summary.json", "summary.json"], ["missing.json"]])
def test_invalid_selection(
    bundles: tuple[Path, Path, Path], tmp_path: Path, include: list[str]
) -> None:
    root, first, replay = bundles
    with pytest.raises(EvidenceError, match="Select distinct declared outputs"):
        prepare_publication(root, first, replay, tmp_path / "publication", include=include)


def test_replay_manifest_mismatch(bundles: tuple[Path, Path, Path], tmp_path: Path) -> None:
    root, first, replay = bundles
    manifest = json.loads((replay / "manifest.json").read_bytes())
    manifest["python_version"] = "0.0.0"
    (replay / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(EvidenceError, match="manifests differ"):
        prepare_publication(root, first, replay, tmp_path / "publication", include=["summary.json"])


def test_existing_destination(bundles: tuple[Path, Path, Path], tmp_path: Path) -> None:
    root, first, replay = bundles
    with pytest.raises(EvidenceError, match="Destination already exists"):
        prepare_publication(root, first, replay, tmp_path, include=["summary.json"])


def test_source_commit_changed(bundles: tuple[Path, Path, Path], tmp_path: Path) -> None:
    root, first, replay = bundles
    (root / "README.md").write_text("changed", encoding="utf-8")
    commit(root)
    with pytest.raises(EvidenceError, match="source commit differs"):
        prepare_publication(root, first, replay, tmp_path / "publication", include=["summary.json"])


def test_same_bundle_refused(bundles: tuple[Path, Path, Path], tmp_path: Path) -> None:
    root, first, _ = bundles
    with pytest.raises(EvidenceError, match="separate run and replay"):
        prepare_publication(root, first, first, tmp_path / "publication", include=["summary.json"])


def test_cli(bundles: tuple[Path, Path, Path], tmp_path: Path) -> None:
    root, first, replay = bundles
    destination = tmp_path / "publication"
    assert main([
        "--root", str(root), "handoff", "--bundle", str(first), "--replay", str(replay),
        "--destination", str(destination), "--include", "summary.json",
    ]) == 0
    assert (destination / "publication.json").is_file()


def test_platform_provenance_matches_pins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = create_checkout(tmp_path, platform=True)

    def resolve(path: Path) -> ArticleInputs:
        return ArticleInputs(
            {"contract_sha256": hashlib.sha256(path.read_bytes()).hexdigest()},
            {"metadata": [{
                "dataset_id": "fixture.observations", "catalog_sha256": "a" * 64,
                "artifact_sha256": "b" * 64, "size_bytes": 42,
                "verified": True, "from_cache": True, "policy": "offline",
            }]},
        )

    monkeypatch.setattr("medium_research.runner.resolve_article_data", resolve)
    _, first, replay = run_pair(root, tmp_path)
    prepare_publication(root, first, replay, tmp_path / "publication", include=["summary.json"])
    for bundle in (first, replay):
        manifest = json.loads((bundle / "manifest.json").read_bytes())
        manifest["retrieval"][0]["artifact_sha256"] = "c" * 64
        (bundle / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(EvidenceError, match="differs from article data pins"):
        prepare_publication(root, first, replay, tmp_path / "invalid", include=["summary.json"])
