"""Survival Part 1 (censoring and churn labels) on synthetic inputs only, never the workbook."""

import hashlib
import math
import runpy
import zipfile
from pathlib import Path
from random import Random
from typing import Any

import pytest

PART = (
    Path(__file__).resolve().parents[1]
    / "studies/statistics/survival-analysis-for-data-scientists/parts/censoring-churn"
)
M: dict[str, Any] = runpy.run_path(str(PART / "analysis.py"))


def test_kaplan_meier_matches_hand_calculation() -> None:
    # Times 1, 2, 2+, 3, 4+: S(1) = 4/5, S(2) = 4/5 * 3/4, S(3) = that * 1/2
    curve = M["kaplan_meier"]([1, 2, 2, 3, 4], [1, 1, 0, 1, 0])
    assert M["survival_at"](curve, 0.5) == pytest.approx(1.0)
    assert M["survival_at"](curve, 1) == pytest.approx(0.8)
    assert M["survival_at"](curve, 2.5) == pytest.approx(0.6)
    assert M["survival_at"](curve, 3) == pytest.approx(0.3)
    assert M["survival_at"](curve, 10) == pytest.approx(0.3)
    # Greenwood at t = 2: 1/(5*4) + 1/(4*3)
    assert M["step_at"](curve, 2).greenwood == pytest.approx(1 / 20 + 1 / 12)
    assert M["median_time"](curve) == 3
    # Area under S up to 4: 1*1 + 0.8*1 + 0.6*1 + 0.3*1
    assert M["restricted_mean"](curve, 4) == pytest.approx(2.7)


def test_interval_contains_estimate_and_stays_in_unit_range() -> None:
    curve = M["kaplan_meier"](list(range(1, 41)), [1] * 30 + [0] * 10)
    lo, hi = M["interval"](curve, 15)
    s = M["survival_at"](curve, 15)
    assert 0.0 < lo < s < hi < 1.0


def test_kaplan_meier_equals_complete_case_without_censoring_before_horizon() -> None:
    rng = Random(3)
    times = [rng.expovariate(1 / 50) for _ in range(400)]
    events = [1] * 400
    curve = M["kaplan_meier"](times, events)
    share = sum(1 for t in times if t <= 30) / len(times)
    assert 1 - M["survival_at"](curve, 30) == pytest.approx(share)


def test_log_rank_detects_a_difference_and_not_its_absence() -> None:
    rng = Random(7)
    fast = [rng.expovariate(1 / 10) for _ in range(300)]
    slow = [rng.expovariate(1 / 20) for _ in range(300)]
    same = [rng.expovariate(1 / 10) for _ in range(300)]
    differ = M["log_rank"](fast + slow, [1] * 600, [0] * 300 + [1] * 300)
    alike = M["log_rank"](fast + same, [1] * 600, [0] * 300 + [1] * 300)
    assert differ["p"] < 1e-6 and differ["observed"] < differ["expected"]
    assert alike["p"] > 0.01


def test_logistic_recovers_coefficients() -> None:
    rng = Random(11)
    rows, labels = [], []
    for _ in range(4000):
        x = rng.gauss(0, 1)
        p = 1 / (1 + math.exp(-(-0.5 + 1.2 * x)))
        rows.append([1.0, x])
        labels.append(1 if rng.random() < p else 0)
    fit = M["logistic"](rows, labels)
    assert fit["coef"][0] == pytest.approx(-0.5, abs=0.12)
    assert fit["coef"][1] == pytest.approx(1.2, abs=0.12)


def test_cox_recovers_log_hazard_ratio_under_censoring() -> None:
    rng = Random(5)
    rows, times, events = [], [], []
    for _ in range(3000):
        x = 1.0 if rng.random() < 0.5 else 0.0
        t = rng.expovariate(0.02 * math.exp(0.7 * x))
        c = rng.uniform(0, 80)
        rows.append([x])
        times.append(min(t, c))
        events.append(1 if t <= c else 0)
    fit = M["cox"](rows, times, events)
    assert fit["coef"][0] == pytest.approx(0.7, abs=0.1)


