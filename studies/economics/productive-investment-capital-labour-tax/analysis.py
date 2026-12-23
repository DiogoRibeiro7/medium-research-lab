"""Deterministic statutory scenarios, not observed returns or tax advice.

Amounts are hypothetical nominal euros; results keep taxes and contributions
separate. No external data or random seed is needed.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, localcontext
from pathlib import Path
from typing import TypeAlias

from tax_model import (
    CAPITAL_RATE,
    EMPLOYER_RATE,
    ONE,
    ZERO,
    CapitalTax,
    distributed_profit_tax,
    dividend_tax,
    employment_tax,
    interest_tax,
    securities_gain_tax,
)

D = Decimal
Scalar: TypeAlias = str | int | bool | Decimal | None
Row: TypeAlias = dict[str, Scalar]


@dataclass(frozen=True)
class Config:
    """Explicit, finite scenario design; all rates are decimal fractions."""

    sale: date
    incomes: tuple[int, ...]
    summary_incomes: tuple[int, ...]
    other_incomes: tuple[int, ...]
    aggregation_gains: tuple[int, ...]
    expenses: Decimal
    corporate_rates: tuple[Decimal, ...]
    principal: Decimal
    returns: tuple[Decimal, ...]
    inflations: tuple[Decimal, ...]
    horizons: tuple[int, ...]
    coefficients: dict[int, Decimal]
    lumps: tuple[int, ...]


def _integers(value: object, name: str, *, minimum: int, maximum: int) -> tuple[int, ...]:
    if (
        not isinstance(value, list)
        or not 1 <= len(value) <= 100
        or any(type(v) is not int or not minimum <= v <= maximum for v in value)
        or value != sorted(set(value))
    ):
        raise ValueError(f"{name} must be a sorted unique list of bounded integers")
    return tuple(value)


def _decimal(value: object, name: str, *, minimum: Decimal, maximum: Decimal) -> Decimal:
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a decimal string")
    try:
        result = D(value)
    except ArithmeticError as exc:
        raise ValueError(f"invalid {name}") from exc
    if not result.is_finite() or not minimum <= result <= maximum:
        raise ValueError(f"{name} outside allowed bounds")
    return result


def _rates(value: object, name: str) -> tuple[Decimal, ...]:
    if not isinstance(value, list) or not 1 <= len(value) <= 10:
        raise ValueError(f"invalid {name} list")
    result = tuple(_decimal(v, name, minimum=ZERO, maximum=ONE) for v in value)
    if list(result) != sorted(set(result)):
        raise ValueError(f"{name} must be sorted and unique")
    return result


def load_config(path: Path) -> Config:
    """Validate keys, data types, grids, bounds and legal coefficient coverage."""
    raw: object = json.loads(path.read_text(encoding="utf-8"))
    keys = {
        "schema_version", "tax_year", "sale_date", "income_grid", "summary_incomes_eur",
        "other_taxable_income_eur", "aggregation_gains_eur",
        "documented_general_expenses_eur", "corporate_rates", "initial_principal_eur",
        "nominal_annual_returns", "annual_inflation_rates", "horizons_years",
        "article50_coefficients_2026", "lump_sum_gains_eur",
    }
    if (
        not isinstance(raw, dict)
        or set(raw) != keys
        or type(raw["schema_version"]) is not int
        or raw["schema_version"] != 1
        or type(raw["tax_year"]) is not int
        or raw["tax_year"] != 2026
        or raw["sale_date"] != "2026-12-23"
    ):
        raise ValueError("invalid 2026 scenario configuration")
    sale = date.fromisoformat(raw["sale_date"])
    grid = raw["income_grid"]
    if not isinstance(grid, dict) or set(grid) != {
        "start_eur", "stop_eur", "step_eur", "extra_eur"
    }:
        raise ValueError("invalid income grid")
    start, stop, step = (grid[k] for k in ("start_eur", "stop_eur", "step_eur"))
    if (
        any(type(v) is not int for v in (start, stop, step))
        or not 1 <= start <= stop <= 1_000_000
        or not 1 <= step <= stop
        or (stop - start) % step
        or (stop - start) // step > 2000
    ):
        raise ValueError("invalid or oversized income grid")
    extras = _integers(grid["extra_eur"], "extra_eur", minimum=start, maximum=stop)
    incomes = tuple(sorted(set(range(start, stop + 1, step)) | set(extras)))
    anchors = _integers(raw["summary_incomes_eur"], "summary incomes", minimum=1, maximum=stop)
    if not set(anchors) <= set(incomes):
        raise ValueError("summary incomes must be sampled by the grid")
    others = _integers(
        raw["other_taxable_income_eur"], "other income", minimum=0, maximum=1_000_000
    )
    gains = _integers(raw["aggregation_gains_eur"], "gains", minimum=1, maximum=1_000_000)
    if len(others) * len(gains) > 1000:
        raise ValueError("oversized aggregation grid")
    horizons = _integers(raw["horizons_years"], "horizons", minimum=1, maximum=30)
    raw_coefficients = raw["article50_coefficients_2026"]
    years = {str(sale.year - n) for n in horizons if n > 2}
    if not isinstance(raw_coefficients, dict) or set(raw_coefficients) != years:
        raise ValueError("Article 50 coefficients must cover exactly the required years")
    coefficients = {
        int(year): _decimal(v, "Article 50 coefficient", minimum=ONE, maximum=D("10"))
        for year, v in raw_coefficients.items()
    }
    principal = _decimal(
        raw["initial_principal_eur"], "principal", minimum=D("1"), maximum=D("1000000")
    )
    expenses = _decimal(
        raw["documented_general_expenses_eur"], "expenses", minimum=ZERO, maximum=D("100000")
    )
    returns = _rates(raw["nominal_annual_returns"], "returns")
    inflations = _rates(raw["annual_inflation_rates"], "inflations")
    lumps = _integers(raw["lump_sum_gains_eur"], "lump sums", minimum=1, maximum=1_000_000)
    if max(
        len(returns) * len(inflations) * len(horizons),
        len(lumps) * len(horizons) * len(inflations),
    ) > 4000:
        raise ValueError("oversized timing grid")
    return Config(
        sale, incomes, anchors, others, gains, expenses, _rates(raw["corporate_rates"], "IRC"),
        principal, returns, inflations, horizons, coefficients, lumps,
    )


@dataclass(frozen=True)
class PersonalCase:
    """Label an explicit tax treatment, without optimising taxpayer behaviour."""

    case_id: str
    kind: str
    acquired: date | None = None
    elect: bool = False
    article_40a: bool = False


def personal_cases(sale: date) -> tuple[PersonalCase, ...]:
    """The common gross-source comparison includes both elections and mandatory rules."""
    return (
        PersonalCase("wage_credit", "employment"),
        PersonalCase("wage_no_credit", "employment"),
        PersonalCase("dividend_separate", "dividend"),
        PersonalCase("dividend_aggregate_eligible", "dividend", elect=True, article_40a=True),
        PersonalCase("interest_separate", "interest"),
        PersonalCase("interest_aggregate", "interest", elect=True),
        PersonalCase("gain_364d", "securities_gain", sale - timedelta(days=364)),
        PersonalCase("gain_365d", "securities_gain", sale - timedelta(days=365)),
        PersonalCase("gain_2y_exact", "securities_gain", sale.replace(year=sale.year - 2)),
        PersonalCase("gain_3y", "securities_gain", sale.replace(year=sale.year - 3)),
        PersonalCase("gain_5y", "securities_gain", sale.replace(year=sale.year - 5)),
        PersonalCase("gain_8y", "securities_gain", sale.replace(year=sale.year - 8)),
    )


@dataclass(frozen=True)
class PersonalAmounts:
    taxable: Decimal
    irs: Decimal
    employee_ssc: Decimal
    employer_ssc: Decimal
    credit: Decimal
    aggregated: bool
    mandatory: bool


def _personal_amounts(config: Config, case: PersonalCase, amount: Decimal) -> PersonalAmounts:
    if case.kind == "employment":
        wage = employment_tax(
            amount,
            documented_general_expenses=config.expenses if case.case_id == "wage_credit" else ZERO,
        )
        return PersonalAmounts(
            wage.taxable_income, wage.irs, wage.employee_ssc, wage.employer_ssc,
            wage.general_expense_credit, True, False,
        )
    bill: CapitalTax
    if case.kind == "dividend":
        bill = dividend_tax(
            amount, elect_aggregation=case.elect, article_40a_eligible=case.article_40a,
        )
    elif case.kind == "interest":
        bill = interest_tax(amount, elect_aggregation=case.elect)
    elif case.kind == "securities_gain" and case.acquired is not None:
        bill = securities_gain_tax(
            amount, case.acquired, config.sale, qualifying=True, elect_aggregation=case.elect
        )
    else:
        raise ValueError(f"unknown personal case {case.case_id}")
    return PersonalAmounts(
        bill.taxable_amount, bill.tax, ZERO, ZERO, ZERO, bill.aggregated,
        bill.mandatory_aggregation,
    )


def personal_grid(config: Config) -> list[Row]:
    """Compare personal IRS on common gross/realised amounts; distinguish SSC."""
    rows: list[Row] = []
    for amount_int in config.incomes:
        amount = D(amount_int)
        for case in personal_cases(config.sale):
            bill = _personal_amounts(config, case, amount)
            next_bill = _personal_amounts(config, case, amount + ONE)
            rows.append({
                "amount_eur": amount,
                "case_id": case.case_id,
                "income_kind": case.kind,
                "holding_days": (config.sale - case.acquired).days if case.acquired else None,
                "taxable_amount_eur": bill.taxable,
                "irs_eur": bill.irs,
                "employee_ssc_eur": bill.employee_ssc,
                "employer_ssc_eur": bill.employer_ssc,
                "general_expense_credit_eur": bill.credit,
                "net_personal_income_eur": amount - bill.irs - bill.employee_ssc,
                "irs_effective_rate": bill.irs / amount,
                "personal_burden_rate": (bill.irs + bill.employee_ssc) / amount,
                "irs_increment_next_euro": next_bill.irs - bill.irs,
                "aggregated": bill.aggregated,
                "mandatory_aggregation": bill.mandatory,
            })
    return rows


def integrated_grid(config: Config) -> list[Row]:
    """Compare two stylised uses of equal employer cost/pre-IRC profit."""
    rows: list[Row] = []
    for resource_int in config.incomes:
        resource = D(resource_int)
        wage = employment_tax(
            resource / (ONE + EMPLOYER_RATE),
            documented_general_expenses=config.expenses,
        )
        rows.append({
            "resource_eur": resource, "case_id": "labour_cost",
            "corporate_rate": None, "gross_personal_income_eur": wage.gross_wage,
            "corporate_tax_eur": ZERO, "employer_ssc_eur": wage.employer_ssc,
            "employee_ssc_eur": wage.employee_ssc, "personal_irs_eur": wage.irs,
            "net_personal_income_eur": wage.net_wage,
            "integrated_burden_rate": (resource - wage.net_wage) / resource,
        })
        for rate in config.corporate_rates:
            for elect in (False, True):
                profit = distributed_profit_tax(
                    resource, corporate_rate=rate, elect_aggregation=elect
                )
                rows.append({
                    "resource_eur": resource,
                    "case_id": "distributed_profit_aggregate" if elect else "distributed_profit",
                    "corporate_rate": rate,
                    "gross_personal_income_eur": profit.shareholder.gross_income,
                    "corporate_tax_eur": profit.corporate_tax,
                    "employer_ssc_eur": ZERO, "employee_ssc_eur": ZERO,
                    "personal_irs_eur": profit.shareholder.tax,
                    "net_personal_income_eur": profit.net_dividend,
                    "integrated_burden_rate": profit.effective_rate,
                })
    return rows


def aggregation_grid(config: Config) -> list[Row]:
    """Incremental capital IRS when another *already taxable* base is held fixed."""
    rows: list[Row] = []
    cases = [c for c in personal_cases(config.sale) if c.case_id in (
        "gain_364d", "gain_365d", "gain_3y", "gain_8y"
    )]
    for other in config.other_incomes:
        for gain in config.aggregation_gains:
            for case in cases:
                assert case.acquired is not None
                for elect in (False, True):
                    result = securities_gain_tax(
                        D(gain), case.acquired, config.sale, qualifying=True,
                        other_taxable_income=D(other), elect_aggregation=elect,
                    )
                    rows.append({
                        "other_taxable_income_eur": D(other), "net_gain_eur": D(gain),
                        "case_id": case.case_id, "holding_days": (config.sale - case.acquired).days,
                        "elect_aggregation": elect, "aggregated": result.aggregated,
                        "mandatory_aggregation": result.mandatory_aggregation,
                        "taxable_amount_eur": result.taxable_amount,
                        "incremental_irs_eur": result.tax,
                        "effective_gain_irs_rate": result.effective_rate,
                    })
    return rows


def annually_taxed(principal: Decimal, annual_return: Decimal, years: int) -> tuple[
    Decimal, Decimal
]:
    """Constant-rate annual realisation benchmark; cash withdrawals pay tax."""
    wealth = principal
    tax_cash = ZERO
    for _ in range(years):
        gain = wealth * annual_return
        tax = max(ZERO, gain) * CAPITAL_RATE
        tax_cash += tax
        wealth += gain - tax
    return wealth, tax_cash


def timing_grid(config: Config) -> list[Row]:
    """Isolate deferral, holding relief, legal basis correction and purchasing power.

    Annual and deferred flat cases are counterfactual constant-rate benchmarks.
    All returns and inflation rates are hypothetical, not historical estimates.
    """
    rows: list[Row] = []
    for n in config.horizons:
        acquired = config.sale.replace(year=config.sale.year - n)
        coefficient = config.coefficients[acquired.year] if n > 2 else ONE
        for r in config.returns:
            gross_terminal = config.principal * (ONE + r) ** n
            nominal_gain = gross_terminal - config.principal
            annual_net, annual_tax = annually_taxed(config.principal, r, n)
            flat_tax = nominal_gain * CAPITAL_RATE
            relieved = securities_gain_tax(
                nominal_gain, acquired, config.sale, qualifying=True
            )
            indexed_gain = gross_terminal - config.principal * coefficient
            indexed = securities_gain_tax(
                indexed_gain, acquired, config.sale, qualifying=True
            )
            for inflation in config.inflations:
                deflator = (ONE + inflation) ** n
                gross_real_gain = gross_terminal / deflator - config.principal
                for case, basis, taxable, paid, net in (
                    ("annual_flat", None, None, annual_tax, annual_net),
                    ("deferred_flat", ONE, nominal_gain, flat_tax, gross_terminal - flat_tax),
                    ("deferred_relief_nominal_basis", ONE, relieved.taxable_amount,
                     relieved.tax, gross_terminal - relieved.tax),
                    ("deferred_relief_article50_2026", coefficient, indexed.taxable_amount,
                     indexed.tax, gross_terminal - indexed.tax),
                ):
                    real_net = net / deflator
                    real_cost = (gross_terminal - net) / deflator
                    rows.append({
                        "years": n, "annual_nominal_return": r, "annual_inflation": inflation,
                        "case_id": case, "principal_at_start_eur": config.principal,
                        "gross_terminal_eur": gross_terminal,
                        "gross_nominal_gain_eur": nominal_gain,
                        "basis_coefficient": basis, "taxable_terminal_gain_eur": taxable,
                        "nominal_tax_cash_sum_eur": paid, "net_terminal_eur": net,
                        "gross_real_gain_start_eur": gross_real_gain,
                        "net_real_gain_start_eur": real_net - config.principal,
                        "annualised_real_net_return": (real_net / config.principal) ** (ONE / D(n))
                        - ONE,
                        "real_terminal_wealth_cost_eur": real_cost,
                        "cost_share_of_positive_real_gain":
                        real_cost / gross_real_gain if gross_real_gain > ZERO else None,
                    })
    return rows


def lump_grid(config: Config) -> list[Row]:
    """Cash-flow illustration: equal nominal totals, distinct payment dates.

    Deflate annual end-of-year wage flows and the final realised gain to
    time-zero purchasing power, not a financial opportunity-cost discount.
    The gain is a stipulated net gain before relief; principal is not income.
    """
    rows: list[Row] = []
    for total_int in config.lumps:
        total = D(total_int)
        for n in config.horizons:
            acquired = config.sale.replace(year=config.sale.year - n)
            wage = employment_tax(total / D(n), documented_general_expenses=config.expenses)
            gain = securities_gain_tax(total, acquired, config.sale, qualifying=True)
            for inflation in config.inflations:
                annuity = sum((ONE / (ONE + inflation) ** i for i in range(1, n + 1)), ZERO)
                final_factor = ONE / (ONE + inflation) ** n
                for case, tax, contributions, gross_pv, net_pv in (
                    ("equal_annual_wages", wage.irs * D(n), wage.employee_ssc * D(n),
                     wage.gross_wage * annuity, wage.net_wage * annuity),
                    ("single_terminal_gain", gain.tax, ZERO,
                     total * final_factor, (total - gain.tax) * final_factor),
                ):
                    rows.append({
                        "nominal_total_income_eur": total, "years": n,
                        "annual_inflation": inflation, "case_id": case,
                        "nominal_total_irs_eur": tax,
                        "nominal_total_employee_ssc_eur": contributions,
                        "nominal_total_net_eur": total - tax - contributions,
                        "gross_cashflows_start_purchasing_power_eur": gross_pv,
                        "net_cashflows_start_purchasing_power_eur": net_pv,
                        "level_annual_nominal_net_equivalent_eur": net_pv / annuity,
                    })
    return rows


def _decimal_cell(value: Decimal) -> str:
    """Round only serialised results, to a common 12 decimal-place precision."""
    return format(value.quantize(D("0.000000000001")), "f")


def _serialise(value: Scalar) -> str | int | bool | None:
    return _decimal_cell(value) if isinstance(value, Decimal) else value


def write_csv(path: Path, rows: Sequence[Row]) -> None:
    """Write a consistent schema, ordering and portable LF line endings."""
    if not rows:
        raise ValueError("empty result table")
    keys = list(rows[0])
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=keys, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            if list(row) != keys:
                raise ValueError("inconsistent table schema")
            writer.writerow({key: _serialise(v) for key, v in row.items()})


def write_summary(path: Path, config: Config, tables: dict[str, list[Row]]) -> None:
    """Record sampled crossings and selected scenarios, not continuous estimates."""
    personal = tables["personal_tax.csv"]
    wages = {
        row["amount_eur"]: row for row in personal if row["case_id"] == "wage_credit"
    }
    crossings: dict[str, dict[str, Scalar] | None] = {}
    for case_id in ("dividend_separate", "gain_365d", "gain_3y", "gain_5y", "gain_8y"):
        previous: Scalar = None
        match: dict[str, Scalar] | None = None
        for row in personal:
            if row["case_id"] != case_id:
                continue
            amount = row["amount_eur"]
            wage_rate = wages[amount]["irs_effective_rate"]
            capital_rate = row["irs_effective_rate"]
            assert isinstance(wage_rate, Decimal) and isinstance(capital_rate, Decimal)
            if wage_rate > capital_rate:
                match = {
                    "previous_sample_eur": previous,
                    "first_sample_wage_irs_higher_eur": amount,
                }
                break
            previous = amount
        crossings[case_id] = match
    summary = {
        "schema_version": 1,
        "data_kind": "deterministic_stylised_statutory_scenarios",
        "tax_year": config.sale.year,
        "tax_reference_date": config.sale.isoformat(),
        "rate_units": "fraction_of_explicit_denominator",
        "row_counts": {name: len(rows) for name, rows in tables.items()},
        "wage_irs_crossing_grid_brackets": {
            name: {k: _serialise(v) for k, v in row.items()} if row else None
            for name, row in crossings.items()
        },
        "personal_selected": [
            {k: _serialise(v) for k, v in row.items()} for row in personal
            if row["amount_eur"] in config.summary_incomes
        ],
    }
    path.write_text(
        json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )


def run(config: Config, output_dir: Path, *, render_figures: bool = True) -> None:
    """Generate all declared outputs with fixed Decimal precision."""
    if render_figures and config != load_config(Path(__file__).with_name("config.json")):
        raise ValueError("publication figures require the declared config; use --tables-only")
    output_dir.mkdir(parents=True, exist_ok=True)
    if any(output_dir.iterdir()):
        raise ValueError("output directory must be empty")
    with localcontext() as context:
        context.prec = 50
        tables = {
            "personal_tax.csv": personal_grid(config),
            "integrated_burden.csv": integrated_grid(config),
            "aggregation_sensitivity.csv": aggregation_grid(config),
            "timing_inflation.csv": timing_grid(config),
            "lump_vs_annual.csv": lump_grid(config),
        }
        for name, rows in tables.items():
            write_csv(output_dir / name, rows)
        write_summary(output_dir / "summary.json", config, tables)
    if render_figures:
        from figures import export_figures

        export_figures(output_dir)


def main() -> None:
    """Standard Medium Research Lab runner entrypoint; no seed needed."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--tables-only", action="store_true",
                        help="Generate tables without optional publication figures")
    args = parser.parse_args()
    run(load_config(args.config), args.output_dir, render_figures=not args.tables_only)


if __name__ == "__main__":
    main()
