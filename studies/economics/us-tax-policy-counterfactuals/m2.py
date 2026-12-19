"""Simulate bounded tax reversals with quarterly responses and fiscal closures."""

import argparse
import json
import math
import runpy
from dataclasses import asdict, dataclass, fields
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
BASE = runpy.run_path(str(HERE / "prepare_baseline.py"))
M0 = runpy.run_path(str(HERE / "m0.py"))
M1 = runpy.run_path(str(HERE / "m1_responses.py"))
YEARS = range(1980, 2026)
OUTCOMES = ("GDPC1", "GPDIC1", "PCECC96", "PAYEMS")
ZERO = Decimal(0)
ONE = Decimal(1)
TOLERANCE = Decimal("1e-18")
QuarterData = dict[str, list[Decimal]]
Curves = dict[str, list[float]]


@dataclass(frozen=True)
class Closure:
    """Conditional parameters; rates and log gaps use fractional units."""

    response_scale: float = 1.0
    tail_quarters: int = 8
    timing_quarters: int = 4
    receipt_elasticity: float = 1.0
    spending_sensitivity: float = 0.05
    debt_rate_slope: float = 0.0
    monetary_rate_slope: float = 0.0
    rate_adjustment: float = 0.25
    demand_rate_slope: float = 0.0
    investment_rate_slope: float = 0.0
    consumption_rate_slope: float = 0.0
    employment_demand_slope: float = 0.5
    capital_retention: float = 0.92
    investment_capital_ratio: float = 0.08
    capital_output_slope: float = 0.33
    price_retention: float = 0.5
    price_output_slope: float = 0.0

    def __post_init__(self) -> None:
        """Reject invalid or explosive state retention and nonfinite parameters."""
        if any(not math.isfinite(getattr(self, f.name)) for f in fields(self)):
            raise ValueError("Nonfinite closure parameter")
        if any(getattr(self, f.name) < 0 for f in fields(self)):
            raise ValueError("Negative closure parameter")
        if self.timing_quarters not in (1, 4):
            raise ValueError("Invalid impulse timing")
        if not isinstance(self.tail_quarters, int) or self.tail_quarters > 80:
            raise ValueError("Invalid tail length")
        if (
            not 0 < self.rate_adjustment <= 1
            or not 0 <= self.capital_retention < 1
            or not 0 <= self.price_retention < 1
        ):
            raise ValueError("Invalid state adjustment")


CLOSURES = {
    "mechanical": Closure(response_scale=0, receipt_elasticity=0, spending_sensitivity=0),
    "tax-stabilizers": Closure(),
    "frontloaded-stress": Closure(timing_quarters=1),
    # Additional debt-dependent financing channel beyond the tax-only response.
    "debt-rate": Closure(
        debt_rate_slope=0.02,
        demand_rate_slope=0.5,
        investment_rate_slope=2.0,
        consumption_rate_slope=0.25,
    ),
    "responsive": Closure(
        debt_rate_slope=0.02,
        monetary_rate_slope=0.25,
        demand_rate_slope=0.5,
        investment_rate_slope=2.0,
        consumption_rate_slope=0.25,
        price_output_slope=0.1,
    ),
}


def dec(value: float) -> Decimal:
    """Preserve a finite decimal representation of computed macro ratios."""
    if not math.isfinite(value):
        raise ValueError("Nonfinite macro state")
    return Decimal(str(value))


def macro_years(root: Path) -> dict[int, QuarterData]:
    """Recover all four quarters of each fiscal year's observed macro flows."""
    series = {s: BASE["read_series"](root / f"raw/fred/{s}.csv", s) for s in OUTCOMES}
    result = {}
    for year in YEARS:
        days = [date(year - 1, 10, 1), *(date(year, m, 1) for m in (1, 4, 7))]
        values: QuarterData = {}
        for name, data in series.items():
            quarters: list[Decimal] = []
            for day in days:
                value = (
                    BASE["complete_mean"]([data.get(d) for d in BASE["quarter_months"](day)])
                    if name == "PAYEMS"
                    else data.get(day)
                )
                if value is None or value <= 0:
                    raise ValueError(f"Incomplete {name} for FY{year}")
                quarters.append(value)
            values[name] = quarters
        result[year] = values
    return result


