"""Offline tests for the challenge-evidence part of the food intolerance study."""

import copy
import importlib.util
import json
import math
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

PART = (
    Path(__file__).resolve().parents[1]
    / "studies/social-sciences/food-intolerance-risk-perception/parts/challenge-evidence"
)


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("challenge_evidence", PART / "analysis.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


analysis = _load()
CONFIG: dict[str, Any] = json.loads((PART / "config.json").read_text(encoding="utf-8"))


def test_equal_split_p_value_on_cases_small_enough_to_enumerate() -> None:
    # Three draws: (1,1,1) has probability 6/27, (3,0,0) and its relabellings 3/27.
    assert analysis.equal_split_p_value((1, 1, 1)) == pytest.approx(1.0)
    assert analysis.equal_split_p_value((3, 0, 0)) == pytest.approx(3 / 27)
    assert analysis.equal_split_p_value((13, 24, 22)) == pytest.approx(0.164, abs=0.001)


def test_better_next_week_matches_closed_forms() -> None:
    # With independent weeks and no selection beyond "above average", the answer is 3/4.
    assert analysis.better_next_week(0.0, 2) == pytest.approx(0.75, abs=1e-4)
    # For any correlation, above the median: 1/2 + arctan(slope) / pi.
    for r in (0.3, 0.5, 0.7):
        slope = math.sqrt((1 - r) / (1 + r))
        assert analysis.better_next_week(r, 2) == pytest.approx(
            0.5 + math.atan(slope) / math.pi, abs=1e-4
        )
    assert analysis.better_next_week(0.5, 20) > analysis.better_next_week(0.5, 5)
    with pytest.raises(ValueError, match="invalid"):
        analysis.better_next_week(1.0, 10)


def test_coeliac_split_adds_up_and_brackets_the_published_prevalence() -> None:
    result = analysis.summarise(CONFIG)["coeliac"]
    parts = ("confirmed_share", "biopsied_not_confirmed_share", "never_biopsied_share")
    assert sum(result[key] for key in parts) == pytest.approx(1.0)
    low = result["prevalence_if_no_unbiopsied_case_pct"]
    high = result["prevalence_if_all_unbiopsied_cases_pct"]
    assert low < CONFIG["coeliac_positives"]["biopsy_confirmed_prevalence_pct"] < high
    # Accuracy measured in referred patients predicts far more positives than screening found.
    assert result["clinic_accuracy_predicted_positive_pct"] == pytest.approx(13.2, abs=0.05)
    assert result["implied_population_specificity_pct"] == pytest.approx(99.2, abs=0.05)


def test_factorial_effects_and_crossover_benchmarks() -> None:
    result = analysis.summarise(CONFIG)
    expectation, gluten = (result["expectancy"][k] for k in ("expectation_mm", "gluten_mm"))
    assert expectation[0] == pytest.approx(7.0)
    assert gluten[0] == pytest.approx(2.2)
    assert expectation[1] > 0 > gluten[1]
    noise = result["crossovers"]
    assert noise["classification_threshold"] == pytest.approx(113.0)
    assert noise["expected_above_threshold_if_normal"] == pytest.approx(1.34, abs=0.01)
    assert noise["p_at_least_observed_if_normal"] == pytest.approx(0.151, abs=0.001)


def test_audit_bounds_are_attainable_and_checked() -> None:
    block = CONFIG["content_audit"]
    result = analysis.audit_bounds(block)
    assert result["qualified_misinformation_min_n"] == 25
    assert result["other_misinformation_min_n"] == 545
    # Each bound is reached when the other group is as full as it can be.
    assert 25 + 760 == block["misinformation_n"] == 545 + 240
    broken = copy.deepcopy(block)
    broken["neutral_n"] += 1
    with pytest.raises(ValueError, match="add up"):
        analysis.audit_bounds(broken)


def test_survey_ratios() -> None:
    result = analysis.summarise(CONFIG)["nhanes"]
    assert result["weighted_ratio"] == pytest.approx(3.25)
    assert result["unweighted_ratio"] == pytest.approx(1.996, abs=0.001)
    assert result["largest_share_of_rise_from_undiagnosed"][1] == pytest.approx(0.256, abs=0.001)


def test_rejects_impossible_percentage() -> None:
    broken = copy.deepcopy(CONFIG)
    broken["coeliac_positives"]["seroprevalence_pct"] = 150
    with pytest.raises(ValueError, match="range"):
        analysis.summarise(broken)


def test_outputs_are_deterministic_and_match_the_run_specification(tmp_path: Path) -> None:
    pytest.importorskip("matplotlib.figure")
    declared = json.loads((PART / "run.json").read_text(encoding="utf-8"))["outputs"]
    first, second = tmp_path / "first", tmp_path / "second"
    analysis.write_outputs(CONFIG, first)
    analysis.write_outputs(CONFIG, second)
    written = sorted(p.relative_to(first).as_posix() for p in first.rglob("*") if p.is_file())
    assert written == sorted(declared)
    for name in declared:
        assert (first / name).read_bytes() == (second / name).read_bytes()
