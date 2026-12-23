"""Stylised mainland Portugal IRS and payroll calculations for tax year 2026.

All inputs are nominal euros, and rates are decimal fractions. Calculations
retain decimal precision until presentation. This is a statutory research
model, not a tax-return estimator or a model of economic incidence.
See README.md and sources.md for scope, assumptions and legal references.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

D = Decimal
ZERO = D("0")
ONE = D("1")
# CIRS Article 68, in force at the 2026-12-23 reference date.
# Column B is retained for checks against the continuous research schedule.
BRACKETS: tuple[tuple[Decimal, Decimal, Decimal], ...] = (
    (D("8342"), D("0.1220"), D("0.12200")),
    (D("12587"), D("0.1520"), D("0.13212")),
    (D("17838"), D("0.2070"), D("0.15416")),
    (D("23089"), D("0.2360"), D("0.17277")),
    (D("29397"), D("0.3060"), D("0.20136")),
    (D("43090"), D("0.3460"), D("0.24732")),
    (D("46566"), D("0.4310"), D("0.26103")),
    (D("86634"), D("0.4460"), D("0.34658")),
)
TOP_RATE = D("0.48")
TOP_THRESHOLD = BRACKETS[-1][0]
SOLIDARITY_FIRST = D("80000")
SOLIDARITY_SECOND = D("250000")
SOLIDARITY_RATE_FIRST = D("0.025")
SOLIDARITY_RATE_SECOND = D("0.05")
CAPITAL_RATE = D("0.28")
EMPLOYEE_RATE = D("0.11")
EMPLOYER_RATE = D("0.2375")
CORPORATE_RATE = D("0.19")
IAS = D("537.13")
WORK_DEDUCTION = D("8.54") * IAS
GENERAL_EXPENSE_CAP = D("250")
MINIMUM_REFERENCE = max(D("12880"), D("1.5") * D("14") * IAS)
MINIMUM_INCOME_LIMIT = D("2.2") * D("14") * IAS


def _finite(value: Decimal, name: str) -> None:
    """Reject non-Decimal and non-finite monetary or rate inputs."""
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{name} must be a finite Decimal")


def _nonnegative(value: Decimal, name: str) -> None:
    _finite(value, name)
    if value < ZERO:
        raise ValueError(f"{name} must be nonnegative")


def _rate(value: Decimal, name: str) -> None:
    _nonnegative(value, name)
    if value > ONE:
        raise ValueError(f"{name} must not exceed one")


@dataclass(frozen=True)
class ProgressiveTax:
    """Collection before personal tax credits on an already-computed base."""

    taxable_income: Decimal
    ordinary_irs: Decimal
    solidarity: Decimal
    ordinary_marginal_rate: Decimal
    solidarity_marginal_rate: Decimal

    @property
    def total(self) -> Decimal:
        return self.ordinary_irs + self.solidarity

    @property
    def effective_rate(self) -> Decimal:
        return self.total / self.taxable_income if self.taxable_income else ZERO


def progressive_irs(taxable_income: Decimal) -> ProgressiveTax:
    """Apply Articles 68 and 68-A; no household deductions or credits.

    Integrate the published marginal rates over each slice. At a cutoff use
    the marginal rate of the bracket ending there (left-hand rate). This
    continuous research approximation avoids tiny discontinuities caused by
    the rounded official Column B averages; it is not cent-exact settlement.
    """
    _nonnegative(taxable_income, "taxable_income")
    lower = ZERO
    ordinary = ZERO
    marginal = TOP_RATE
    for upper, rate, _average in BRACKETS:
        marginal = rate
        ordinary += (min(taxable_income, upper) - lower) * rate
        if taxable_income <= upper:
            break
        lower = upper
    else:
        marginal = TOP_RATE
        ordinary += (taxable_income - lower) * marginal

    first_slice = max(ZERO, min(taxable_income, SOLIDARITY_SECOND) - SOLIDARITY_FIRST)
    second_slice = max(ZERO, taxable_income - SOLIDARITY_SECOND)
    solidarity = (
        first_slice * SOLIDARITY_RATE_FIRST + second_slice * SOLIDARITY_RATE_SECOND
    )
    if taxable_income > SOLIDARITY_SECOND:
        solidarity_marginal = SOLIDARITY_RATE_SECOND
    elif taxable_income > SOLIDARITY_FIRST:
        solidarity_marginal = SOLIDARITY_RATE_FIRST
    else:
        solidarity_marginal = ZERO
    return ProgressiveTax(
        taxable_income, ordinary, solidarity, marginal, solidarity_marginal
    )


def _anniversary(acquired: date, years: int) -> date:
    """Advance calendar years, using February 28 in non-leap years."""
    try:
        return acquired.replace(year=acquired.year + years)
    except ValueError:
        if acquired.month == 2 and acquired.day == 29:
            return acquired.replace(year=acquired.year + years, day=28)
        raise


def holding_exclusion(acquired: date, sold: date, *, qualifying: bool) -> Decimal:
    """CIRS Article 43(5) exclusion for eligible listed securities/open funds.

    The first relief requires *more than* two years; at five and eight years
    inclusivity changes. Use calendar anniversaries, not 365*n days.
    """
    if sold < acquired:
        raise ValueError("sold precedes acquired")
    if not qualifying:
        return ZERO
    if sold >= _anniversary(acquired, 8):
        return D("0.30")
    if sold >= _anniversary(acquired, 5):
        return D("0.20")
    if sold > _anniversary(acquired, 2):
        return D("0.10")
    return ZERO


@dataclass(frozen=True)
class CapitalTax:
    """Incremental IRS due from one isolated capital income scenario."""

    gross_income: Decimal
    taxable_amount: Decimal
    tax: Decimal
    aggregated: bool
    mandatory_aggregation: bool

    @property
    def effective_rate(self) -> Decimal:
        return self.tax / self.gross_income if self.gross_income > ZERO else ZERO


def _capital_tax(
    gross: Decimal,
    taxable: Decimal,
    other_taxable_income: Decimal,
    elected: bool,
    mandatory: bool,
) -> CapitalTax:
    """Separate the statutory regime from a voluntary aggregation scenario."""
    _nonnegative(other_taxable_income, "other_taxable_income")
    aggregated = elected or mandatory
    if taxable == ZERO:
        tax = ZERO
    elif aggregated:
        # Other income is an already-computed taxable base held fixed.
        with_capital = progressive_irs(other_taxable_income + taxable).total
        without_capital = progressive_irs(other_taxable_income).total
        tax = with_capital - without_capital
    else:
        tax = CAPITAL_RATE * taxable
    return CapitalTax(gross, taxable, tax, aggregated, mandatory)


def securities_gain_tax(
    net_gain: Decimal,
    acquired: date,
    sold: date,
    *,
    qualifying: bool,
    other_taxable_income: Decimal = ZERO,
    elect_aggregation: bool = False,
) -> CapitalTax:
    """Tax a single homogeneous gain/loss balance, not a mixed portfolio.

    The net input is after applicable basis adjustments and deductible costs.
    Assume no other Category G transactions or brought-forward losses. A
    negative isolated balance produces no current tax, not a tax refund.
    Article 72(14) mandates aggregation for covered assets under 365 days if
    the otherwise aggregated taxable income including the balance reaches the
    top bracket threshold. An election is modelled explicitly, not optimised.
    """
    _finite(net_gain, "net_gain")
    if sold.year != 2026:
        raise ValueError("sale must be in tax year 2026")
    _nonnegative(other_taxable_income, "other_taxable_income")
    exclusion = holding_exclusion(acquired, sold, qualifying=qualifying)
    taxable = max(ZERO, net_gain * (ONE - exclusion))
    mandatory = (
        taxable > ZERO
        and (sold - acquired).days < 365
        and other_taxable_income + taxable >= TOP_THRESHOLD
    )
    return _capital_tax(net_gain, taxable, other_taxable_income, elect_aggregation, mandatory)


def dividend_tax(
    gross_dividend: Decimal,
    *,
    other_taxable_income: Decimal = ZERO,
    elect_aggregation: bool = False,
    article_40a_eligible: bool = False,
) -> CapitalTax:
    """Ordinary dividends; Article 40-A half inclusion only if eligible/aggregated."""
    _nonnegative(gross_dividend, "gross_dividend")
    taxable = gross_dividend
    if elect_aggregation and article_40a_eligible:
        taxable *= D("0.50")
    return _capital_tax(
        gross_dividend, taxable, other_taxable_income, elect_aggregation, False
    )


def interest_tax(
    gross_interest: Decimal,
    *,
    other_taxable_income: Decimal = ZERO,
    elect_aggregation: bool = False,
) -> CapitalTax:
    """Ordinary taxable interest without a special regime."""
    _nonnegative(gross_interest, "gross_interest")
    return _capital_tax(
        gross_interest, gross_interest, other_taxable_income, elect_aggregation, False
    )


def employment_minimum_abatement(gross: Decimal, specific_deduction: Decimal) -> Decimal:
    """Article 70 minimum-existence abatement in the sole-wage, single case.

    The parameter L is reference + (first bracket limit - expense cap / first
    bracket rate) / 3.60, obtained by equating branches (b) and (c). The amount
    is clamped to the remaining wage base. The household income exclusion in
    Article 70(4)(a) applies to this single taxpayer. No other income exists.
    """
    _nonnegative(gross, "gross")
    _nonnegative(specific_deduction, "specific_deduction")
    if specific_deduction > gross:
        raise ValueError("specific_deduction exceeds gross")
    if gross > MINIMUM_INCOME_LIMIT:
        return ZERO
    first_limit, first_rate, _ = BRACKETS[0]
    allowance_equivalent = GENERAL_EXPENSE_CAP / first_rate
    l_cutoff = MINIMUM_REFERENCE + (first_limit - allowance_equivalent) / D("3.60")
    if gross <= MINIMUM_REFERENCE:
        raw = MINIMUM_REFERENCE - specific_deduction - allowance_equivalent
    elif gross <= l_cutoff:
        raw = (
            MINIMUM_REFERENCE
            - D("2.60") * (gross - MINIMUM_REFERENCE)
            - specific_deduction
            - allowance_equivalent
        )
    else:
        raw = (
            l_cutoff - first_limit - D("1.35") * (gross - l_cutoff) - specific_deduction
        )
    return max(ZERO, min(raw, gross - specific_deduction))


@dataclass(frozen=True)
class EmploymentTax:
    """Salary-only model; social contributions kept distinct from IRS."""

    gross_wage: Decimal
    employee_ssc: Decimal
    employer_ssc: Decimal
    specific_deduction: Decimal
    minimum_abatement: Decimal
    taxable_income: Decimal
    irs_before_credits: Decimal
    general_expense_credit: Decimal

    @property
    def irs(self) -> Decimal:
        return max(ZERO, self.irs_before_credits - self.general_expense_credit)

    @property
    def employer_cost(self) -> Decimal:
        return self.gross_wage + self.employer_ssc

    @property
    def net_wage(self) -> Decimal:
        return self.gross_wage - self.employee_ssc - self.irs

    @property
    def personal_burden(self) -> Decimal:
        return (
            (self.employee_ssc + self.irs) / self.gross_wage
            if self.gross_wage else ZERO
        )

    @property
    def labour_cost_wedge(self) -> Decimal:
        return (
            (self.employer_cost - self.net_wage) / self.employer_cost
            if self.employer_cost else ZERO
        )


def employment_tax(
    gross_wage: Decimal, *, documented_general_expenses: Decimal = ZERO
) -> EmploymentTax:
    """General scheme, annual salary only, single resident with no dependants.

    Apply Article 25, Article 70 and optionally Article 78-B for documented
    eligible expenses. Other credits, cash benefits, special payroll bases,
    municipal adjustments, collection minima and settlement rounding excluded.
    """
    _nonnegative(gross_wage, "gross_wage")
    _nonnegative(documented_general_expenses, "documented_general_expenses")
    employee = gross_wage * EMPLOYEE_RATE
    employer = gross_wage * EMPLOYER_RATE
    deduction = min(gross_wage, max(WORK_DEDUCTION, employee))
    abatement = employment_minimum_abatement(gross_wage, deduction)
    base = gross_wage - deduction - abatement
    irs = progressive_irs(base).total
    credit = min(GENERAL_EXPENSE_CAP, documented_general_expenses * D("0.35"), irs)
    return EmploymentTax(
        gross_wage, employee, employer, deduction, abatement, base, irs, credit
    )


@dataclass(frozen=True)
class DistributedProfitTax:
    """Illustrative integrated burden, not a value of tax incidence."""

    pretax_profit: Decimal
    corporate_tax: Decimal
    shareholder: CapitalTax

    @property
    def net_dividend(self) -> Decimal:
        return self.pretax_profit - self.corporate_tax - self.shareholder.tax

    @property
    def effective_rate(self) -> Decimal:
        return (
            (self.corporate_tax + self.shareholder.tax) / self.pretax_profit
            if self.pretax_profit else ZERO
        )


def distributed_profit_tax(
    pretax_profit: Decimal,
    *,
    corporate_rate: Decimal = CORPORATE_RATE,
    elect_aggregation: bool = False,
    other_taxable_income: Decimal = ZERO,
) -> DistributedProfitTax:
    """Domestic ordinary taxable company; full distribution after assumed IRC.

    The corporate rate is an explicit scenario, excluding municipal/state
    surtaxes, reduced regimes, allowances and tax credits. The distribution
    is assumed to qualify for Article 40-A if aggregated. The result is not
    the burden on fund capital gains and assumes no behavioural incidence.
    """
    _nonnegative(pretax_profit, "pretax_profit")
    _rate(corporate_rate, "corporate_rate")
    corporate_tax = pretax_profit * corporate_rate
    shareholder = dividend_tax(
        pretax_profit - corporate_tax,
        other_taxable_income=other_taxable_income,
        elect_aggregation=elect_aggregation,
        article_40a_eligible=True,
    )
    return DistributedProfitTax(pretax_profit, corporate_tax, shareholder)
