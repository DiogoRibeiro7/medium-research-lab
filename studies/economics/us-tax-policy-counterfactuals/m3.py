"""Separate deterministic scenario sensitivity from joint block-bootstrap uncertainty."""

import argparse
import json
import math
import random
import runpy
from dataclasses import asdict, dataclass, replace
from decimal import Decimal
from itertools import product
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
M2 = runpy.run_path(str(HERE / "m2.py"))
M1 = M2["M1"]
BASE = M2["BASE"]
M0 = M2["M0"]
YEARS = M2["YEARS"]
OUTCOMES = M2["OUTCOMES"]
SCENARIOS = ("erta-1981", "atra-rates", "joint-restricted")
CLOSURES = ("tax-stabilizers", "debt-rate", "responsive")
SPECIFICATIONS = (
    "baseline",
    "lags8",
    "endogenous_control",
    "omit_largest",
    "omit_crisis_origins",
    "1950_1980",
    "1981_2007",
)
SEED = 20261220
BLOCKS = (8, 16, 24)
DRAWS = 400
METRICS = (
    "debt_avoided_usd_bn",
    "counterfactual_debt_gdp_pct",
    "cumulative_direct_usd_bn",
    "cumulative_tax_base_usd_bn",
    "cumulative_primary_saved_usd_bn",
    "cumulative_interest_saved_usd_bn",
    "cumulative_real_gdp_diff_chained_bn",
    "cumulative_real_investment_diff_chained_bn",
    "min_real_gdp_diff_pct",
    "max_real_gdp_diff_pct",
    "min_real_investment_diff_pct",
    "cumulative_outside_shock_support_quarters",
)
Vector = list[float]
Curves = dict[str, Vector]
Row = dict[str, Any]


@dataclass(frozen=True)
class Design:
    """One outcome's stacked LP origin rows, with all thirteen dependent vectors."""

    shock: Vector
    controls: list[Vector]
    responses: list[Vector]


def designs(data: dict[str, Vector], table: list[Vector]) -> dict[str, Design]:
    """Build the same 220 common origins as M1 before resampling."""
    shock = [100 * (r[2] + r[3]) / g for r, g in zip(table, data["GDP"], strict=True)]
    times = list(range(12, len(shock) - 12))
    result = {}
    for series in OUTCOMES:
        y = [100 * math.log(v) for v in data[series]]
        controls = [[1.0] * len(times)]
        controls += [[shock[t - j] for t in times] for j in range(1, 5)]
        controls += [[y[t - j] - y[t - j - 1] for t in times] for j in range(1, 5)]
        result[series] = Design(
            [shock[t] for t in times],
            controls,
            [[y[t + h] - y[t - 1] for t in times] for h in range(13)],
        )
    return result


def block_indices(n: int, length: int, rng: random.Random) -> list[int]:
    """Sample circular contiguous origin blocks, truncating only the last block."""
    if not 1 <= length <= n:
        raise ValueError("Invalid block length")
    draws: list[int] = []
    while len(draws) < n:
        start = rng.randrange(n)
        draws.extend((start + j) % n for j in range(length))
    return draws[:n]


def fit(design: Design, indices: list[int]) -> Vector:
    """Refit OLS for all horizons through a shared FWL shock residual."""

    def sample(v: Vector) -> Vector:
        return [v[i] for i in indices]

    shock = sample(design.shock)
    if len(indices) <= len(design.controls) + 1:
        raise ValueError("Insufficient sampled origins")
    basis: list[Vector] = []
    for c in design.controls:
        column = sample(c)
        r = M1["residual"](column, basis)
        norm = math.sqrt(M1["dot"](r, r))
        if norm <= 1e-10 * max(1.0, math.sqrt(M1["dot"](column, column))):
            raise ValueError("Rank deficient resampled controls")
        basis.append([x / norm for x in r])
    s = M1["residual"](shock, basis)
    variation = M1["dot"](s, s)
    if variation <= 1e-20 * max(1.0, M1["dot"](shock, shock)):
        raise ValueError("No independent resampled shock variation")
    # Residualized shock is orthogonal to controls, so dot(s,y) suffices.
    result = [M1["dot"](s, sample(y)) / variation for y in design.responses]
    if not all(math.isfinite(x) for x in result):
        raise ValueError("Nonfinite resampled response")
    return result


