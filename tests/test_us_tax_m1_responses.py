"""Offline tests for reconstructed shocks, HAC covariance and LP timing."""

import math
import runpy
from pathlib import Path
from typing import Any

import pytest

STUDY = Path(__file__).resolve().parents[1] / "studies/economics/us-tax-policy-counterfactuals"
MODEL = runpy.run_path(str(STUDY / "m1_responses.py"))


def test_table() -> None:
    rows = MODEL["read_table"](STUDY / "narrative-tax-table1.csv")
    dates = MODEL["DATES"]
    assert len(rows) == len(dates) == 244
    assert sum(r[2] + r[3] != 0 for r in rows) == 45
    assert rows[dates.index("1982Q1")] == [0, 0, 1.5, -44.7]
    assert rows[dates.index("2003Q3")] == [0, 0, 0, -126.4]
    assert rows[-1] == [0, 0, 0, 0]


def test_modified_table(tmp_path: Path) -> None:
    path = tmp_path / "table.csv"
    path.write_bytes((STUDY / "narrative-tax-table1.csv").read_bytes() + b"\n")
    with pytest.raises(ValueError, match="identity"):
        MODEL["read_table"](path)


def test_hac_with_missing_origin() -> None:
    # Residual scores [-1, 1, 1, -1, 0, 0]. Lag-1 product sum is zero,
    # lag-2 sum is -2. Bartlett meat is 4 - 4/3. n/(n-k) = 6/4.
    result = MODEL["regression"](
        [-1, 1, -1, 1, -1, 1],
        [-1, 3, -3, 1, -2, 2],
        [[1] * 6],
        [0, 1, 2, 4, 5, 6],
        2,
    )
    assert result["effect"] == pytest.approx(2)
    assert result["hac_se"] == pytest.approx(1 / 3)
    assert result["max_shock_variation_share"] == pytest.approx(1 / 6)
    assert result["lower95"] == pytest.approx(2 - 1.96 / 3)


def test_rank_and_dates() -> None:
    with pytest.raises(ValueError, match="No independent shock"):
        MODEL["regression"]([1] * 6, [0, 1, 2, 3, 4, 5], [[1] * 6], list(range(6)), 1)
    with pytest.raises(ValueError, match="Rank deficient"):
        MODEL["regression"]([0, 1] * 3, [0, 1, 2, 3, 4, 5], [[1] * 6, [1] * 6], list(range(6)), 1)
    with pytest.raises(ValueError, match="Invalid sample"):
        MODEL["regression"]([0, 1] * 3, [0, 1, 2, 3, 4, 5], [[1] * 6], [0, 1, 2, 3, 4, 4], 1)


@pytest.mark.parametrize("horizon,base", [(0, 1), (8, 1), (-1, 5), (-4, 5)])
def test_projection_timing(monkeypatch: pytest.MonkeyPatch, horizon: int, base: int) -> None:
    levels = [float(i * i) for i in range(50)]
    times = list(range(12, 30))
    series = [math.sin(i) for i in range(50)]

    def check(
        shock: list[float],
        outcome: list[float],
        controls: list[list[float]],
        origins: list[int],
        bandwidth: int,
    ) -> dict[str, Any]:
        assert shock == [series[t] for t in times]
        assert outcome == [levels[t + horizon] - levels[t - base] for t in times]
        assert controls[1] == [series[t - 1] for t in times]
        assert controls[5] == [levels[t - base] - levels[t - base - 1] for t in times]
        assert origins == times
        assert bandwidth == max(4, horizon + 1)
        return {"n": len(times)}

    monkeypatch.setitem(MODEL["projection"].__globals__, "regression", check)
    assert MODEL["projection"](levels, series, series, times, horizon)["n"] == len(times)


def test_sample_edges() -> None:
    with pytest.raises(ValueError, match="Incomplete outcome"):
        MODEL["projection"]([0.0] * 20, [0.0] * 20, [0.0] * 20, [12], 12)
