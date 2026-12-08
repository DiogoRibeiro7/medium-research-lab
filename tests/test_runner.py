"""Small end-to-end runner tests using only synthetic inputs and local Git."""

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from medium_research import runner
from medium_research.cli import main
from medium_research.inputs import ArticleInputs

SPEC = "studies/statistics/example/run.json"
SCRIPT = '''import argparse
import json
import random
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--config", type=Path, required=True)
parser.add_argument("--output-dir", type=Path, required=True)
parser.add_argument("--seed", type=int)
parser.add_argument("--inputs", type=Path)
args = parser.parse_args()
config = json.loads(args.config.read_text())
value = random.Random(args.seed).randrange(config["limit"])
(args.output_dir / "result.json").write_text(json.dumps({"value": value}))
'''


def git(root: Path, *args: str) -> None:
    """Run Git against the fixture, not the developer checkout."""
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, timeout=15)


def checkout(tmp_path: Path, *, script: str = SCRIPT, platform_data: bool = False) -> Path:
    """Create a tiny committed fixture, including a test-only dependency lock."""
    root = tmp_path / "repo"
    directory = (root / SPEC).parent
    directory.mkdir(parents=True)
    (root / "poetry.lock").write_text("fixture lock", encoding="utf-8")
    study = {
        "schema_version": 1,
        "id": "example",
        "domain": "statistics",
        "title": "Runner fixture",
        "status": "planned",
        "questions": ["Can a synthetic analysis be replayed?"],
    }
    (directory / "study.json").write_text(json.dumps(study), encoding="utf-8")
    (directory / "config.json").write_text('{"limit": 100}', encoding="utf-8")
    (directory / "analysis.py").write_text(script, encoding="utf-8")
    contract = "article-data.json" if platform_data else None
    if contract is not None:
        (directory / contract).write_text("{}", encoding="utf-8")
    (root / SPEC).write_text(
        json.dumps({
            "schema_version": 1,
            "study_id": "example",
            "analysis_id": "example",
            "data_mode": "platform" if platform_data else "synthetic",
            "seed": 42,
            "configuration": "config.json",
            "article_data": contract,
            "outputs": ["result.json"],
        }),
        encoding="utf-8",
    )
    git(root, "init", "-q")
    git(root, "add", ".")
    git(
        root, "-c", "user.name=Fixture", "-c", "user.email=test@example.com",
        "commit", "-qm", "fixture",
    )
    return root


def test_fresh_run_and_replay(tmp_path: Path) -> None:
    root = checkout(tmp_path)
    first = tmp_path / "first"
    second = tmp_path / "second"
    expected = runner.run_experiment(root, SPEC, first)
    actual = runner.run_experiment(root, SPEC, second, expected=expected)
    assert expected == actual
    assert (first / "manifest.json").read_bytes() == (second / "manifest.json").read_bytes()
    assert (first / Path(SPEC).parent / "result.json").is_file()
    assert not (root / Path(SPEC).parent / "result.json").exists()
    assert str(tmp_path) not in (first / "manifest.json").read_text()


def test_replay_difference_preserves_prior_evidence(tmp_path: Path) -> None:
    root = checkout(tmp_path)
    first = tmp_path / "first"
    expected = runner.run_experiment(root, SPEC, first)
    destination = tmp_path / "replay"
    with pytest.raises(runner.RunError, match="Replay differs"):
        runner.run_experiment(root, SPEC, destination, expected=expected | {"schema_version": 2})
    assert not destination.exists()
    assert (first / "manifest.json").is_file()


def test_dirty_checkout(tmp_path: Path) -> None:
    root = checkout(tmp_path)
    (root / "untracked").write_text("dirty")
    with pytest.raises(runner.RunError, match="clean Git checkout"):
        runner.run_experiment(root, SPEC, tmp_path / "run")


def test_existing_destination(tmp_path: Path) -> None:
    root = checkout(tmp_path)
    with pytest.raises(runner.RunError, match="Destination already exists"):
        runner.run_experiment(root, SPEC, tmp_path)


def test_inside_checkout(tmp_path: Path) -> None:
    root = checkout(tmp_path)
    with pytest.raises(runner.RunError, match="outside the checkout"):
        runner.run_experiment(root, SPEC, root / "run")


@pytest.mark.parametrize("script", ["pass", SCRIPT + '\nPath("extra.txt").write_text("x")\n'])
def test_wrong_outputs(tmp_path: Path, script: str) -> None:
    root = checkout(tmp_path, script=script)
    destination = tmp_path / "run"
    with pytest.raises(runner.RunError, match="differ from declared outputs"):
        runner.run_experiment(root, SPEC, destination)
    assert not destination.exists()


def test_failed_analysis(tmp_path: Path) -> None:
    root = checkout(tmp_path, script="raise SystemExit(2)")
    destination = tmp_path / "run"
    with pytest.raises(runner.RunError, match="execution failed"):
        runner.run_experiment(root, SPEC, destination)
    assert not destination.exists()


def test_platform_provenance(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = checkout(tmp_path, platform_data=True)
    digest = hashlib.sha256(b"{}").hexdigest()
    record = {
        "dataset_id": "synthetic.table",
        "catalog_sha256": "a" * 64,
        "artifact_sha256": "b" * 64,
        "size_bytes": 42,
        "policy": "offline",
        "verified": True,
        "from_cache": True,
    }

    def resolve(path: Path) -> ArticleInputs:
        assert path.name == "article-data.json"
        return ArticleInputs(
            {"contract_sha256": digest, "private_path": str(tmp_path)}, {"metadata": [record]}
        )

    monkeypatch.setattr(runner, "resolve_article_data", resolve)
    destination = tmp_path / "run"
    manifest = runner.run_experiment(root, SPEC, destination)
    keys = ("dataset_id", "catalog_sha256", "artifact_sha256", "size_bytes")
    assert manifest["retrieval"] == [{key: record[key] for key in keys}]
    assert str(tmp_path) not in (destination / "manifest.json").read_text()
    assert not (destination / "inputs.json").exists()


def test_runner_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = checkout(tmp_path)
    first = tmp_path / "first"
    second = tmp_path / "second"
    common = ["--root", str(root), "--spec", SPEC]
    assert main([*common, "run", "--destination", str(first)]) == 0
    assert "Completed run" in capsys.readouterr().out
    assert main([
        *common, "reproduce", "--destination", str(second),
        "--expected", str(first / "manifest.json"),
    ]) == 0
    assert "Reproduced run" in capsys.readouterr().out
    assert (first / "manifest.json").read_bytes() == (second / "manifest.json").read_bytes()


def test_runner_cli_invalid_expected(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = checkout(tmp_path)
    expected = tmp_path / "expected.json"
    expected.write_text("[]", encoding="utf-8")
    destination = tmp_path / "replay"
    assert main([
        "--root", str(root), "reproduce", "--spec", SPEC,
        "--destination", str(destination), "--expected", str(expected),
    ]) == 1
    assert "Expected manifest" in capsys.readouterr().err
    assert not destination.exists()
