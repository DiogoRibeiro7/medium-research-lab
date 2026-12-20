"""Offline checks for score sensitivity and joint block-resampling."""

import math
import random
import runpy
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

STUDY = Path(__file__).resolve().parents[1] / "studies/economics/us-tax-policy-counterfactuals"
MODEL = runpy.run_path(str(STUDY / "m3.py"))


def test_block_indices() -> None:
    a = MODEL["block_indices"](11, 4, random.Random(42))
    b = MODEL["block_indices"](11, 4, random.Random(42))
    assert a == b and len(a) == 11
    for i in range(0, 11, 4):
        assert a[i : i + 4] == [(a[i] + j) % 11 for j in range(min(4, 11 - i))]
    with pytest.raises(ValueError, match="block length"):
        MODEL["block_indices"](3, 4, random.Random(1))


def test_refit_with_repeated_origin_rows() -> None:
    s = [-2.0, -1.0, 0.0, 1.0, 2.0, 3.0]
    design = MODEL["Design"](s, [[1.0] * 6], [[2 * v + 3 for v in s], [-v - 1 for v in s]])
    assert MODEL["fit"](design, [0, 0, 1, 1, 4, 5]) == pytest.approx([2, -1])
    with pytest.raises(ValueError, match="No independent"):
        MODEL["fit"](design, [0] * 6)


def test_refit_matches_lp_estimator() -> None:
    # Construct synthetic level histories independently and compare every horizon.
    rng = random.Random(72)
    data = {"GDP": [100.0] * 244}
    for series in MODEL["OUTCOMES"]:
        levels = [100.0]
        for _ in range(243):
            levels.append(levels[-1] * math.exp(rng.uniform(-0.02, 0.03)))
        data[series] = levels
    table = [[0.0, 0.0, rng.uniform(-1, 1), rng.uniform(-1, 1)] for _ in range(244)]
    designs = MODEL["designs"](data, table)
    full = MODEL["refit"](designs, list(range(220)))
    for series in MODEL["OUTCOMES"]:
        for h in range(13):
            r = MODEL["M1"]["projection"](
                [100 * math.log(v) for v in data[series]],
                [r[2] + r[3] for r in table],
                [0.0] * 244,
                list(range(12, 232)),
                h,
            )
            assert full[series][h] == pytest.approx(r["effect"], abs=1e-10)


def test_score_taper_and_overlap() -> None:
    gdp = dict.fromkeys(range(1980, 2026), Decimal(100))
    path = {2021: Decimal(-2)}
    actual = MODEL["extend_score"](path, gdp, Decimal("0.75"), 2)
    assert actual == {2021: Decimal("-1.50"), 2022: Decimal("-1"), 2023: Decimal("-0.5")}
    forever = MODEL["extend_score"](path, gdp, Decimal(1), None)
    assert forever[2025] == Decimal(-2)
    with pytest.raises(ValueError, match="score-path"):
        MODEL["extend_score"](path, gdp, Decimal(-1), 2)
    paths = {"erta-1981": {2000: Decimal(-1)}, "atra-rates": {2021: Decimal(-2)}}
    with pytest.raises(ValueError, match="Overlapping"):
        MODEL["score_path"](paths, "joint-restricted", gdp, Decimal(1), None)
    result = MODEL["score_path"](paths, "joint-restricted", gdp, Decimal(1), 2)
    assert min(result) == 2000 and max(result) == 2023


def test_declared_corner_grid() -> None:
    for name in MODEL["CLOSURES"]:
        cases = MODEL["cases"](name)
        keys = {(c.family, c.label) for c in cases}
        assert len(keys) == len(cases)
        corners = [c for c in cases if c.family == "combined_corners"]
        assert len(corners) == (32 if name == "tax-stabilizers" else 64)
        assert {c.tail for c in corners} == {0, 8}
        assert {c.closure.response_scale for c in corners} == {0.5, 1.5}


def test_quantiles_and_invalid_draws() -> None:
    assert MODEL["percentile"]([0.0, 10.0, 20.0, 30.0], 0.25) == pytest.approx(7.5)
    result = MODEL["interval"](
        [{"status": "ok", "v": 1}, {"status": "ok", "v": 3}, {"status": "failed", "v": None}], "v"
    )
    assert result == {
        "attempted": 3,
        "valid": 2,
        "failed": 1,
        "p025": 1.05,
        "p50": 2.0,
        "p975": 2.95,
    }
    assert MODEL["interval"]([{"status": "failed", "v": None}], "v")["p025"] is None


def test_failure_is_recorded(monkeypatch: pytest.MonkeyPatch) -> None:
    def bad(*args: Any) -> None:
        raise ValueError("Invalid fiscal state")

    monkeypatch.setitem(MODEL["M2"], "simulate", bad)
    result = MODEL["attempt"]({"draw": 1}, [], {}, {}, {}, None, (-1.0, 1.0))
    assert result["status"] == "failed" and result["draw"] == 1
    assert result["error"] == "Invalid fiscal state"
    assert all(result[k] is None for k in MODEL["METRICS"])


def test_joint_bootstrap_uses_common_origin_sample(monkeypatch: pytest.MonkeyPatch) -> None:
    indices_seen: list[list[int]] = []

    def spy_fit(design: Any, indices: list[int]) -> list[float]:
        indices_seen.append(indices.copy())
        return [float(indices[0])] * 13

    def fake_attempt(meta: dict[str, Any], *args: Any) -> dict[str, Any]:
        return {**meta, "status": "ok"}

    monkeypatch.setitem(MODEL["refit"].__globals__, "fit", spy_fit)
    monkeypatch.setitem(MODEL["bootstrap"].__globals__, "attempt", fake_attempt)
    design = MODEL["Design"]([0.0] * 12, [], [])
    curves, simulations = MODEL["bootstrap"](
        [],
        {},
        {key: {} for key in MODEL["SCENARIOS"]},
        dict.fromkeys(MODEL["OUTCOMES"], design),
        (-1.0, 1.0),
        (4,),
        2,
    )
    assert len(curves) == 2 * 4 * 13 and len(simulations) == 2 * 5
    assert len(indices_seen) == 8
    for i in (0, 4):
        assert all(v == indices_seen[i] for v in indices_seen[i : i + 4])
