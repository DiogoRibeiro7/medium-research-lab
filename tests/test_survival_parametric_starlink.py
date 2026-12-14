"""Survival Part 5 (parametric and AFT models, Starlink reentries) on synthetic inputs only."""

import math
import random
import runpy
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

PART = (
    Path(__file__).resolve().parents[1]
    / "studies/statistics/survival-analysis-for-data-scientists/parts"
    / "parametric-aft-starlink"
)
M: dict[str, Any] = runpy.run_path(str(PART / "analysis.py"))

COLUMNS = ("#JCAT", "Satcat", "Launch_Tag", "Piece", "Type", "Name", "PLName", "LDate", "Parent")
HEADER = "\t".join((*COLUMNS, "SDate", "Primary", "DDate", "Status", "Bus"))


def row(name: str, plname: str, launch: str, end: str, status: str, bus: str, kind: str) -> str:
    first = ("S1", "1", "2020-001", "2020-001A", kind, name, plname, launch, "-")
    return "\t".join((*first, launch, "Earth", end, status, bus))


def test_catalogue_reading_and_selection() -> None:
    text = "\n".join(
        [
            HEADER,
            "# Updated 2026 Dec 14 0012:03",
            row(
                "Starlink 1",
                "Starlink V1.0-L1-01",
                "2019 Nov 11",
                "2024 Mar  3 1200?",
                "R",
                "Starlink",
                "P      R  M ",
            ),
            row(
                "Starlink 2",
                "Starlink Group 4-1-01",
                "2021 Nov 13",
                "-",
                "O",
                "Starlink",
                "P      O  M ",
            ),
            row(
                "Starlink 3",
                "Starlink Group 6-1-01",
                "2023 Feb 27",
                "-",
                "O",
                "Starlink V2M",
                "P      O  M ",
            ),
            row(
                "Starlink 4",
                "Starlink Group 10-1-01",
                "2026 Aug  1",
                "-",
                "O",
                "Starlink V2MO",
                "P      O  M ",
            ),
            row("deb Starlink 1", "", "2019 Nov 11", "-", "O", "-", "D           "),
        ]
    )
    rows, stamp = M["read_catalogue"](text)
    assert stamp == "2026 Dec 14 0012:03"
    satellites, left_out = M["starlink"](rows)
    assert [s.generation for s in satellites] == ["v1.0", "v1.5", "V2M"]
    assert left_out == {"launched_after_2026_06_30": 1}
    first = satellites[0]
    assert first.uncertain_date and first.end_code == "R"
    assert first.follow(M["CENSOR"]) == ((first.reentry - first.launch).days, 1)
    assert first.follow(M["CUTOFFS"][0]) == ((M["CUTOFFS"][0] - first.launch).days, 0)


@pytest.mark.parametrize(
    ("family", "theta", "loc"),
    [
        ("exponential", [], 6.5),
        ("weibull", [-0.4], 7.0),
        ("gompertz", [0.6], -3.0),
        ("lognormal", [0.2], 7.0),
        ("loglogistic", [-0.5], 7.0),
        ("gengamma", [-0.3, 1.2], 7.0),
        ("gengamma", [-0.3, -0.8], 7.0),
    ],
)
def test_density_is_minus_the_derivative_of_survival(
    family: str, theta: list[float], loc: float
) -> None:
    for days in (30, 400, 1500, 3000):
        log_f, _ = M["log_terms"](family, theta, loc, days)
        _, up = M["log_terms"](family, theta, loc, days + 1)
        _, down = M["log_terms"](family, theta, loc, days - 1)
        derivative = (math.exp(down) - math.exp(up)) / 2
        assert math.exp(log_f) == pytest.approx(derivative, rel=1e-3, abs=1e-12)


def simulate(
    rng: random.Random, n: int, scale: float, shape: float, horizon: int
) -> Counter[tuple[int, int, int]]:
    data: Counter[tuple[int, int, int]] = Counter()
    for _ in range(n):
        t = scale * rng.weibullvariate(1.0, shape)
        days = max(1, math.ceil(t))
        data[(min(days, horizon), int(days <= horizon), 0)] += 1
    return data


def test_weibull_fit_recovers_known_parameters_and_extrapolates() -> None:
    rng = random.Random(11)
    data = simulate(rng, 6000, scale=1500.0, shape=2.0, horizon=1200)
    model = M["fit"]("weibull", dict(data))
    assert math.exp(model.params[0]) == pytest.approx(1500, rel=0.05)
    assert 1 / math.exp(model.params[1]) == pytest.approx(2.0, rel=0.07)
    truth = 1 - math.exp(-((1826 / 1500) ** 2))
    assert 1 - model.survival(1826) == pytest.approx(truth, abs=0.04)
    pred = M["predicted_share"](model, 1826, random.Random(1))
    assert pred["low"] < pred["share"] < pred["high"]


def test_generalised_gamma_nests_the_weibull() -> None:
    rng = random.Random(5)
    data = dict(simulate(rng, 4000, scale=900.0, shape=1.5, horizon=2000))
    weibull = M["fit"]("weibull", data)
    gengamma = M["fit"]("gengamma", data)
    assert gengamma.loglik >= weibull.loglik - 1e-6
    assert gengamma.params[2] == pytest.approx(1.0, abs=0.25)  # Q = 1 is the Weibull


def test_aft_time_ratio_is_recovered() -> None:
    rng = random.Random(3)
    data: Counter[tuple[int, int, int]] = Counter()
    for group, scale in ((0, 600.0), (1, 1200.0)):
        for _ in range(4000):
            u = rng.random()
            t = scale * (u / (1 - u)) ** 0.5  # log-logistic, sigma 0.5
            days = max(1, math.ceil(t))
            data[(min(days, 1500), int(days <= 1500), group)] += 1
    model = M["fit"]("loglogistic", dict(data), 2)
    assert math.exp(model.params[1]) == pytest.approx(2.0, rel=0.06)
    assert math.exp(model.params[2]) == pytest.approx(0.5, rel=0.06)


def test_kaplan_meier_and_life_table_by_hand() -> None:
    data = {(100, 1, 0): 1, (200, 0, 0): 1, (300, 1, 0): 2}
    curve = M["kaplan_meier"](data)
    assert curve == [(100, pytest.approx(0.75), 4), (300, pytest.approx(0.0), 2)]
    assert M["km_quantile"](curve, 0.2) == 100
    table = M["life_table"](data)
    assert table[0]["reentries"] == 1
    assert table[0]["satellite_years"] == pytest.approx((100 + 182.625 * 3) / 365.25)
    assert table[1]["reentries"] == 2
