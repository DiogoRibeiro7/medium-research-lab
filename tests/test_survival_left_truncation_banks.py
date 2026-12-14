"""Survival Part 2 (left truncation, bank ages) on synthetic inputs only, never the FDIC files."""

import hashlib
import runpy
from datetime import date
from pathlib import Path
from typing import Any

import pytest

PART = (
    Path(__file__).resolve().parents[1]
    / "studies/statistics/survival-analysis-for-data-scientists/parts/left-truncation-banks"
)
M: dict[str, Any] = runpy.run_path(str(PART / "analysis.py"))


def test_dates_and_placeholders() -> None:
    assert M["parse_date"]("4/19/1934") == date(1934, 4, 19)
    assert M["parse_date"]("12/31/9999") is None
    assert M["parse_date"]("") is None


def test_pages_must_add_up_to_their_total() -> None:
    page = {"meta": {"total": 2}, "data": [{"data": {"CERT": 1}}, {"data": {"CERT": 2}}]}
    assert len(M["records"]([page])) == 2
    with pytest.raises(ValueError):
        M["records"]([{"meta": {"total": 3}, "data": page["data"]}])


def test_product_limit_with_delayed_entry_by_hand() -> None:
    # Entries 0, 2, 0; exits 3 (event), 5 (event), 4 (censored).
    # At 3 all three are at risk: S = 2/3. At 5 only the second: S = 0.
    curve = M["product_limit"]([0.0, 2.0, 0.0], [3.0, 5.0, 4.0], [True, True, False])
    assert M["survival_at"](curve, 3) == pytest.approx(2 / 3)
    assert M["survival_at"](curve, 4.9) == pytest.approx(2 / 3)
    assert M["survival_at"](curve, 5) == pytest.approx(0.0)
    # A bank entering at exactly the event age is not yet at risk then
    late = M["product_limit"]([0.0, 3.0], [3.0, 6.0], [True, False])
    assert late[1].at_risk == 1


def test_delayed_entry_matches_kaplan_meier_without_truncation() -> None:
    exits = [1.0, 2.0, 2.0, 3.0, 4.0]
    events = [True, True, False, True, False]
    curve = M["product_limit"]([0.0] * 5, exits, events)
    assert M["survival_at"](curve, 3) == pytest.approx(0.3)


def test_build_banks_entry_exit_and_drops() -> None:
    institutions = [
        # founded 1900, insured 1934, open: enters at the window, at age 77
        {
            "CERT": 1,
            "BKCLASS": "NM",
            "ESTYMD": "01/01/1900",
            "INSDATE": "01/01/1934",
            "ENDEFYMD": "12/31/9999",
        },
        # founded 1985, failed 1990
        {
            "CERT": 2,
            "BKCLASS": "N",
            "ESTYMD": "06/01/1985",
            "INSDATE": "06/01/1985",
            "ENDEFYMD": "03/01/1990",
        },
        # a savings association: not a commercial bank
        {
            "CERT": 3,
            "BKCLASS": "SL",
            "ESTYMD": "01/01/1950",
            "INSDATE": "01/01/1989",
            "ENDEFYMD": "12/31/9999",
        },
        # merged in 1960: left before the window
        {
            "CERT": 4,
            "BKCLASS": "SM",
            "ESTYMD": "01/01/1920",
            "INSDATE": "01/01/1934",
            "ENDEFYMD": "01/01/1960",
        },
    ]
    banks, dropped = M["build_banks"](institutions, {2: date(1990, 3, 1)}, date(2026, 12, 11))
    assert dropped == {"not_a_commercial_bank": 1, "left_before_the_window": 1}
    first, second = sorted(banks, key=lambda b: b.cert)
    assert first.entry == date(1977, 1, 1) and not first.failed
    assert first.entry_age == pytest.approx(77.0, abs=0.01)
    assert second.entry == date(1985, 6, 1) and second.failed
    assert second.exit_age == pytest.approx(4.75, abs=0.01)


def test_a_later_window_drops_banks_that_left_before_it() -> None:
    institutions = [
        {
            "CERT": 1,
            "BKCLASS": "NM",
            "ESTYMD": "01/01/1950",
            "INSDATE": "01/01/1950",
            "ENDEFYMD": "12/31/9999",
        },
        {
            "CERT": 2,
            "BKCLASS": "N",
            "ESTYMD": "01/01/1980",
            "INSDATE": "01/01/1980",
            "ENDEFYMD": "01/01/1990",
        },
    ]
    rows = M["window_sensitivity"](
        institutions, {2: date(1990, 1, 1)}, date(2026, 12, 11), starts=(1977, 1995)
    )
    assert [(r["window_start"], r["banks"], r["failures"]) for r in rows] == [
        (1977, 2, 1),
        (1995, 1, 0),
    ]


def test_rates_and_lexis_split_share_the_same_exposure() -> None:
    bank = M["Bank"](1, date(1950, 1, 1), date(1977, 1, 1), date(2010, 7, 1), True)
    entry, exit_ = [bank.entry_age], [bank.exit_age]
    bands = M["band_rates"](entry, exit_, [True])
    lexis = M["lexis_rates"]([bank])
    total = exit_[0] - entry[0]
    assert sum(b["exposure"] for b in bands) == pytest.approx(total, abs=0.01)
    assert sum(r["exposure"] for r in lexis) == pytest.approx(total, abs=0.02)
    assert sum(r["events"] for r in lexis) == 1


def test_simulation_recovers_truth_only_with_delayed_entry() -> None:
    sim = M["simulate"](n=8000, seed=11)
    for age in (10, 50):
        assert sim["delayed_entry"][age] == pytest.approx(sim["true"][age], abs=0.03)
        assert sim["naive"][age] > sim["true"][age] + 0.03


def test_verified_refuses_changed_bytes(tmp_path: Path) -> None:
    (tmp_path / "f.json").write_bytes(b"{}")
    good = {"path": "f.json", "sha256": hashlib.sha256(b"{}").hexdigest()}
    assert M["verified"](tmp_path, good) == tmp_path / "f.json"
    with pytest.raises(ValueError):
        M["verified"](tmp_path, {"path": "f.json", "sha256": "0" * 64})