def refit(design: dict[str, Design], indices: list[int]) -> Curves:
    """Use exactly the same origin sample in every equation."""
    return {s: fit(d, indices) for s, d in design.items()}


def percentile(values: Vector, p: float) -> float:
    """Linear interpolation between adjacent order statistics."""
    if not values or not 0 <= p <= 1 or not all(math.isfinite(v) for v in values):
        raise ValueError("Invalid quantile input")
    ordered = sorted(values)
    i = p * (len(ordered) - 1)
    lo, hi = math.floor(i), math.ceil(i)
    return ordered[lo] + (i - lo) * (ordered[hi] - ordered[lo])


def extend_score(
    path: dict[int, Decimal],
    gdp: dict[int, Decimal],
    scale: Decimal,
    tail: int | None,
) -> dict[int, Decimal]:
    """Hypothetical continuation of the last scored GDP share, with explicit taper."""
    if not path or not scale.is_finite() or scale <= 0 or (tail is not None and tail < 0):
        raise ValueError("Invalid score-path sensitivity")
    last = max(path)
    share = path[last] / gdp[last]
    result = {year: q * scale for year, q in path.items()}
    for year in range(last + 1, YEARS.stop):
        elapsed = year - last
        if tail is not None and elapsed > tail:
            break
        weight = Decimal(1) if tail is None else Decimal(1) - Decimal(elapsed) / Decimal(tail + 1)
        result[year] = share * gdp[year] * scale * weight
    return result


def score_path(
    paths: dict[str, dict[int, Decimal]],
    scenario: str,
    gdp: dict[int, Decimal],
    scale: Decimal,
    tail: int | None,
) -> dict[int, Decimal]:
    """Extend individually before combining; reject overlapping hypothetical scores."""
    if scenario != "joint-restricted":
        return extend_score(paths[scenario], gdp, scale, tail)
    a = extend_score(paths["erta-1981"], gdp, scale, tail)
    b = extend_score(paths["atra-rates"], gdp, scale, tail)
    if a.keys() & b.keys():
        raise ValueError("Overlapping hypothetical score tails")
    return a | b


@dataclass(frozen=True)
class Case:
    """Metadata for a deterministic conditional scenario, not a random draw."""

    family: str
    label: str
    closure_name: str
    closure: Any
    specification: str = "baseline"
    scale: Decimal = Decimal(1)
    tail: int | None = 0


def cases(name: str) -> list[Case]:
    """Declare one-factor checks and a fixed-factorial corner grid."""
    c = M2["CLOSURES"][name]
    result = [Case("reference", "reference", name, c)]
    result += [Case("specification", s, name, c, s) for s in SPECIFICATIONS[1:]]
    result += [
        Case("score_size", f"scale-{s}", name, c, scale=Decimal(s)) for s in ("0.75", "1.25")
    ]
    result += [Case("score_persistence", f"tail-{t}", name, c, tail=t) for t in (4, 8, None)]
    options: dict[str, list[float | int]] = {
        "response_scale": [0.5, 1.5],
        "tail_quarters": [0, 16, 40],
        "timing_quarters": [1],
        "receipt_elasticity": [0.5, 1.5],
        "spending_sensitivity": [0, 0.1],
    }
    if name != "tax-stabilizers":
        options.update(
            {
                "debt_rate_slope": [0.01, 0.03],
                "rate_adjustment": [0.1, 0.5],
                "investment_rate_slope": [0, 4],
                "capital_output_slope": [0, 0.5],
                "demand_rate_slope": [0, 1],
                "capital_retention": [0.8, 0.97],
            }
        )
    if name == "responsive":
        options.update({"monetary_rate_slope": [0, 0.5], "price_output_slope": [0, 0.25]})
    for param, values in options.items():
        for v in values:
            family = "timing" if param == "timing_quarters" else "closure_parameter"
            result.append(Case(family, f"{param}-{v}", name, replace(c, **{param: v})))
    slopes = (0,) if name == "tax-stabilizers" else (0.01, 0.03)
    for scale, tail, resp, eta, kernel_tail, slope in product(
        ("0.75", "1.25"),
        (0, 8),
        (0.5, 1.5),
        (0.5, 1.5),
        (0, 16),
        slopes,
    ):
        label = f"s{scale}-p{tail}-r{resp}-e{eta}-t{kernel_tail}-d{slope}"
        result.append(
            Case(
                "combined_corners",
                label,
                name,
                replace(
                    c,
                    response_scale=resp,
                    receipt_elasticity=eta,
                    tail_quarters=kernel_tail,
                    debt_rate_slope=slope,
                ),
                scale=Decimal(scale),
                tail=tail,
            )
        )
    return result