def test_naive_label_understates_repeat_when_follow_up_is_short() -> None:
    rng = Random(2)
    customers = []
    for i in range(3000):
        first = M["NEW_FROM"] + rng.randint(0, 360)
        t = int(rng.expovariate(1 / 120)) + 1
        follow = M["LAST_DAY"] - first
        event = 1 if t <= follow else 0
        customers.append(M["NewCustomer"](str(i), first, t if event else follow, event, 50.0, True))
    truth = 1 - math.exp(-90 / 120)
    curve = M["kaplan_meier"]([c.time for c in customers], [c.event for c in customers])
    km = 1 - M["survival_at"](curve, 90)
    naive = M["_naive"](customers, 90)
    assert km == pytest.approx(truth, abs=0.03)
    assert naive < km - 0.02


def _sheet(rows: list[list[str]]) -> str:
    cells = []
    for r, row in enumerate(rows, start=1):
        parts = []
        for c, value in zip("ABCDEFGH", row, strict=False):
            if r == 1 or c in "ABCH":
                parts.append(f'<c r="{c}{r}" t="inlineStr"><is><t>{value}</t></is></c>')
            else:
                parts.append(f'<c r="{c}{r}"><v>{value}</v></c>')
        cells.append(f'<row r="{r}">{"".join(parts)}</row>')
    return (
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<sheetData>{''.join(cells)}</sheetData></worksheet>"
    )


def test_reader_and_cleaning_on_a_small_workbook(tmp_path: Path) -> None:
    header = [
        "Invoice",
        "StockCode",
        "Description",
        "Quantity",
        "InvoiceDate",
        "Price",
        "Customer ID",
        "Country",
    ]
    first = [
        header,
        ["1", "100", "x", "2", "40200.5", "3.0", "12345", "United Kingdom"],
        ["2", "POST", "x", "1", "40200.5", "5.0", "12345", "United Kingdom"],
        ["C3", "100", "x", "-1", "40201.5", "3.0", "12345", "United Kingdom"],
        ["4", "100", "x", "1", "40515.5", "3.0", "", "France"],
        ["5", "100", "x", "1", "40515.5", "2.0", "777", "France"],
    ]
    second = [
        header,
        ["5", "100", "x", "1", "40515.5", "2.0", "777", "France"],
        ["6", "100", "x", "4", "40600.0", "1.0", "777", "France"],
    ]
    path = tmp_path / "book.xlsx"
    with zipfile.ZipFile(path, "w") as book:
        book.writestr("xl/worksheets/sheet1.xml", _sheet(first))
        book.writestr("xl/worksheets/sheet2.xml", _sheet(second))
    purchases = M["clean"](M["read_lines"](path))
    assert purchases.counts["rows"] == 7
    assert purchases.counts["repeated_rows_dropped"] == 1
    assert purchases.counts["charge_or_fee"] == 1
    assert purchases.counts["cancellation_or_adjustment"] == 1
    assert purchases.counts["no_customer"] == 1
    assert purchases.spend == {"12345": {40200: 6.0}, "777": {40515: 2.0, 40600: 4.0}}
    assert purchases.country == {"12345": "United Kingdom", "777": "France"}
    group = M["new_customers"](purchases)
    assert [(c.customer, c.time, c.event) for c in group] == [("777", 85, 1)]


def test_label_backtest_counts_returns_after_the_cutoff() -> None:
    cut = M["CUTOFF"]
    spend = {
        "a": {cut - 10: 1.0, cut + 20: 1.0},  # active, returns
        "b": {cut - 200: 1.0},  # churned after 90 days, never returns
        "c": {cut - 200: 1.0, cut + 100: 1.0},  # churned after 90 days, returns
        "d": {cut - 40: 1.0},  # active at 90 days, never returns
    }
    purchases = M["Purchases"](spend=spend, country={k: "United Kingdom" for k in spend}, counts={})
    result = M["label_backtest"](purchases)
    w90 = next(w for w in result["windows"] if w["window"] == 90)
    assert w90["labelled_churned"] == 2
    assert w90["churned_who_returned"] == pytest.approx(0.5)
    assert w90["active_who_did_not_return"] == pytest.approx(0.5)
    assert result["returned_365"] == 2


def test_verified_refuses_changed_bytes(tmp_path: Path) -> None:
    (tmp_path / "f.bin").write_bytes(b"abc")
    good = {"path": "f.bin", "sha256": hashlib.sha256(b"abc").hexdigest()}
    assert M["verified"](tmp_path, good) == tmp_path / "f.bin"
    with pytest.raises(ValueError):
        M["verified"](tmp_path, {"path": "f.bin", "sha256": "0" * 64})
