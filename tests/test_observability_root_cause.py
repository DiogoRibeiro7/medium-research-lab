"""Offline regression tests for the observability comparison."""

import importlib.util
import sys
from pathlib import Path

import pytest

STUDY = Path(__file__).resolve().parents[1] / "studies/data-engineering/observability-root-cause"
_spec = importlib.util.spec_from_file_location("observability_study", STUDY / "benchmark.py")
assert _spec is not None and _spec.loader is not None
study = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = study
_spec.loader.exec_module(study)


def test_cutoff_and_missingness() -> None:
    baseline = {-120: 2.0, -90: 2.0, -60: 2.0, -30: 2.0}
    assert study.feature_score(baseline, 30) is None
    assert study.feature_score({**baseline, 0: 2.0, 30: 100.0}, 30) == 0
    assert study.feature_score({**baseline, 0: 100.0}, 30) > 0
    assert study.feature_score({-30: 2.0, 0: 100.0}, 30) is None


def test_candidate_inventory_and_modalities() -> None:
    metrics = [
        {
            "case_id": "c",
            "service": "observed",
            "metric": "cpu",
            "window_start_s": w,
            "mean": 1.0 if w < 0 else 10.0,
        }
        for w in (-120, -90, -60, -30, 0)
    ]
    metrics.append(
        {
            "case_id": "c",
            "service": "future-only",
            "metric": "cpu",
            "window_start_s": 0,
            "mean": 500.0,
        }
    )
    logs = [
        {
            "case_id": "c",
            "service": "log-only",
            "window_start_s": -30,
            "events": 1,
            "messages": 1,
            "keyword_events": 0,
        }
    ]
    features, candidates = study.build_features(
        {
            "metric_windows": metrics,
            "log_windows": logs,
            "span_windows": [],
            "trace_edges": [],
        }
    )
    assert candidates == {"c": {"observed", "log-only"}}
    scores, support = study.rank_scores(features, candidates, 30)
    assert all(set(s) == candidates["c"] for s in scores.values())
    assert support[("c", "metrics")] == 1
    assert support[("c", "logs")] == 0
    assert scores[("c", "fusion")]["observed"] > scores[("c", "fusion")]["log-only"]


def test_expected_tie_scores_and_missing_root() -> None:
    score = study.evaluate({"a": 2.0, "b": 1.0, "c": 1.0, "d": 1.0}, "b")
    assert score.top1 == 0
    assert score.top3 == pytest.approx(2 / 3)
    assert score.mrr == pytest.approx((1 / 2 + 1 / 3 + 1 / 4) / 3)
    assert study.evaluate({"a": 1.0}, "absent") == (0, 0, 0)


def test_bootstrap_retains_paired_repeats() -> None:
    groups = {("a", "cpu"): [0.2, 0.2, 0.2], ("b", "cpu"): [0.2, 0.2, 0.2]}
    assert study.paired_interval(groups) == pytest.approx((0.2, 0.2, 0.2))


def test_changed_input_manifest_rejected(tmp_path: Path) -> None:
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="manifest differs"):
        study.verify_inputs(tmp_path, STUDY / "source-lock.json")