def measure(rows: list[Row]) -> Row:
    """Reduce a complete path to terminal, cumulative and peak diagnostics."""
    last = rows[-1]
    result = {k: last[k] for k in METRICS if k in last}
    for series in ("real_gdp", "real_investment"):
        gaps = [
            100
            * (
                float(r[f"counterfactual_{series}_chained_bn"] / r[f"observed_{series}_chained_bn"])
                - 1
            )
            for r in rows
        ]
        result[f"min_{series}_diff_pct"] = min(gaps)
        if series == "real_gdp":
            result[f"max_{series}_diff_pct"] = max(gaps)
    return result


def attempt(
    meta: Row,
    history: list[Row],
    macro: dict[int, Any],
    path: dict[int, Decimal],
    curves: Curves,
    closure: Any,
    support: tuple[float, float],
) -> Row:
    """Record all conditional simulation failures without filling missing endpoints."""
    try:
        metrics = measure(M2["simulate"](history, macro, path, curves, closure, support))
    except (ValueError, ArithmeticError) as error:
        return {**meta, "status": "failed", "error": str(error), **dict.fromkeys(METRICS)}
    return {**meta, "status": "ok", "error": "", **{k: metrics[k] for k in METRICS}}


def deterministic(
    history: list[Row],
    macro: dict[int, Any],
    paths: dict[str, Any],
    report: Row,
    support: tuple[float, float],
) -> list[Row]:
    """Run all declared cases, with full parameters attached to each row."""
    gdp = {r["fiscal_year"]: r["nominal_gdp_usd_bn"] for r in history}
    curves = {s: M2["calibrate"](report, s) for s in SPECIFICATIONS}
    rows = []
    for scenario, name in product(SCENARIOS, CLOSURES):
        for case in cases(name):
            meta = {
                "scenario": scenario,
                "closure": name,
                "family": case.family,
                "case": case.label,
                "specification": case.specification,
                "score_scale": str(case.scale),
                "score_tail_years": "through-2025" if case.tail is None else str(case.tail),
                **asdict(case.closure),
            }
            try:
                path = score_path(paths, scenario, gdp, case.scale, case.tail)
            except ValueError as error:
                rows.append(
                    {**meta, "status": "excluded", "error": str(error), **dict.fromkeys(METRICS)}
                )
                continue
            rows.append(
                attempt(
                    meta, history, macro, path, curves[case.specification], case.closure, support
                )
            )
    return rows


def envelope(rows: list[Row]) -> list[Row]:
    """Min/max across the finite scenario grid, retaining failures and extrema IDs."""
    result = []
    for scenario, name in product(SCENARIOS, CLOSURES):
        source = [r for r in rows if r["scenario"] == scenario and r["closure"] == name]
        for family in ["all", *sorted({r["family"] for r in source})]:
            group = [r for r in source if family == "all" or r["family"] == family]
            for scope in ("all_successes", "within_individual_support"):
                valid = [
                    r
                    for r in group
                    if r["status"] == "ok"
                    and (
                        scope == "all_successes"
                        or r["cumulative_outside_shock_support_quarters"] == 0
                    )
                ]
                for metric in (
                    "debt_avoided_usd_bn",
                    "counterfactual_debt_gdp_pct",
                    "cumulative_real_gdp_diff_chained_bn",
                    "min_real_gdp_diff_pct",
                ):
                    lo = min(valid, key=lambda r: r[metric]) if valid else None
                    hi = max(valid, key=lambda r: r[metric]) if valid else None
                    result.append(
                        {
                            "scenario": scenario,
                            "closure": name,
                            "family": family,
                            "scope": scope,
                            "metric": metric,
                            "attempted": len(group),
                            "valid_in_scope": len(valid),
                            "failed": sum(r["status"] == "failed" for r in group),
                            "excluded": sum(r["status"] == "excluded" for r in group),
                            "outside_support": sum(
                                r["status"] == "ok"
                                and r["cumulative_outside_shock_support_quarters"] > 0
                                for r in group
                            ),
                            "min": lo[metric] if lo else None,
                            "max": hi[metric] if hi else None,
                            "min_case": lo["family"] + "/" + lo["case"] if lo else None,
                            "max_case": hi["family"] + "/" + hi["case"] if hi else None,
                        }
                    )
    return result