def calibrate(report: dict[str, Any], specification: str = "baseline") -> Curves:
    """Use one M1 specification for each outcome, preserving the horizon ordering."""
    curves: Curves = {}
    for outcome in OUTCOMES:
        rows = [
            row
            for row in report["local_projections"]
            if row["series"] == outcome and row["specification"] == specification
        ]
        if [row["horizon"] for row in rows] != list(range(13)):
            raise ValueError(f"Incomplete M1 curve for {outcome}")
        curve = [float(row["effect"]) for row in rows]
        if not all(math.isfinite(x) for x in curve):
            raise ValueError(f"Nonfinite M1 curve for {outcome}")
        curves[outcome] = curve
    return curves


def extend(curve: list[float], tail: int) -> list[float]:
    """Fade the last estimated response linearly to zero after the measured horizon."""
    if len(curve) != 13 or tail < 0 or not all(math.isfinite(x) for x in curve):
        raise ValueError("Invalid response curve")
    return curve + [curve[-1] * (1 - j / tail) for j in range(1, tail + 1)]


def legal_paths() -> dict[str, dict[int, Decimal]]:
    """Construct only the approved score windows, including their disjoint union."""
    paths: dict[str, dict[int, Decimal]] = M0["scores"](HERE)
    a, b = paths["erta-1981"], paths["atra-rates"]
    if a.keys() & b.keys():
        raise ValueError("Overlapping score years")
    paths["joint-restricted"] = a | b
    return paths


def tax_impulses(
    history: list[dict[str, Any]], scores: dict[int, Decimal], timing_quarters: int = 4
) -> list[float]:
    """Bridge annual receipt levels to changes in an equivalent liability share.

    Spread the change in the equivalent liability share over the fiscal year,
    or allocate it to the opening quarter for a timing stress case. The score
    window's exit creates an opposite impulse. Annual cash scores are unchanged.
    This bridge does not reconstruct the laws' actual implementation dates.
    """
    if timing_quarters not in (1, 4):
        raise ValueError("Invalid impulse timing")
    if not scores.keys() <= set(YEARS[1:]) or any(not q.is_finite() for q in scores.values()):
        raise ValueError("Invalid score path")
    previous = ZERO
    result = []
    for row in history:
        share = -100 * scores.get(row["fiscal_year"], ZERO) / row["nominal_gdp_usd_bn"]
        change = float(share - previous) / timing_quarters
        result.extend([change] * timing_quarters + [0.0] * (4 - timing_quarters))
        previous = share
    return result


def response_gaps(impulses: list[float], curves: Curves, closure: Closure) -> Curves:
    """Convolve the quarterly impulse sequence with the finite log-response kernels."""
    result = {}
    for outcome in OUTCOMES:
        weights = extend(curves[outcome], closure.tail_quarters)
        result[outcome] = [
            closure.response_scale
            * math.fsum(weights[h] * impulses[t - h] for h in range(min(t + 1, len(weights))))
            / 100
            for t in range(len(impulses))
        ]
    return result


def fiscal_scale(observed: list[Decimal], gaps: list[float], extra: float) -> Decimal:
    """Weight quarterly log deviations by the corresponding observed SAAR values."""
    if len(observed) != 4 or len(gaps) != 4 or any(v <= ZERO for v in observed):
        raise ValueError("Invalid quarterly macro observations")
    return sum(
        (v * dec(math.exp(g + extra)) for v, g in zip(observed, gaps, strict=True)), ZERO
    ) / sum(observed, ZERO)


