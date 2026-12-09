"""Check seeded simulation, censoring, selection and aggregate evidence."""

import csv
import json
import math
import runpy
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

STUDY = (
    Path(__file__).resolve().parents[1]
    / "studies/mathematics/mathematics-of-persistence"
)


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Expose the study-local modules exactly as when running the script."""
    monkeypatch.syspath_prepend(str(STUDY))
    return runpy.run_path(str(STUDY / "analysis.py"))


def test_seeded_simulation_and_selection(model: dict[str, Any]) -> None:
    """Verify all paths at small scale against analytical benchmarks."""
    config = model["Config"](4000, (10, 50, 100), 0.95)
    events, summaries = model["simulate"](config, 20261209)
    assert (events, summaries) == model["simulate"](config, 20261209)
    assert len(events) == 10 * 101
    assert len(summaries) == 10 * 3
    for row in summaries:
        assert row.attempted == row.completed == 4000
        assert row.successes + row.censored == row.completed
        p = row.theoretical_success
        # A broad deterministic regression bound; not a simultaneous 95% test.
        tolerance = 6 * math.sqrt(p * (1 - p) / row.completed) + 2 / row.completed
        assert abs(row.simulated_success - p) <= tolerance
        assert 0 <= row.interval_lower <= row.simulated_success <= row.interval_upper <= 1
        assert 1 <= row.simulated_restricted_mean <= row.horizon
        assert abs(row.simulated_restricted_mean - row.theoretical_restricted_mean) <= (
            6 * row.horizon / (2 * math.sqrt(row.completed))
        )
    for name in (
        "beta-high-heterogeneity", "beta-moderate-heterogeneity", "beta-low-heterogeneity"
    ):
        selected = next(row for row in summaries if row.scenario == name and row.horizon == 100)
        assert selected.theoretical_success_propensity > 0.01
        assert selected.theoretical_censored_propensity < 0.01
        assert selected.simulated_success_propensity > selected.simulated_population_propensity
        assert selected.simulated_censored_propensity < selected.simulated_population_propensity
        assert selected.simulated_population_propensity == pytest.approx(
            (
                selected.successes * selected.simulated_success_propensity
                + selected.censored * selected.simulated_censored_propensity
            ) / selected.completed
        )
    perfect = [row for row in summaries if row.scenario == "perfect-dependence"]
    assert len({row.successes for row in perfect}) == 1
    assert all(row.theoretical_success == pytest.approx(0.01) for row in perfect)


def test_output_reconstruction(
    model: dict[str, Any], tmp_path: Path
) -> None:
    """Reconstruct counts, restricted means and selection metrics from CSV evidence."""
    config = model["Config"](200, (10, 20), 0.95)
    events, summaries = model["simulate"](config, 42)
    model["write_outputs"](tmp_path, config, 42, events, summaries)
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["data_kind"] == "synthetic"
    assert summary["seed"] == 42
    assert len(summary["scenarios"]) == 10
    with (tmp_path / "events.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    for result in summary["summaries"]:
        horizon = result["horizon"]
        group = [row for row in rows if row["scenario"] == result["scenario"]]
        successful = [
            row for row in group if row["event_observed"] == "1"
            and int(row["attempt"]) <= horizon
        ]
        count = sum(int(row["count"]) for row in successful)
        assert count == result["successes"]
        assert sum(int(row["count"]) for row in group) == result["completed"]
        mean = (
            sum(int(row["attempt"]) * int(row["count"]) for row in successful)
            + horizon * result["censored"]
        ) / result["completed"]
        assert mean == result["simulated_restricted_mean"]
        if result["scenario"].startswith("beta") and count:
            propensity = math.fsum(float(row["propensity_sum"]) for row in successful) / count
            assert propensity == pytest.approx(result["simulated_success_propensity"])
    original = {name: (tmp_path / name).read_bytes() for name in ("events.csv", "summary.json")}
    model["write_outputs"](tmp_path, config, 42, *model["simulate"](config, 42))
    assert all((tmp_path / name).read_bytes() == value for name, value in original.items())


def test_wilson_and_geometric_boundaries(model: dict[str, Any]) -> None:
    """Handle extreme samples without asserting zero uncertainty or infinite waiting."""
    from random import Random

    interval = model["wilson_interval"]
    assert interval(0, 100, 0.95)[0] == 0
    assert interval(0, 100, 0.95)[1] > 0
    assert interval(100, 100, 0.95)[0] < 1
    assert interval(100, 100, 0.95)[1] == 1
    geometric = model["_geometric_first_success"]
    assert geometric(0, 100, Random(42)) == 0
    assert geometric(1, 100, Random(42)) == 1
    assert geometric(1e-300, 100, Random(42)) == 0
    with pytest.raises(ValueError):
        interval(101, 100, 0.95)


@pytest.mark.parametrize(
    "override",
    [
        {"replications": True}, {"replications": 100001}, {"horizons": []},
        {"horizons": [20, 10]}, {"horizons": [10, 10]}, {"horizons": [501]},
        {"horizons": [True]}, {"confidence": 1}, {"confidence": "0.95"}, {"extra": 0},
    ],
)
def test_invalid_config(
    model: dict[str, Any], tmp_path: Path, override: dict[str, object]
) -> None:
    """Reject malformed or oversized designs without beginning simulation."""
    path = tmp_path / "config.json"
    document = {"replications": 1000, "horizons": [10, 20], "confidence": 0.95}
    path.write_text(json.dumps(document | override), encoding="utf-8")
    with pytest.raises(ValueError):
        model["load_config"](path)


def test_runner_replay(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify a small complete experiment through the standard evidence runner."""
    pytest.importorskip("matplotlib.figure")
    from medium_research.runner import run_experiment

    root = STUDY.parents[2]
    relative = STUDY.relative_to(root)
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    shutil.copytree(STUDY, checkout / relative, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(root / "src", checkout / "src", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(root / "poetry.lock", checkout / "poetry.lock")
    (checkout / relative / "config.json").write_text(
        json.dumps({"replications": 200, "horizons": [10, 20], "confidence": 0.95}),
        encoding="utf-8",
    )
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")
    monkeypatch.setenv("PYTHONPATH", str(checkout / "src"))
    monkeypatch.setenv("MPLBACKEND", "Agg")
    monkeypatch.setenv("MPLCONFIGDIR", str(tmp_path / "mpl-cache"))
    for command in (
        ["init", "-q"],
        ["add", "."],
        ["-c", "user.name=Fixture", "-c", "user.email=test@example.com", "-c",
         "commit.gpgsign=false", "commit", "-qm", "persistence fixture"],
    ):
        subprocess.run(["git", "-C", str(checkout), *command], check=True, timeout=15)
    spec = (relative / "run.json").as_posix()
    first, replay = tmp_path / "first", tmp_path / "replay"
    evidence = run_experiment(checkout, spec, first)
    assert run_experiment(checkout, spec, replay, expected=evidence) == evidence
    assert evidence["retrieval"] is None
    declared = json.loads((checkout / spec).read_text(encoding="utf-8"))["outputs"]
    for name in declared:
        assert (first / relative / name).read_bytes() == (replay / relative / name).read_bytes()
    assert (first / "manifest.json").read_bytes() == (replay / "manifest.json").read_bytes()
