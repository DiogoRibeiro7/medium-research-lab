"""Verify the synthetic identifiability experiments and numerical evidence."""

import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from statistics import NormalDist

import pytest

ROOT = Path(__file__).resolve().parents[1]
RELATIVE = Path("studies/mathematics/mathematics-of-persistence/parts/failure-identifiability")
STUDY = ROOT / RELATIVE
FILES = ("observations", "interventions", "histories", "sample-requirements", "power")
FIGURE_IDS = (
    "observational-equivalence", "reset-intervention", "outcome-histories", "trial-power",
)


def test_publication_output_contract() -> None:
    """Require the numeric files and every publication bundle in the runner manifest."""
    spec = json.loads((STUDY / "run.json").read_text(encoding="utf-8"))
    expected = {f"{name}.csv" for name in FILES} | {"summary.json"}
    expected.update(
        f"figures/{figure}/{name}"
        for figure in FIGURE_IDS
        for name in ("medium.png", "print.pdf", "figure.json")
    )
    assert set(spec["outputs"]) == expected
    assert len(spec["outputs"]) == len(expected)


def _small_config() -> dict[str, object]:
    """Use a deterministic, inexpensive version of the declared study."""
    return {
        "b": 99,
        "trajectories": 6000,
        "horizons": [10, 100, 200],
        "landmarks": [10, 100],
        "followups": [20, 100],
        "primary_landmark": 100,
        "primary_followup": 100,
        "history_attempts": 20,
        "power_sizes": [50, 200, 500],
        "power_replications": 400,
        "confidence": 0.95,
    }


def _execute(config: Path, output: Path, *, check: bool = True) -> subprocess.CompletedProcess[str]:
    """Execute the actual analysis in an isolated subprocess."""
    output.mkdir()
    return subprocess.run(
        [
            sys.executable, str(STUDY / "analysis.py"),
            "--config", str(config), "--output-dir", str(output), "--seed", "20261212",
            "--numerical-only",
        ],
        cwd=output, check=check, timeout=30, capture_output=True, text=True,
    )


def _close(estimate: float, probability: float, count: int) -> None:
    """Compare seeded results with theory using a broad regression tolerance."""
    tolerance = 6 * math.sqrt(probability * (1 - probability) / count) + 2 / count
    assert abs(estimate - probability) <= tolerance


def _approximate_power(p0: float, p1: float, n: int, alpha: float) -> float:
    """Independent normal approximation expressed in standardized units."""
    normal = NormalDist()
    mean = (p0 + p1) / 2
    null_sd = math.sqrt(2 * mean * (1 - mean))
    alt_sd = math.sqrt(p0 * (1 - p0) + p1 * (1 - p1))
    distance = abs(p1 - p0) * math.sqrt(n)
    cutoff = normal.inv_cdf(1 - alpha / 2) * null_sd
    return normal.cdf((distance - cutoff) / alt_sd) + normal.cdf(
        (-distance - cutoff) / alt_sd
    )


