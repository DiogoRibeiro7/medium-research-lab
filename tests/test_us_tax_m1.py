"""Verify the benchmark with a single impulse and an analytic covariance."""

import hashlib
import math
import runpy
from pathlib import Path
from typing import Any

import pytest

STUDY = Path(__file__).resolve().parents[1] / "studies/economics/us-tax-policy-counterfactuals"
MODEL = runpy.run_path(str(STUDY / "m1_benchmark.py"))


def sample() -> bytes:
    """One unit shock, unique lag responses and two cancelling residuals."""
    lines = [",".join(MODEL["FIELDS"])]
    level = 100.0
    for i, date in enumerate(MODEL["DATES"]):
        response = -(i - 19) / 100 if 20 <= i <= 32 else 0
        residual = {13: 1, 14: -1}.get(i, 0)
        level *= math.exp((0.3 + response + residual) / 100)
        lines.append(f"{date},{int(i == 20)},{level}")
    return "\n".join(lines).encode()


def evaluate(payload: bytes) -> dict[str, Any]:
    result: dict[str, Any] = MODEL["benchmark"](payload, hashlib.sha256(payload).hexdigest())
    return result


def test_impulse() -> None:
    report = evaluate(sample())
    assert report["observations"] == 232
    assert not report["matches_printed_trough"]
    assert len(report["responses"]) == 13
    for k, row in enumerate(report["responses"], 1):
        assert row["log_percent"] == pytest.approx(-k * (k + 1) / 200)
        # Each treated quarter shares the same mean of 219 untreated quarters.
        assert row["ols_se"] == pytest.approx(math.sqrt(2 / 218 * (k + k * k / 219)))


@pytest.mark.parametrize(
    "old,new",
    [(b"1947Q1", b"1947Q2"), (b",1,", b",nan,"), (b",1,", b",0,"), (b"1950Q1,0,", b"1950Q1,0,-")],
)
def test_bad_input(old: bytes, new: bytes) -> None:
    with pytest.raises(ValueError):
        evaluate(sample().replace(old, new))


def test_identity_and_missing_history() -> None:
    with pytest.raises(ValueError, match="digest"):
        MODEL["benchmark"](sample(), "0" * 64)
    with pytest.raises(ValueError):
        evaluate(sample().rsplit(b"\n", 1)[0])
