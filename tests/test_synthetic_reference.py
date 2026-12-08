"""Validate the reference design and optionally replay the complete pipeline."""

import csv
import json
import math
import runpy
import shutil
import subprocess
from pathlib import Path

import pytest

from medium_research.statistics import summarize_estimates

ROOT = Path(__file__).resolve().parents[1]
STUDY = Path("studies/statistics/synthetic-reference")
SPEC = (STUDY / "run.json").as_posix()


def test_known_target() -> None:
    """Check statistical expectations and deterministic seeded replications."""
    module = runpy.run_path(str(ROOT / STUDY / "analysis.py"))
    config = module["load_config"](ROOT / STUDY / "config.json")
    rows, scenarios = module["simulate"](config, 42)
    assert (rows, scenarios) == module["simulate"](config, 42)
    assert len(rows) == 1024
    assert [scenario.theoretical_sd for scenario in scenarios] == [0.5, 0.25]
    for scenario in scenarios:
        metrics = scenario.metrics
        assert (scenario.attempted, scenario.successful, scenario.failed) == (512, 512, 0)
        assert abs(metrics.bias) < 4 * scenario.theoretical_sd / math.sqrt(512)
        assert metrics.rmse == pytest.approx(scenario.theoretical_sd, rel=0.15)
        assert metrics.coverage == pytest.approx(0.95, abs=0.04)


@pytest.mark.parametrize(
    "override",
    [{"sigma": 0}, {"replications": True}, {"sample_sizes": [16, 16]}, {"confidence": 1}],
)
def test_invalid_design(tmp_path: Path, override: dict[str, object]) -> None:
    """Reject invalid parameters without executing the simulation."""
    module = runpy.run_path(str(ROOT / STUDY / "analysis.py"))
    document = json.loads((ROOT / STUDY / "config.json").read_text(encoding="utf-8"))
    config = tmp_path / "config.json"
    config.write_text(json.dumps(document | override), encoding="utf-8")
    with pytest.raises(ValueError):
        module["load_config"](config)


def test_full_reference_replay(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise the runner using real source, figure exports and the repository lock."""
    pytest.importorskip("matplotlib.figure")
    from medium_research.runner import run_experiment

    checkout = tmp_path / "checkout"
    checkout.mkdir()
    shutil.copytree(ROOT / STUDY, checkout / STUDY, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "src", checkout / "src", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(ROOT / "poetry.lock", checkout / "poetry.lock")
    monkeypatch.setenv("PYTHONPATH", str(checkout / "src"))
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")
    monkeypatch.setenv("MPLBACKEND", "Agg")
    monkeypatch.setenv("MPLCONFIGDIR", str(tmp_path / "mpl-cache"))
    for command in (
        ["init", "-q"],
        ["add", "."],
        ["-c", "user.name=Fixture", "-c", "user.email=test@example.com", "-c",
         "commit.gpgsign=false", "commit", "-qm", "reference fixture"],
    ):
        subprocess.run(["git", "-C", str(checkout), *command], check=True, timeout=15)
    first, replay = tmp_path / "first", tmp_path / "replay"
    evidence = run_experiment(checkout, SPEC, first)
    assert run_experiment(checkout, SPEC, replay, expected=evidence) == evidence
    assert (first / "manifest.json").read_bytes() == (replay / "manifest.json").read_bytes()
    assert evidence["retrieval"] is None
    summary = json.loads((first / STUDY / "summary.json").read_text(encoding="utf-8"))
    with (first / STUDY / "replications.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 1024
    for scenario in summary["scenarios"]:
        group = [row for row in rows if int(row["sample_size"]) == scenario["sample_size"]]
        metrics = summarize_estimates(
            [float(row["estimate"]) for row in group],
            summary["configuration"]["mean"],
            intervals=[(float(row["lower"]), float(row["upper"])) for row in group],
        )
        assert metrics.rmse == scenario["metrics"]["rmse"]
        assert metrics.coverage == scenario["metrics"]["coverage"]
    for name in json.loads((checkout / SPEC).read_text(encoding="utf-8"))["outputs"]:
        assert (first / STUDY / name).read_bytes() == (replay / STUDY / name).read_bytes()