def test_full_numerical_contract(tmp_path: Path) -> None:
    """Cross-check all endpoint counts, risks, sample sizes and deterministic outputs."""
    config = tmp_path / "config.json"
    config.write_text(json.dumps(_small_config()), encoding="utf-8")
    first, replay = tmp_path / "first", tmp_path / "replay"
    _execute(config, first)
    _execute(config, replay)
    expected = {f"{name}.csv" for name in FILES} | {"summary.json"}
    assert {path.name for path in first.iterdir()} == expected
    for name in expected:
        assert (first / name).read_bytes() == (replay / name).read_bytes()

    summary = json.loads((first / "summary.json").read_text(encoding="utf-8"))
    assert summary["data_kind"] == "synthetic"
    assert summary["seed"] == 20261212
    assert summary["observation_identifiability"]["likelihood_ratio"] == 1
    assert summary["observation_identifiability"]["total_variation"] == 0
    tables = summary["tables"]
    assert set(tables) == set(FILES)
    assert len(tables["observations"]) == 6
    for row in tables["observations"]:
        p = row["horizon"] / (99 + row["horizon"])
        assert row["enrolled"] == 6000
        assert row["successes"] + row["censored"] == row["enrolled"]
        assert row["theoretical_success"] == pytest.approx(p)
        assert row["simulated_success"] == row["successes"] / row["enrolled"]
        _close(row["simulated_success"], p, row["enrolled"])
        assert row["lower"] <= row["simulated_success"] <= row["upper"]

    assert len(tables["interventions"]) == 8
    for row in tables["interventions"]:
        n, m = row["landmark"], row["followup"]
        control = m / (99 + n + m)
        reset = m / (99 + m) if row["mechanism"] == "attempt_age" else control
        assert row["enrolled"] == row["eligible"] + row["pre_landmark_successes"] == 6000
        assert row["eligible"] == row["reset_n"] + row["control_n"]
        _close(row["eligible"] / row["enrolled"], 99 / (99 + n), row["enrolled"])
        _close(row["reset_n"] / row["eligible"], 0.5, row["eligible"])
        assert row["control_n"] == row["control_successes"] + row["control_censored"]
        assert row["reset_n"] == row["reset_successes"] + row["reset_censored"]
        assert row["theoretical_control"] == pytest.approx(control)
        assert row["theoretical_reset"] == pytest.approx(reset)
        assert row["theoretical_difference"] == pytest.approx(reset - control, abs=1e-14)
        _close(row["simulated_control"], control, row["control_n"])
        _close(row["simulated_reset"], reset, row["reset_n"])
        assert row["simulated_difference"] == pytest.approx(
            row["simulated_reset"] - row["simulated_control"]
        )
        assert row["difference_lower"] <= row["simulated_difference"] <= row["difference_upper"]

    for mechanism in ("attempt_age", "fixed_propensity"):
        rows = [row for row in tables["histories"] if row["mechanism"] == mechanism]
        assert len(rows) == 21
        assert sum(row["group_n"] for row in rows) == 6000
        for row in rows:
            s = row["past_successes"]
            assert s + row["past_failures"] == 20
            p = (1 + s if mechanism == "fixed_propensity" else 1) / 120
            assert row["theoretical_next_success"] == pytest.approx(p)
            if row["group_n"]:
                _close(row["simulated_next_success"], p, row["group_n"])
            else:
                assert row["simulated_next_success"] is None

    assert len(tables["sample-requirements"]) == 16
    for row in tables["sample-requirements"]:
        if row["mechanism"] == "fixed_propensity":
            assert row["status"] == "null_effect"
            assert row["per_arm"] is None
            assert row["expected_enrollment"] is None
            continue
        size = row["per_arm"]
        assert row["status"] == "approximate"
        p0, p1, alpha = row["control_risk"], row["reset_risk"], row["alpha"]
        target = row["target_power"]
        assert _approximate_power(p0, p1, size, alpha) >= target
        if size > 1:
            assert _approximate_power(p0, p1, size - 1, alpha) < target
        assert row["total_eligible"] == 2 * size
        assert row["expected_enrollment"] == math.ceil(2 * size / row["eligibility"])

    assert len(tables["power"]) == 6
    for row in tables["power"]:
        assert row["replications"] == 400
        assert row["simulated_rejection_probability"] == row["rejections"] / 400
        expected_power = _approximate_power(
            row["control_risk"], row["reset_risk"], row["per_arm"], row["alpha"]
        )
        assert row["approximate_rejection_probability"] == pytest.approx(expected_power)
        # Allow discrete finite-sample and Monte Carlo error in the power approximation.
        assert abs(row["simulated_rejection_probability"] - expected_power) < 0.15
        if row["mechanism"] == "fixed_propensity":
            assert row["simulated_rejection_probability"] < 0.12


@pytest.mark.parametrize(
    "override",
    [
        {"b": True}, {"horizons": [10, 10]}, {"primary_landmark": 50},
        {"trajectories": 100001}, {"power_replications": 5001}, {"confidence": 1},
    ],
)
def test_invalid_config(tmp_path: Path, override: dict[str, object]) -> None:
    """Reject malformed designs before emitting evidence files."""
    path = tmp_path / "config.json"
    path.write_text(json.dumps(_small_config() | override), encoding="utf-8")
    output = tmp_path / "invalid"
    result = _execute(path, output, check=False)
    assert result.returncode != 0
    assert "ValueError" in result.stderr
    assert not list(output.iterdir())


def test_runner_replay(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise the actual shared runner contract in a clean minimal Git checkout."""
    pytest.importorskip("matplotlib")
    from medium_research.runner import run_experiment

    checkout = tmp_path / "checkout"
    checkout.mkdir()
    shutil.copytree(STUDY, checkout / RELATIVE, ignore=shutil.ignore_patterns("__pycache__"))
    manifest = RELATIVE.parents[1] / "study.json"
    shutil.copy2(ROOT / manifest, checkout / manifest)
    shutil.copytree(ROOT / "src", checkout / "src", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(ROOT / "poetry.lock", checkout / "poetry.lock")
    config = _small_config() | {"trajectories": 500, "power_replications": 30}
    (checkout / RELATIVE / "config.json").write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")
    monkeypatch.setenv("PYTHONPATH", str(checkout / "src"))
    for command in (
        ["init", "-q"],
        ["add", "."],
        ["-c", "user.name=Fixture", "-c", "user.email=test@example.com",
         "-c", "commit.gpgsign=false", "commit", "-qm", "identifiability fixture"],
    ):
        subprocess.run(["git", "-C", str(checkout), *command], check=True, timeout=15)
    spec = (RELATIVE / "run.json").as_posix()
    first, replay = tmp_path / "runner-first", tmp_path / "runner-replay"
    evidence = run_experiment(checkout, spec, first)
    assert evidence["retrieval"] is None
    assert run_experiment(checkout, spec, replay, expected=evidence) == evidence
    assert (first / "manifest.json").read_bytes() == (replay / "manifest.json").read_bytes()
    declared = json.loads((checkout / spec).read_text(encoding="utf-8"))["outputs"]
    for name in declared:
        assert (first / RELATIVE / name).read_bytes() == (replay / RELATIVE / name).read_bytes()
    for figure in FIGURE_IDS:
        directory = first / RELATIVE / "figures" / figure
        metadata = json.loads((directory / "figure.json").read_text(encoding="utf-8"))
        assert metadata["figure_id"] == figure
        assert metadata["data_kind"] == "synthetic"
        assert all(metadata[key] for key in ("caption", "alt_text", "source"))
        assert (directory / "medium.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
        assert (directory / "print.pdf").read_bytes().startswith(b"%PDF-")