def bootstrap(
    history: list[Row],
    macro: dict[int, Any],
    paths: dict[str, Any],
    design: dict[str, Design],
    support: tuple[float, float],
    blocks: tuple[int, ...],
    draws: int,
) -> tuple[list[Row], list[Row]]:
    """Refit correlated curves and propagate only sampling variation at fixed M2 rules."""
    curves_rows: list[Row] = []
    simulations: list[Row] = []
    n = len(design[OUTCOMES[0]].shock)
    if draws < 2:
        raise ValueError("Need at least two resamples")
    # Full joint under three rules; separate windows under fixed-rate macro feedback.
    targets = [(s, "tax-stabilizers") for s in SCENARIOS] + [
        ("joint-restricted", name) for name in CLOSURES[1:]
    ]
    for block in blocks:
        rng = random.Random(SEED + block)
        for draw in range(1, draws + 1):
            indices = block_indices(n, block, rng)
            error_message = ""
            try:
                curves = refit(design, indices)
            except (ValueError, ArithmeticError) as error:
                curves = {}
                error_message = str(error)
            for series in OUTCOMES:
                for h in range(13):
                    curves_rows.append(
                        {
                            "block": block,
                            "draw": draw,
                            "series": series,
                            "horizon": h,
                            "status": "ok" if curves else "failed",
                            "error": error_message,
                            "effect": curves[series][h] if curves else None,
                        }
                    )
            for scenario, name in targets:
                meta = {"block": block, "draw": draw, "scenario": scenario, "closure": name}
                if not curves:
                    simulations.append(
                        {
                            **meta,
                            "status": "fit_failed",
                            "error": error_message,
                            **dict.fromkeys(METRICS),
                        }
                    )
                else:
                    simulations.append(
                        attempt(
                            meta,
                            history,
                            macro,
                            paths[scenario],
                            curves,
                            M2["CLOSURES"][name],
                            support,
                        )
                    )
    return curves_rows, simulations


def interval(rows: list[Row], metric: str) -> Row:
    """Return conditional percentiles with the count of unavailable estimates."""
    values = [float(r[metric]) for r in rows if r["status"] == "ok"]
    return {
        "attempted": len(rows),
        "valid": len(values),
        "failed": len(rows) - len(values),
        "p025": percentile(values, 0.025) if values else None,
        "p50": percentile(values, 0.5) if values else None,
        "p975": percentile(values, 0.975) if values else None,
    }