def simulate(
    history: list[dict[str, Any]],
    macro: dict[int, QuarterData],
    scores: dict[int, Decimal],
    curves: Curves,
    closure: Closure,
    support: tuple[float, float] | None = None,
) -> list[dict[str, Any]]:
    """Evolve fiscal stocks, tax bases, rates and incremental capital recursively."""
    # M0 independently verifies the historical fiscal identity and score years.
    reference = M0["simulate"](history, scores)
    if set(macro) != set(YEARS):
        raise ValueError("Invalid macro history")
    impulses = tax_impulses(history, scores, closure.timing_quarters)
    if support is not None and not support[0] < 0 < support[1]:
        raise ValueError("Invalid empirical shock support")
    outside_total = 0
    gaps = response_gaps(impulses, curves, closure)
    opening = counter = history[0]["debt_held_public_usd_bn"]
    last_gdp = last_counter_gdp = history[0]["nominal_gdp_usd_bn"]
    rate_gap = capital_gap = price_gap = last_real_gap = 0.0
    direct_total = base_total = spending_total = interest_total = ZERO
    output_total = investment_total = ZERO
    result = []
    for i, row in enumerate(history):
        year = row["fiscal_year"]
        nominal = row["nominal_gdp_usd_bn"]
        receipts = row["receipts_usd_bn"]
        primary = row["primary_outlays_usd_bn"]
        interest = row["net_interest_usd_bn"]
        debt = row["debt_held_public_usd_bn"]
        gain = -scores.get(year, ZERO)
        rate = None
        cf_rate = None
        # The beginning-of-year effective financing rate uses only earlier states.
        if i:
            rate = interest / opening
            target = (
                closure.debt_rate_slope * float(counter / last_counter_gdp - opening / last_gdp)
                + closure.monetary_rate_slope * last_real_gap
            )
            rate_gap += closure.rate_adjustment * (target - rate_gap)
            cf_rate = rate + dec(rate_gap)
            if not ZERO <= cf_rate <= Decimal("0.25"):
                raise ValueError(f"Financing rate outside scenario domain in FY{year}")

        # GDP's M1 response already includes the historical investment response.
        # The extra capital state tracks only additional rate-induced investment.
        extra_investment = -closure.investment_rate_slope * rate_gap
        extra_output = -closure.demand_rate_slope * rate_gap + (
            closure.capital_output_slope * capital_gap
        )
        additions = {
            "GDPC1": extra_output,
            "GPDIC1": extra_investment,
            "PCECC96": -closure.consumption_rate_slope * rate_gap,
            "PAYEMS": closure.employment_demand_slope * extra_output,
        }
        baseline = {s: sum(macro[year][s], ZERO) / 4 for s in OUTCOMES}
        scale = {
            s: fiscal_scale(macro[year][s], gaps[s][4 * i : 4 * i + 4], additions[s])
            for s in OUTCOMES
        }
        real_gap = math.log(float(scale["GDPC1"]))
        last_price_gap = price_gap
        price_gap = closure.price_retention * price_gap + closure.price_output_slope * real_gap
        prices = dec(math.exp(price_gap))
        nominal_scale = prices * scale["GDPC1"]
        cf_gdp = nominal * nominal_scale
        cf_receipts = (receipts + gain) * dec(float(nominal_scale) ** closure.receipt_elasticity)
        cf_primary = prices * (
            primary - dec(closure.spending_sensitivity) * nominal * (scale["GDPC1"] - ONE)
        )
        cf_interest = interest
        if i:
            residual = row["stock_flow_residual_usd_bn"]
            # Use observed interest exactly at baseline; accrue only on opening debt.
            cf_interest = interest - rate * (opening - counter) + dec(rate_gap) * counter
            counter += cf_interest + cf_primary - cf_receipts + residual
            direct_total += gain
            base_total += cf_receipts - receipts - gain
            spending_total += primary - cf_primary
            interest_total += interest - cf_interest
        if min(counter, cf_gdp, cf_receipts, cf_primary) <= ZERO:
            raise ValueError(f"Nonpositive fiscal state in FY{year}")
        avoided = debt - counter
        if abs(avoided - direct_total - base_total - spending_total - interest_total) > TOLERANCE:
            raise ValueError(f"Debt decomposition failed in FY{year}")

        # SAAR means are annual flows in chained dollars, or average payroll jobs.
        cf_macro = {s: baseline[s] * scale[s] for s in OUTCOMES}
        output_total += cf_macro["GDPC1"] - baseline["GDPC1"]
        investment_total += cf_macro["GPDIC1"] - baseline["GPDIC1"]
        capital_gap = (
            closure.capital_retention * capital_gap
            + closure.investment_capital_ratio * extra_investment
        )
        year_impulses = impulses[4 * i : 4 * i + 4]
        outside = (
            sum(not support[0] <= impulse <= support[1] for impulse in year_impulses)
            if support is not None
            else None
        )
        outside_total += outside or 0
        result.append(
            {
                "fiscal_year": year,
                "observed_debt_usd_bn": debt,
                "counterfactual_debt_usd_bn": counter,
                "debt_avoided_usd_bn": avoided,
                "observed_debt_gdp_pct": 100 * debt / nominal,
                "counterfactual_debt_gdp_pct": 100 * counter / cf_gdp,
                "m0_debt_avoided_usd_bn": reference[i]["debt_avoided_usd_bn"],
                "observed_nominal_gdp_usd_bn": nominal,
                "counterfactual_nominal_gdp_usd_bn": cf_gdp,
                "score_gain_usd_bn": gain,
                **{f"tax_impulse_q{j + 1}_pct_gdp": v for j, v in enumerate(year_impulses)},
                "outside_shock_support_quarters": outside,
                "cumulative_outside_shock_support_quarters": outside_total
                if support is not None
                else None,
                "observed_receipts_usd_bn": receipts,
                "counterfactual_receipts_usd_bn": cf_receipts,
                "observed_primary_usd_bn": primary,
                "counterfactual_primary_usd_bn": cf_primary,
                "observed_interest_usd_bn": interest,
                "counterfactual_interest_usd_bn": cf_interest,
                "stock_flow_residual_usd_bn": row["stock_flow_residual_usd_bn"],
                "observed_effective_rate": rate,
                "counterfactual_effective_rate": cf_rate,
                "cumulative_direct_usd_bn": direct_total,
                "cumulative_tax_base_usd_bn": base_total,
                "cumulative_primary_saved_usd_bn": spending_total,
                "cumulative_interest_saved_usd_bn": interest_total,
                "observed_real_gdp_chained_bn": baseline["GDPC1"],
                "counterfactual_real_gdp_chained_bn": cf_macro["GDPC1"],
                "observed_real_investment_chained_bn": baseline["GPDIC1"],
                "counterfactual_real_investment_chained_bn": cf_macro["GPDIC1"],
                "observed_real_consumption_chained_bn": baseline["PCECC96"],
                "counterfactual_real_consumption_chained_bn": cf_macro["PCECC96"],
                "observed_payroll_thousands": baseline["PAYEMS"],
                "counterfactual_payroll_thousands": cf_macro["PAYEMS"],
                "cumulative_real_gdp_diff_chained_bn": output_total,
                "cumulative_real_investment_diff_chained_bn": investment_total,
                "price_log_gap": price_gap,
                "inflation_gap_log_pp": 100 * (price_gap - last_price_gap),
                "incremental_capital_log_gap": capital_gap,
            }
        )
        opening, last_gdp, last_counter_gdp, last_real_gap = debt, nominal, cf_gdp, real_gap
    return result


