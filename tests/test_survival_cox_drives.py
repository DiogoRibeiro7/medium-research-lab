"""Survival Part 3 (Cox model, 12 TB drives) on synthetic inputs only, never the Backblaze files."""

import math
import random
import runpy
from datetime import date
from pathlib import Path
from typing import Any

import pytest

PART = (
    Path(__file__).resolve().parents[1]
    / "studies/statistics/survival-analysis-for-data-scientists/parts"
    / "cox-proportional-hazards-drives"
)
M: dict[str, Any] = runpy.run_path(str(PART / "analysis.py"))
Drive = M["Drive"]
END = date(2026, 6, 30)


def row(**fields: str) -> dict[str, str]:
    base = {
        "serial_number": "X",
        "model": "ST12000NM0007",
        "models_seen": "",
        "capacity_bytes": "12000138625024",
        "first_date": "2020-01-01",
        "last_date": "2020-12-31",
        "days_observed": "366",
        "failure_date": "",
        "failure_rows": "0",
        "poh_first": "48",
        "poh_first_date": "2020-01-01",
        "poh_last": str(48 + 365 * 24),
        "poh_last_date": "2020-12-31",
    }
    base.update(fields)
    return base


def test_drives_use_power_on_age_and_count_what_they_drop() -> None:
    rows = [
        row(),
        row(
            serial_number="F",
            failure_date="2020-07-01",
            failure_rows="1",
            last_date="2020-07-01",
            poh_last=str(48 + 182 * 24),
            poh_last_date="2020-07-01",
        ),
        row(
            serial_number="OPEN",
            last_date="2026-06-30",
            poh_last_date="2026-06-30",
            poh_last=str(48 + 2372 * 24),
        ),
        row(serial_number="OFF", poh_last=str(48 + 165 * 24)),
        row(serial_number="FAST", poh_last=str(48 + 500 * 24)),
        row(serial_number="NOPOH", poh_first="", poh_first_date="", poh_last="", poh_last_date=""),
        row(serial_number="OTHER", model="ST4000DM000"),
    ]
    drives, dropped = M["build_drives"](rows, END)
    assert dropped == {
        "kept_switched_off_for_a_while": 1,
        "power_on_hours_exceed_calendar": 1,
        "no_power_on_hours": 1,
    }
    first, failed, still_open, switched_off = drives
    assert (first.entry, first.exit, first.event, first.retired) == (2, 368, False, True)
    assert (failed.exit, failed.event, failed.retired) == (185, True, False)
    assert still_open.retired is False and still_open.event is False
    # Off for 200 days: power-on age grows by 165 days, not 365.
    assert switched_off.exit == 2 + 165 + 1


def test_product_limit_with_delayed_entry() -> None:
    drives = [
        Drive("a", 2020, 0, 4, True, False),
        Drive("a", 2020, 0, 7, False, True),
        Drive("a", 2020, 30, 33, True, False),
        Drive("a", 2020, 2, 12, False, False),
        Drive("a", 2020, 5, 9, True, False),
    ]
    curve = M["product_limit"](drives)
    assert [(s.t, s.at_risk, s.events) for s in curve[1:]] == [(4, 3, 1), (9, 2, 1), (33, 1, 1)]
    assert curve[2].survival == pytest.approx(1 / 3)
    assert curve[3].survival == 0.0


def test_entry_at_an_event_age_is_not_at_risk() -> None:
    drives = [
        Drive("A", 2020, 0, 10, True, False),
        Drive("B", 2020, 10, 20, False, False),
        Drive("B", 2020, 9, 20, False, False),
    ]
    table = M["event_table"](drives, ("A", "B"))
    assert [(r.t, r.deaths, r.at_risk) for r in table] == [(10, (1, 0), (1, 1))]


def test_rmst_without_events_is_the_horizon_and_one_step_is_exact() -> None:
    flat = M["product_limit"]([Drive("a", 2020, 0, 100, False, False)])
    assert M["rmst"](flat, 50) == (50, 0.0)
    curve = M["product_limit"](
        [Drive("a", 2020, 0, 10, True, False), Drive("a", 2020, 0, 100, False, False)]
    )
    area, variance = M["rmst"](curve, 50)
    assert area == pytest.approx(10 + 0.5 * 40)
    assert variance == pytest.approx((0.5 * 40) ** 2 * 1 / (2 * 1))


def simulate(ratio_late: float, n: int = 6000, seed: int = 3) -> list[Any]:
    """Two models: hazard 0.4/year for A; B has ratio 2 before age 2 and ratio_late after.

    Each drive enters at age 0 or 200 days and is followed to age 6 years.
    """
    rng = random.Random(seed)
    year = M["YEAR"]

    def cumulative(model_b: bool, t: float) -> float:
        if not model_b:
            return 0.4 * t
        return 0.8 * t if t < 2 else 1.6 + 0.4 * ratio_late * (t - 2)

    def invert(model_b: bool, h: float) -> float:
        if not model_b:
            return h / 0.4
        return h / 0.8 if h < 1.6 else 2 + (h - 1.6) / (0.4 * ratio_late)

    drives = []
    for i in range(n):
        model_b = i % 2 == 0
        entry = rng.choice((0, 0, 0, 200))
        failure = invert(model_b, cumulative(model_b, entry / year) + rng.expovariate(1.0))
        failed = failure < 6
        exit_days = round(min(failure, 6) * year)
        if exit_days > entry:
            model = M["MODELS"][3] if model_b else M["MODELS"][0]
            drives.append(Drive(model, 2020, entry, exit_days, failed, False))
    return drives


def fit(drives: list[Any]) -> Any:
    groups = (M["MODELS"][0], M["MODELS"][3])
    table = M["event_table"](drives, groups)
    design, names = M["indicator_design"](groups)
    return M["fit_cox"](table, design, len(names)), table, groups


def test_cox_recovers_a_constant_ratio_and_finds_no_trend() -> None:
    model, table, groups = fit(simulate(2.0))
    assert math.exp(model.beta[0]) == pytest.approx(2.0, rel=0.1)
    log_design, log_names = M["log_age_design"](groups)
    varying = M["fit_cox"](table, log_design, len(log_names))
    assert abs(varying.beta[1]) < 0.15
    assert M["chi2_sf"](2 * (varying.loglik - model.loglik), 1) > 0.01


def test_a_ratio_that_changes_with_age_is_detected() -> None:
    model, table, groups = fit(simulate(0.5))
    log_design, log_names = M["log_age_design"](groups)
    varying = M["fit_cox"](table, log_design, len(log_names))
    assert varying.beta[1] < -0.2
    assert M["chi2_sf"](2 * (varying.loglik - model.loglik), 1) < 1e-6
    design, names = M["indicator_design"](groups)
    residuals = M["schoenfeld"](table, model, design, len(names))
    assert M["zph_test"](residuals, model, len(names))["global_p"] < 1e-6


def test_chi_squared_tail() -> None:
    assert M["chi2_sf"](3.841459, 1) == pytest.approx(0.05, abs=1e-6)
    assert M["chi2_sf"](11.0705, 5) == pytest.approx(0.05, abs=1e-6)
    assert M["chi2_sf"](0.0, 3) == 1.0