def bootstrap_summaries(
    curves: list[Row], simulations: list[Row], draws: int
) -> tuple[list[Row], list[Row], list[Row]]:
    """Keep horizon intervals and simulation intervals separate; compare nested prefixes."""
    curve_summary = []
    sampling_summary = []
    convergence = []
    blocks = sorted({r["block"] for r in curves})
    targets = sorted({(r["scenario"], r["closure"]) for r in simulations})
    for block in blocks:
        for series, h in product(OUTCOMES, range(13)):
            group = [
                r
                for r in curves
                if r["block"] == block and r["series"] == series and r["horizon"] == h
            ]
            curve_summary.append(
                {"block": block, "series": series, "horizon": h, **interval(group, "effect")}
            )
        for scenario, name in targets:
            group = [
                r
                for r in simulations
                if r["block"] == block and r["scenario"] == scenario and r["closure"] == name
            ]
            for metric in (
                "debt_avoided_usd_bn",
                "counterfactual_debt_gdp_pct",
                "cumulative_real_gdp_diff_chained_bn",
                "cumulative_real_investment_diff_chained_bn",
            ):
                full = interval(group, metric)
                meta = {"block": block, "scenario": scenario, "closure": name, "metric": metric}
                sampling_summary.append({**meta, **full})
                prefix = interval([r for r in group if r["draw"] <= draws // 2], metric)
                # Record finite-draw stability for the principal debt endpoints.
                if metric in ("debt_avoided_usd_bn", "counterfactual_debt_gdp_pct"):
                    tolerance = 100.0 if metric == "debt_avoided_usd_bn" else 0.5
                    shifts = [
                        abs(full[k] - prefix[k])
                        for k in ("p025", "p50", "p975")
                        if full[k] is not None and prefix[k] is not None
                    ]
                    maximum = max(shifts) if len(shifts) == 3 else None
                    convergence.append(
                        {
                            **meta,
                            "prefix_draws": draws // 2,
                            "full_draws": draws,
                            "prefix_valid": prefix["valid"],
                            "full_valid": full["valid"],
                            "max_quantile_shift": maximum,
                            "tolerance": tolerance,
                            "within_tolerance": maximum is not None and maximum <= tolerance,
                        }
                    )
    return curve_summary, sampling_summary, convergence


def run(workspace: Path, destination: Path, draws: int) -> None:
    """Verify inputs, reconstruct M1, execute M3, and hash every result table."""
    root, contract = BASE["verified_inputs"](workspace)
    history = BASE["omb_history"](root / "raw/omb/hist_fy2027.zip")
    macro = M2["macro_years"](root)
    data, table = M1["macro"](workspace), M1["read_table"](M1["TABLE"])
    report = M1["evaluate"](data, table)
    paths = M2["legal_paths"]()
    support = (report["shock_min"], report["shock_max"])
    design = designs(data, table)
    fit_full = refit(design, list(range(len(design[OUTCOMES[0]].shock))))
    expected = M2["calibrate"](report)
    for s in OUTCOMES:
        if any(abs(a - b) > 1e-10 for a, b in zip(fit_full[s], expected[s], strict=True)):
            raise ValueError("Full-sample refit differs from M1")
    destination.mkdir(parents=True, exist_ok=True)
    sensitivity = deterministic(history, macro, paths, report, support)
    curve_draws, simulations = bootstrap(history, macro, paths, design, support, BLOCKS, draws)
    curve_summary, sampling_summary, convergence = bootstrap_summaries(
        curve_draws,
        simulations,
        draws,
    )
    outputs = {}
    for name, rows in {
        "sensitivity-runs.csv": sensitivity,
        "sensitivity-envelopes.csv": envelope(sensitivity),
        "bootstrap-curves.csv": curve_draws,
        "bootstrap-simulations.csv": simulations,
        "bootstrap-curve-intervals.csv": curve_summary,
        "bootstrap-simulation-intervals.csv": sampling_summary,
        "convergence.csv": convergence,
    }.items():
        BASE["write_csv"](destination / name, rows)
        outputs[name] = M0["digest"](destination / name)
    inputs = [
        "baseline-inputs.json",
        "prepare_baseline.py",
        "m0.py",
        "m1_benchmark.py",
        "m1_responses.py",
        "m2.py",
        "m3.py",
        "legislative-scores-ota.csv",
        "legislative-scores-jct.csv",
        "narrative-tax-table1.csv",
    ]
    receipt = {
        "data_commit": contract["commit"],
        "inputs": {f: M0["digest"](HERE / f) for f in inputs},
        "seed_base": SEED,
        "blocks": BLOCKS,
        "draws_per_block": draws,
        "baseline_m1_curves": expected,
        "outputs": outputs,
        "conditional_only": True,
    }
    (destination / "receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--draws", type=int, default=DRAWS)
    args = parser.parse_args()
    run(args.workspace, args.destination, args.draws)
