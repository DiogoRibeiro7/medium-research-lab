"""Independent statutory examples and boundary checks for the tax model."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from datetime import date
from decimal import Decimal as D
from pathlib import Path
from types import ModuleType

MODEL_PATH = (
    Path(__file__).resolve().parents[1]
    / "studies/economics/productive-investment-capital-labour-tax/tax_model.py"
)


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("productive_investment_tax_model", MODEL_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


tax = _load()
SALE = date(2026, 12, 23)


class ProgressiveTests(unittest.TestCase):
    def test_manual_ordinary_tax(self) -> None:
        self.assertEqual(tax.progressive_irs(D("0")).total, D("0"))
        self.assertEqual(tax.progressive_irs(D("8342")).ordinary_irs, D("1017.724"))
        self.assertEqual(tax.progressive_irs(D("10000")).ordinary_irs, D("1269.740"))
        self.assertEqual(tax.progressive_irs(D("86634")).ordinary_irs, D("30025.667"))

    def test_matches_published_average_column(self) -> None:
        # Independent tabulation of Column B from the November decree.
        boundaries = (
            ("8342", "0.12200"),
            ("12587", "0.13212"),
            ("17838", "0.15416"),
            ("23089", "0.17277"),
            ("29397", "0.20136"),
            ("43090", "0.24732"),
            ("46566", "0.26103"),
            ("86634", "0.34658"),
        )
        for limit, official_average in boundaries:
            with self.subTest(limit=limit):
                income = D(limit)
                model = tax.progressive_irs(income).ordinary_irs
                self.assertLess(abs(model - income * D(official_average)), D("0.25"))
                # The approximation is continuous even at the published cuts.
                just_above = tax.progressive_irs(income + D("0.01")).ordinary_irs
                self.assertGreater(just_above, model)
                self.assertLess(just_above - model, D("0.01"))

    def test_solidarity(self) -> None:
        for value, expected in (
            ("80000", "0"),
            ("80001", "0.025"),
            ("100000", "500"),
            ("250000", "4250"),
            ("250001", "4250.05"),
        ):
            with self.subTest(value=value):
                self.assertEqual(tax.progressive_irs(D(value)).solidarity, D(expected))
        self.assertEqual(tax.progressive_irs(D("100000")).total, D("36941.347"))
        self.assertEqual(tax.progressive_irs(D("250000")).total, D("112691.347"))
        top = tax.progressive_irs(D("300000"))
        self.assertEqual(top.ordinary_marginal_rate + top.solidarity_marginal_rate, D("0.53"))

    def test_invalid_inputs(self) -> None:
        for value in (D("-1"), D("NaN"), D("Infinity")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                tax.progressive_irs(value)


class CapitalTests(unittest.TestCase):
    def test_calendar_boundaries(self) -> None:
        cases = (
            (date(2024, 12, 24), "0"),
            (date(2024, 12, 23), "0"),
            (date(2024, 12, 22), "0.10"),
            (date(2021, 12, 24), "0.10"),
            (date(2021, 12, 23), "0.20"),
            (date(2018, 12, 24), "0.20"),
            (date(2018, 12, 23), "0.30"),
        )
        for acquired, expected in cases:
            with self.subTest(acquired=acquired):
                self.assertEqual(
                    tax.holding_exclusion(acquired, SALE, qualifying=True), D(expected)
                )
        self.assertEqual(
            tax.holding_exclusion(date(2010, 1, 1), SALE, qualifying=False), D("0")
        )
        # Non-leap-year calendar anniversary, not elapsed 365*n days.
        self.assertEqual(
            tax.holding_exclusion(date(2024, 2, 29), date(2026, 2, 28), qualifying=True),
            D("0"),
        )
        self.assertEqual(
            tax.holding_exclusion(date(2024, 2, 29), date(2026, 3, 1), qualifying=True),
            D("0.10"),
        )

    def test_long_holding_example(self) -> None:
        for year, amount in ((2025, "70000"), (2023, "63000"), (2020, "56000"), (2018, "49000")):
            with self.subTest(year=year):
                result = tax.securities_gain_tax(
                    D("250000"), date(year, 6, 23), SALE, qualifying=True
                )
                self.assertEqual(result.tax, D(amount))
                self.assertFalse(result.aggregated)

    def test_mandatory_aggregation(self) -> None:
        short = date(2025, 12, 24)
        just_below = tax.securities_gain_tax(
            D("6633.99"), short, SALE, qualifying=True, other_taxable_income=D("80000")
        )
        equal = tax.securities_gain_tax(
            D("6634"), short, SALE, qualifying=True, other_taxable_income=D("80000")
        )
        exactly_365 = tax.securities_gain_tax(
            D("6634"),
            date(2025, 12, 23),
            SALE,
            qualifying=True,
            other_taxable_income=D("80000"),
        )
        self.assertFalse(just_below.mandatory_aggregation)
        self.assertTrue(equal.mandatory_aggregation)
        self.assertTrue(equal.aggregated)
        self.assertEqual(equal.tax, D("6634") * D("0.471"))
        self.assertFalse(exactly_365.mandatory_aggregation)

    def test_explicit_aggregation_and_losses(self) -> None:
        elected = tax.securities_gain_tax(
            D("10000"), date(2018, 1, 1), SALE, qualifying=True, elect_aggregation=True
        )
        self.assertEqual(elected.taxable_amount, D("7000"))
        self.assertEqual(elected.tax, D("854"))
        self.assertFalse(elected.mandatory_aggregation)
        loss = tax.securities_gain_tax(D("-1000"), date(2018, 1, 1), SALE, qualifying=True)
        self.assertEqual(loss.tax, D("0"))
        self.assertEqual(loss.taxable_amount, D("0"))
        self.assertEqual(loss.gross_income, D("-1000"))

    def test_dividends_and_interest(self) -> None:
        self.assertEqual(tax.dividend_tax(D("10000"), article_40a_eligible=True).tax, D("2800"))
        eligible = tax.dividend_tax(
            D("10000"), elect_aggregation=True, article_40a_eligible=True
        )
        self.assertEqual(eligible.taxable_amount, D("5000"))
        self.assertEqual(eligible.tax, D("610"))
        ordinary = tax.dividend_tax(D("10000"), elect_aggregation=True)
        self.assertEqual(ordinary.tax, D("1269.740"))
        self.assertEqual(tax.interest_tax(D("10000")).tax, D("2800"))
        self.assertEqual(
            tax.interest_tax(D("10000"), elect_aggregation=True).tax, D("1269.740")
        )

    def test_invalid_dates_and_income(self) -> None:
        with self.assertRaises(ValueError):
            tax.securities_gain_tax(D("100"), date(2027, 1, 1), SALE, qualifying=True)
        with self.assertRaises(ValueError):
            tax.securities_gain_tax(
                D("100"), date(2020, 1, 1), date(2027, 1, 1), qualifying=True
            )
        with self.assertRaises(ValueError):
            tax.dividend_tax(D("-1"))
        with self.assertRaises(ValueError):
            tax.interest_tax(D("10000"), other_taxable_income=D("-1"))


class EmploymentAndIntegrationTests(unittest.TestCase):
    def test_full_expense_credit_at_reference(self) -> None:
        gross = D("12880")
        before_credits = tax.employment_tax(gross)
        full_credit = tax.employment_tax(gross, documented_general_expenses=D("1000"))
        self.assertAlmostEqual(before_credits.irs, D("250"), places=10)
        self.assertAlmostEqual(full_credit.irs, D("0"), places=10)
        self.assertEqual(full_credit.employee_ssc, D("1416.8"))
        self.assertEqual(full_credit.employer_ssc, D("3059"))
        self.assertAlmostEqual(full_credit.net_wage, D("11463.2"), places=10)

    def test_minimum_existence_three_branches(self) -> None:
        # Verify the derived breakpoint continuity and the statutory cap.
        boundary = D("12880") + (D("8342") - D("250") / D("0.122")) / D("3.6")
        lower = tax.employment_tax(boundary - D("0.01"))
        upper = tax.employment_tax(boundary + D("0.01"))
        self.assertLess(abs(upper.taxable_income - lower.taxable_income), D("0.1"))
        for gross in (D("0"), D("3000"), D("13000"), D("15000"), D("17000")):
            with self.subTest(gross=gross):
                result = tax.employment_tax(gross)
                self.assertGreaterEqual(result.taxable_income, D("0"))
                self.assertGreaterEqual(result.minimum_abatement, D("0"))
                self.assertLessEqual(result.minimum_abatement, gross - result.specific_deduction)
        self.assertEqual(tax.employment_tax(D("17000")).minimum_abatement, D("0"))

    def test_wage_specific_deduction_and_payroll(self) -> None:
        result = tax.employment_tax(D("100000"))
        self.assertEqual(result.employee_ssc, D("11000"))
        self.assertEqual(result.specific_deduction, D("11000"))
        self.assertEqual(result.employer_ssc, D("23750"))
        self.assertEqual(result.employer_cost, D("123750"))
        self.assertEqual(result.taxable_income, D("89000"))
        self.assertEqual(result.irs, D("31386.347"))
        self.assertEqual(result.net_wage, D("57613.653"))
        self.assertEqual(
            result.labour_cost_wedge,
            (result.irs + result.employee_ssc + result.employer_ssc) / result.employer_cost,
        )
        lower = tax.employment_tax(D("30000"))
        self.assertEqual(lower.specific_deduction, D("4587.0902"))
        self.assertEqual(tax.employment_tax(D("0")).labour_cost_wedge, D("0"))

    def test_general_expense_partial_credit(self) -> None:
        bill = tax.employment_tax(D("30000"), documented_general_expenses=D("200"))
        self.assertEqual(bill.general_expense_credit, D("70"))
        self.assertEqual(bill.irs, bill.irs_before_credits - D("70"))

    def test_integrated_profit_cashflow(self) -> None:
        result = tax.distributed_profit_tax(D("100000"))
        self.assertEqual(result.corporate_tax, D("19000"))
        self.assertEqual(result.shareholder.gross_income, D("81000"))
        self.assertEqual(result.shareholder.tax, D("22680"))
        self.assertEqual(result.net_dividend, D("58320"))
        self.assertEqual(result.effective_rate, D("0.4168"))
        stress = tax.distributed_profit_tax(D("100000"), corporate_rate=D("0.25"))
        self.assertEqual(stress.effective_rate, D("0.46"))
        with self.assertRaises(ValueError):
            tax.distributed_profit_tax(D("1"), corporate_rate=D("1.1"))
