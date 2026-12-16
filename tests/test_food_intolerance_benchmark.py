"""Check arithmetic, provenance and deterministic output of the published benchmark."""

import csv
import json
import runpy
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "studies/social-sciences/food-intolerance-risk-perception"


def test_published_benchmark(tmp_path: Path) -> None:
    module = runpy.run_path(str(STUDY / "analysis.py"))
    module["write_outputs"](STUDY / "config.json", tmp_path)
    result = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert result["data_kind"] == "published_aggregate"
    assert result["microdata_reproduced"] is False
    assert result["changes"]["avoidance"]["absolute_change_pp"] == pytest.approx(1.17)
    assert result["changes"]["avoidance"]["relative_change_pct"] == pytest.approx(225.0)
    assert result["changes"]["avoidance"]["reported_p_value_last_vs_first"] == 0.001
    assert result["changes"]["coeliac"]["absolute_change_pp"] == pytest.approx(-0.12)
    assert result["changes"]["coeliac"]["relative_change_pct"] == pytest.approx(-17.1429)
    assert result["changes"]["coeliac"]["reported_p_value_last_vs_first"] == 0.49
    with (tmp_path / "prevalence.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 6
    assert sum(int(row["sample_n"]) for row in rows if row["outcome"] == "coeliac") == 22278
    assert rows[-1]["upper_pct"] == "2.31"
    replay = tmp_path / "replay"
    module["write_outputs"](STUDY / "config.json", replay)
    for name in ("summary.json", "prevalence.csv"):
        assert (replay / name).read_bytes() == (tmp_path / name).read_bytes()


def test_reject_invalid_interval(tmp_path: Path) -> None:
    module = runpy.run_path(str(STUDY / "analysis.py"))
    data = json.loads((STUDY / "config.json").read_text(encoding="utf-8"))
    data["cycles"][0]["avoidance"]["lower_pct"] = 0.9
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="interval"):
        module["load_config"](path)


def test_context_counts_and_intervals(tmp_path: Path) -> None:
    """Preserve distinct sample denominators and reject invalid audit counts."""
    module = runpy.run_path(str(STUDY / "analysis.py"))
    context = module["load_context"](STUDY / "config.json")
    assert context.allergy_n == 40443
    assert context.allergy_intervals == ((19.0, 18.5, 19.5), (10.8, 10.4, 11.1))
    assert (context.posts_n, context.classified_n, context.influencers_n) == (1000, 785, 100)
    data = json.loads((STUDY / "config.json").read_text(encoding="utf-8"))
    data["context_evidence"]["influencer_audit"]["classified_misinformation_n"] = 1001
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="denominator"):
        module["load_context"](path)


def test_full_figure_replay(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the actual study specification and compare every rendered artifact."""
    pytest.importorskip("matplotlib.figure")
    from medium_research.runner import run_experiment

    relative = STUDY.relative_to(ROOT)
    spec = (relative / "run.json").as_posix()
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    shutil.copytree(STUDY, checkout / relative, ignore=shutil.ignore_patterns("__pycache__"))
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
         "commit.gpgsign=false", "commit", "-qm", "figure fixture"],
    ):
        subprocess.run(["git", "-C", str(checkout), *command], check=True, timeout=15)

    first, replay = tmp_path / "first", tmp_path / "replay"
    evidence = run_experiment(checkout, spec, first)
    assert run_experiment(checkout, spec, replay, expected=evidence) == evidence
    assert evidence["retrieval"] is None
    outputs = json.loads((checkout / spec).read_text(encoding="utf-8"))["outputs"]
    assert len(outputs) == 11
    for name in outputs:
        assert (first / relative / name).read_bytes() == (replay / relative / name).read_bytes()
    for figure_id in ("nhanes-prevalence", "food-allergy-survey", "influencer-content-audit"):
        folder = first / relative / "figures" / figure_id
        metadata = json.loads((folder / "figure.json").read_text(encoding="utf-8"))
        assert metadata["figure_id"] == figure_id
        assert metadata["data_kind"] == "empirical"
        assert metadata["caption"] and metadata["alt_text"] and metadata["source"]
        assert (folder / "medium.png").read_bytes().startswith(b"\x89PNG")
        assert (folder / "print.pdf").read_bytes().startswith(b"%PDF")
