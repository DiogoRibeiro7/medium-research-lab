"""Survival Part 4 (time-varying acceptance, Cross Validated) on synthetic inputs only."""

import math
import random
import runpy
from pathlib import Path
from typing import Any

import pytest

PART = (
    Path(__file__).resolve().parents[1]
    / "studies/statistics/survival-analysis-for-data-scientists/parts"
    / "time-varying-immortal-time"
)
M: dict[str, Any] = runpy.run_path(str(PART / "analysis.py"))


def rows_from_users(users: list[tuple[int, int, bool, int | None]]) -> list[dict[str, str]]:
    """Daily risk-set rows like the registry's, from (cohort, exit day, stopped, accepted day)."""
    counts: dict[tuple[int, int, int], list[int]] = {}
    for cohort, exit_, stopped, accepted in users:
        for t in range(1, exit_ + 1):
            g = int(accepted is not None and accepted < t)
            cell = counts.setdefault((cohort, t, g), [0, 0])
            cell[0] += 1
            if stopped and t == exit_:
                cell[1] += 1
    return [
        {"cohort": str(c), "day": str(t), "accepted": str(g), "at_risk": str(n), "stopped": str(d)}
        for (c, t, g), (n, d) in sorted(counts.items())
    ]


def test_risk_sets_and_product_limit_by_hand() -> None:
    rows = rows_from_users([(2020, 3, True, None), (2020, 5, True, 2), (2020, 5, False, None)])
    table = M["cells"](rows, "day", "accepted", None)
    events = M["event_table"](table)
    assert [(e.t, e.deaths, e.at_risk) for e in events] == [
        (3, (1, 0), (2, 1)),
        (5, (0, 1), (1, 1)),
    ]
    curve = M["product_limit"](table)
    assert curve[3][0] == pytest.approx(0.5)
    assert curve[5][1] == pytest.approx(0.0)


def test_grouped_cox_recovers_a_known_ratio() -> None:
    rng = random.Random(7)
    users = []
    for i in range(8000):
        exposed = i % 2 == 0
        t = rng.expovariate(0.01 * (2 if exposed else 1))
        exit_ = min(int(t) + 1, 400)
        users.append((2020, exit_, t < 399, 0 if exposed else None))
    rows = rows_from_users(users)
    fit = M["fit_cox"](M["event_table"](M["cells"](rows, "day", "accepted", None)))
    assert math.exp(fit.beta) == pytest.approx(2.0, rel=0.08)
    stratified = M["fit_cox"](M["event_table"](M["cells"](rows, "day", "accepted", "cohort")))
    assert stratified.beta == pytest.approx(fit.beta)


def test_simulated_null_effect_fools_the_naive_analysis_only() -> None:
    naive, varying = M["simulate"](random.Random(1), users=6000)
    naive_hr = math.exp(M["fit_cox"](M["event_table"](naive)).beta)
    varying_hr = math.exp(M["fit_cox"](M["event_table"](varying)).beta)
    assert naive_hr < 0.6
    assert 0.8 < varying_hr < 1.25
