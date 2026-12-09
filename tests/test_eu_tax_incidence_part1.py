"""Offline tests for the Part 1 analysis of the eu-tax-incidence study."""

import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
PART = ROOT / "studies" / "economics" / "eu-tax-incidence" / "parts" / "payroll-contribution-shift"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "payroll_contribution_shift", PART / "analysis.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


analysis = _load()
CONFIG: dict[str, Any] = json.loads((PART / "config.json").read_text(encoding="utf-8"))


def test_quarter_range_is_inclusive() -> None:
    assert analysis.quarter_range("2017-Q3", "2018-Q2") == [
        "2017-Q3",
        "2017-Q4",
        "2018-Q1",
        "2018-Q2",
    ]


def test_mechanical_effects_match_the_design() -> None:
    assert analysis.mechanical_effect(CONFIG["treated"]["RO"]) == pytest.approx(-0.1827, abs=1e-4)
    assert analysis.mechanical_effect(CONFIG["treated"]["LT"]) == pytest.approx(-0.2537, abs=1e-4)


def test_romanian_net_pay_is_neutral_only_with_full_pass_back() -> None:
    rates = CONFIG["treated"]["RO"]
    assert analysis.net_pay_change(1.0, rates) == pytest.approx(0.0013, abs=2e-4)
    assert math.expm1(analysis.net_pay_change(0.0, rates)) == pytest.approx(-0.166, abs=1e-3)


def test_lithuanian_worked_example() -> None:
    rates = CONFIG["treated"]["LT"]
    before = 1000 * analysis.net_share(rates, "before")
    after = 1289 * analysis.net_share(rates, "after")
    assert before == pytest.approx(760.0)
    assert after == pytest.approx(779.845)


def test_detrend_removes_a_linear_pre_trend() -> None:
    series = [0.1 * t + 2.0 for t in range(8)] + [0.1 * 8 + 2.5]
    result = analysis.detrend(series, pre_periods=8)
    assert max(abs(v) for v in result[:8]) < 1e-12
    assert result[8] == pytest.approx(0.5)


def test_reads_jsonstat_rows(tmp_path: Path) -> None:
    document = {
        "id": ["geo", "time"],
        "size": [2, 2],
        "dimension": {
            "geo": {"category": {"index": {"RO": 0, "LT": 1}}},
            "time": {"category": {"index": ["2018-Q1", "2018-Q2"]}},
        },
        "value": {"0": 1.0, "3": 4.0},
        "status": {"3": "b"},
    }
    path = tmp_path / "fixture.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    rows = analysis.read_jsonstat(path)
    assert {(r["geo"], r["time"], r["value"], r["flag"]) for r in rows} == {
        ("RO", "2018-Q1", 1.0, ""),
        ("LT", "2018-Q2", 4.0, "b"),
    }


def test_reads_curated_rows_like_jsonstat(tmp_path: Path) -> None:
    arrow = pytest.importorskip("pyarrow")
    parquet = pytest.importorskip("pyarrow.parquet")
    table = arrow.table(
        {
            "geo": ["RO", "RO", "LT"],
            "time": [2016, 2017, 2017],
            "value": [1.0, None, 4.0],
            "status": [None, "c", "b"],
        }
    )
    path = tmp_path / "fixture.parquet"
    parquet.write_table(table, path)
    rows = analysis.read_parquet_rows(path, ["geo", "time", "value", "status"])
    # A status without a value is not a JSON-stat value cell, so it is left out.
    assert rows == [
        {"geo": "RO", "time": "2016", "value": 1.0, "flag": ""},
        {"geo": "LT", "time": "2017", "value": 4.0, "flag": "b"},
    ]


def test_platform_report_must_name_every_input(tmp_path: Path) -> None:
    report = tmp_path / "inputs.json"
    report.write_text(json.dumps({"datasets": {"labour_cost_index": {}}}), encoding="utf-8")
    with pytest.raises(ValueError, match="Expected platform inputs"):
        analysis.platform_rows(report)


def test_refuses_unpinned_registry_bytes(tmp_path: Path) -> None:
    folder = tmp_path / "datasets" / "example" / "raw"
    folder.mkdir(parents=True)
    (folder / "a.json").write_bytes(b"{}")
    good = {
        "registry_dataset": "example",
        "registry_files": {"a.json": hashlib.sha256(b"{}").hexdigest()},
    }
    assert analysis.verified_inputs(tmp_path, good)["a.json"] == folder / "a.json"
    bad = {"registry_dataset": "example", "registry_files": {"a.json": "0" * 64}}
    with pytest.raises(ValueError, match="differs from pinned"):
        analysis.verified_inputs(tmp_path, bad)


def test_screen_threshold_is_two_points_of_share() -> None:
    threshold = analysis.share_to_ratio_threshold(22.25, 2.0)
    s0, s1 = 0.2225, 0.2425
    assert threshold == pytest.approx(math.log(s1 / (1 - s1)) - math.log(s0 / (1 - s0)))