def run(workspace: Path, destination: Path) -> None:
    """Execute every restricted scenario and retain pin, calibration and output hashes."""
    root, contract = BASE["verified_inputs"](workspace)
    history = BASE["omb_history"](root / "raw/omb/hist_fy2027.zip")
    macro = macro_years(root)
    report = M1["evaluate"](M1["macro"](workspace), M1["read_table"](M1["TABLE"]))
    curves = calibrate(report)
    support = (report["shock_min"], report["shock_max"])
    destination.mkdir(parents=True, exist_ok=True)
    outputs = {}
    summary = []
    for name, scores in legal_paths().items():
        for label, closure in CLOSURES.items():
            rows = simulate(history, macro, scores, curves, closure, support)
            if name == "control":
                for row in rows:
                    if any(
                        row[key] != row[key.replace("observed_", "counterfactual_", 1)]
                        for key in row
                        if key.startswith("observed_")
                    ):
                        raise ValueError(f"Failed control for {label}")
            if label == "mechanical" and any(
                abs(r["debt_avoided_usd_bn"] - r["m0_debt_avoided_usd_bn"]) > TOLERANCE
                for r in rows
            ):
                raise ValueError(f"Failed M0 alignment for {name}")
            path = destination / f"{name}--{label}.csv"
            BASE["write_csv"](path, rows)
            outputs[path.name] = M0["digest"](path)
            summary.append({"scenario": name, "closure": label, **rows[-1]})
    BASE["write_csv"](destination / "summary.csv", summary)
    outputs["summary.csv"] = M0["digest"](destination / "summary.csv")
    inputs = [
        "baseline-inputs.json",
        "prepare_baseline.py",
        "m0.py",
        "m1_benchmark.py",
        "m1_responses.py",
        "m2.py",
        "legislative-scores-ota.csv",
        "legislative-scores-jct.csv",
        "narrative-tax-table1.csv",
    ]
    receipt = {
        "data_commit": contract["commit"],
        "inputs": {f: M0["digest"](HERE / f) for f in inputs},
        "m1_specification": "baseline",
        "empirical_shock_support_pct_gdp": support,
        "m1_curves": curves,
        "closures": {k: asdict(v) for k, v in CLOSURES.items()},
        "outputs": outputs,
    }
    (destination / "receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    run(args.workspace, args.destination)
