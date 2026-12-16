"""Survival Part 6 (recurrent events, NHTSA recalls) on synthetic inputs only."""

import datetime as dt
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
    / "recurrent-recalls"
)
M: dict[str, Any] = runpy.run_path(str(PART / "analysis.py"))


def line(campaign: str, make: str, model: str, year: str, component: str, date: str) -> str:
    fields = [""] * 29
    fields[1], fields[2], fields[3], fields[4] = campaign, make, model, year
    fields[6], fields[10], fields[15] = component, "V", date
    return "\t".join(fields) + "\r\n"


def test_records_become_units_with_distinct_report_dates() -> None:
    lines = [
        line("10V001000", "FORD", "FOCUS", "2010", "AIR BAGS:FRONTAL", "20100105"),
        line("10V001000", "FORD", "FOCUS", "2010", "AIR BAGS:SIDE", "20100105"),
        line("10V002000", "FORD", "FOCUS", "2010", "STEERING", "20100105"),
        line("11V003000", "FORD", "FOCUS", "2010", "BRAKES", "20110301"),
        line("27V004000", "FORD", "FOCUS", "2010", "BRAKES", "20270101"),
        line("12V005000", "MERCEDES BENZ", "C CLASS", "2005", "SEATS", "20120601"),
        line("12V006000", "PETERBILT", "389", "2010", "BRAKES", "20120601"),
        "\r\n",
    ]
    counts: Counter[str] = Counter()
    records = M["parse_lines"](lines, counts)
    assert counts == Counter({"records": 7, "empty_lines": 1})
    units, summary = M["build_units"](records)
    assert [(u.make, u.model) for u in units] == [("FORD", "FOCUS"), ("MERCEDES-BENZ", "C CLASS")]
    focus = units[0]
    assert focus.first == dt.date(2010, 1, 5) and focus.first_airbag
    assert focus.later == [(dt.date(2011, 3, 1) - dt.date(2010, 1, 5)).days]
    assert focus.end == (M["FOLLOW_END"] - dt.date(2010, 1, 5)).days
    assert summary["later_events"] == 1


def unit(later: list[int], end: int) -> Any:
    return M["Unit"]("X", "Y", 2010, dt.date(2010, 1, 1), False, later, end)


def test_mean_cumulative_function_by_hand() -> None:
    units = [unit([10, 30], 100), unit([20], 25), unit([], 50)]
    mcf = M["mean_cumulative_function"](units, [5, 10, 20, 30, 60])
    assert mcf == pytest.approx([0, 1 / 3, 2 / 3, 2 / 3 + 1 / 2, 2 / 3 + 1 / 2])


def test_gaps_split_follow_up_at_each_recall() -> None:
    assert M["gaps"](unit([10, 30], 100)) == [
        (2, 0.0, 10.0, 1),
        (3, 10.0, 30.0, 1),
        (4, 30.0, 100.0, 0),
    ]
    assert M["gaps"](unit([100], 100)) == [(2, 0.0, 100.0, 1)]


def test_andersen_gill_recovers_a_rate_ratio_with_wider_robust_intervals() -> None:
    rng = random.Random(4)
    rows = []
    for c in range(3000):
        x = float(c % 2)
        frailty = rng.gammavariate(2.0, 0.5)
        rate = 0.01 * frailty * (2.0 if x else 1.0)
        t, start = 0.0, 0.0
        while True:
            t += rng.expovariate(rate)
            if t > 300:
                rows.append(M["Row"](0, start, 300.0, 0, (x,), c))
                break
            rows.append(M["Row"](0, start, t, 1, (x,), c))
            start = t
    fit = M["fit_cox"](rows, ("x",))
    assert math.exp(fit.beta[0]) == pytest.approx(2.0, rel=0.1)
    assert fit.robust_se[0] > 1.3 * fit.naive_se[0]


def test_single_event_cox_matches_known_ratio_and_strata_separate() -> None:
    rng = random.Random(9)
    rows = []
    for c in range(4000):
        x = float(c % 2)
        t = rng.expovariate(0.02 * (0.5 if x else 1.0))
        stratum = c % 3
        rows.append(M["Row"](stratum, 0.0, min(t, 80.0) * (stratum + 1), int(t < 80), (x,), c))
    fit = M["fit_cox"](rows, ("x",))
    assert math.exp(fit.beta[0]) == pytest.approx(0.5, rel=0.1)
    assert fit.robust_se[0] == pytest.approx(fit.naive_se[0], rel=0.1)
