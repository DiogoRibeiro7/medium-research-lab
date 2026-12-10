"""Validate publication evidence tables independently of the plotting extra."""

import csv
import math
import runpy
from pathlib import Path
from typing import Any

import pytest

STUDY = (
    Path(__file__).resolve().parents[1]
    / "studies/mathematics/mathematics-of-persistence"
)


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Load the study using its own local modules."""
    monkeypatch.syspath_prepend(str(STUDY))
    return runpy.run_path(str(STUDY / "analysis.py"))


def test_threshold_tables(model: dict[str, Any], tmp_path: Path) -> None:
    """Distinguish finite crossings, search truncation and impossible targets."""
    model["write_tables"](tmp_path, model["scenarios"](1000))
    with (tmp_path / "thresholds.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 50
    selected = {(row["scenario"], float(row["target"])): row for row in rows}
    assert selected["constant", 0.5]["first_attempt"] == "69"
    assert selected["constant", 0.999]["first_attempt"] == "688"
    assert selected["additive", 0.95]["first_attempt"] == "23"
    assert selected["relative", 0.95]["first_attempt"] == "139"
    assert selected["power-one", 0.5]["status"] == "beyond-search-horizon"
    assert selected["power-two", 0.5]["status"] == "unattainable"
    limit = 1 - math.sin(math.pi / 10) / (math.pi / 10)
    assert float(selected["power-two", 0.5]["eventual_success"]) == pytest.approx(limit)
    assert selected["perfect-dependence", 0.5]["status"] == "unattainable"
    for row in rows:
        assert row["search_horizon"] == "1000"
        assert bool(row["first_attempt"]) == (row["status"] == "reached")


def test_stopping_tables(model: dict[str, Any], tmp_path: Path) -> None:
    """Check all declared cutoffs against the optimum recorded in each group."""
    model["write_tables"](tmp_path, model["scenarios"](1000))
    with (tmp_path / "stopping.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 10 * 4 * 101
    groups: dict[tuple[str, float], list[dict[str, str]]] = {}
    for row in rows:
        key = (row["scenario"], float(row["cost"]))
        groups.setdefault(key, []).append(row)
    for group in groups.values():
        values = [float(row["expected_utility"]) for row in group]
        cutoff = int(group[0]["optimal_cutoff"])
        optimal = float(group[0]["optimal_utility"])
        assert [int(row["cutoff"]) for row in group] == list(range(101))
        assert values[cutoff] == pytest.approx(optimal, abs=1e-10)
        assert max(values) == pytest.approx(optimal, abs=1e-10)
    assert groups["constant", 2.0][0]["optimal_cutoff"] == "0"


def test_publication_output_contract() -> None:
    """Keep the declared output contract complete and duplicate-free."""
    import json

    spec = json.loads((STUDY / "run.json").read_text(encoding="utf-8"))
    expected = {"events.csv", "summary.json", "thresholds.csv", "stopping.csv"}
    for figure in (
        "learning", "diminishing-returns", "log-survival",
        "heterogeneity", "survivorship-selection", "optimal-stopping",
    ):
        expected.update(
            f"figures/{figure}/{name}"
            for name in ("medium.png", "print.pdf", "figure.json")
        )
    assert set(spec["outputs"]) == expected
    assert len(spec["outputs"]) == len(expected)
