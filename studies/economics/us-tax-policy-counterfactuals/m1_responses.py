"""Estimate conditional tax responses from published narrative evidence and pinned macro data."""

import argparse
import csv
import hashlib
import json
import math
import runpy
from datetime import date
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
BASE = runpy.run_path(str(HERE / "prepare_baseline.py"))
BENCHMARK = runpy.run_path(str(HERE / "m1_benchmark.py"))
DATES = [f"{year}Q{q}" for year in range(1947, 2008) for q in range(1, 5)]
TABLE = HERE / "narrative-tax-table1.csv"
TABLE_SHA = "eadef9f6a0dbd1a9717a6f055bf5b034144404c1516cdc2038885f970c9ec203"
COLUMNS = [
    "quarter",
    "spending_driven_usd_bn_saar",
    "countercyclical_usd_bn_saar",
    "deficit_driven_usd_bn_saar",
    "long_run_usd_bn_saar",
]
SERIES = ("GDP", "GDPC1", "GPDIC1", "PCECC96", "PAYEMS")
Vector = list[float]


def digest(path: Path) -> str:
    """Identify exact evidence bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_table(path: Path) -> list[Vector]:
    """Require the complete contiguous table and its independently recorded digest."""
    if digest(path) != TABLE_SHA:
        raise ValueError("Narrative table identity mismatch")
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream)
        if next(reader, None) != COLUMNS:
            raise ValueError("Unexpected narrative columns")
        result = []
        for quarter, row in zip(DATES, reader, strict=True):
            if len(row) != 5 or row[0] != quarter:
                raise ValueError(f"Incorrect quarter or column count: {quarter}")
            values = [float(v) for v in row[1:]]
            if not all(math.isfinite(v) for v in values):
                raise ValueError(f"Missing/nonfinite liability: {quarter}")
            result.append(values)
    return result


def macro(workspace: Path) -> dict[str, Vector]:
    """Validate the five used canonical files and align to calendar quarters."""
    contract = json.loads((HERE / "baseline-inputs.json").read_text(encoding="utf-8"))
    root = workspace / contract["target"]
    entries = {item["path"]: item for item in contract["files"]}
    result = {}
    for series in SERIES:
        rel = f"raw/fred/{series}.csv"
        path = root / rel
        if (
            not path.is_file()
            or path.is_symlink()
            or path.stat().st_size != entries[rel]["bytes"]
            or digest(path) != entries[rel]["sha256"]
        ):
            raise ValueError(f"Missing or modified macro input: {rel}")
        values = BASE["read_series"](path, series)
        quarters = []
        for quarter in DATES:
            day = date(int(quarter[:4]), 1 + 3 * (int(quarter[-1]) - 1), 1)
            value = (
                BASE["complete_mean"]([values.get(d) for d in BASE["quarter_months"](day)])
                if series == "PAYEMS"
                else values.get(day)
            )
            if value is None or value <= 0:
                raise ValueError(f"Missing/nonpositive {series}: {quarter}")
            quarters.append(float(value))
        result[series] = quarters
    return result


def dot(x: Vector, y: Vector) -> float:
    return math.fsum(a * b for a, b in zip(x, y, strict=True))


def residual(x: Vector, basis: list[Vector]) -> Vector:
    """Project off orthonormal controls, with a second pass for rounding error."""
    v = x.copy()
    for _ in range(2):
        for unit in basis:
            factor = dot(unit, v)
            v = [a - factor * b for a, b in zip(v, unit, strict=True)]
    return v


def regression(
    shock: Vector, outcome: Vector, controls: list[Vector], times: list[int], bandwidth: int
) -> dict[str, float | int]:
    """FWL regression with Bartlett HAC using actual quarter distances.

    Controls include an intercept. The small-sample adjustment is n/(n-k).
    Missing origins in sensitivity runs retain their original time indices.
    """
    n = len(times)
    k = len(controls) + 1
    if n <= k or bandwidth < 0 or times != sorted(set(times)):
        raise ValueError("Invalid sample or bandwidth")
    if any(
        len(v) != n or not all(math.isfinite(x) for x in v) for v in [shock, outcome, *controls]
    ):
        raise ValueError("Invalid regression values")
    basis: list[Vector] = []
    for control in controls:
        v = residual(control, basis)
        norm = math.sqrt(dot(v, v))
        if norm <= 1e-10 * max(1.0, math.sqrt(dot(control, control))):
            raise ValueError("Rank deficient controls")
        basis.append([x / norm for x in v])
    s, y = residual(shock, basis), residual(outcome, basis)
    variation = dot(s, s)
    if variation <= 1e-20 * max(1.0, dot(shock, shock)):
        raise ValueError("No independent shock variation")
    effect = dot(s, y) / variation
    errors = [a - effect * b for a, b in zip(y, s, strict=True)]
    contributions = {t: a * b for t, a, b in zip(times, s, errors, strict=True)}
    meat = math.fsum(v * v for v in contributions.values())
    for lag in range(1, bandwidth + 1):
        meat += (
            2
            * (1 - lag / (bandwidth + 1))
            * math.fsum(v * contributions.get(t - lag, 0.0) for t, v in contributions.items())
        )
    se = math.sqrt(max(0.0, meat) * n / (n - k)) / variation
    error_by_time = dict(zip(times, errors, strict=True))
    adjacent = [
        (v, error_by_time[t - 1]) for t, v in error_by_time.items() if t - 1 in error_by_time
    ]
    numerator = math.fsum(a * b for a, b in adjacent)
    denominator = math.sqrt(
        math.fsum(a * a for a, _ in adjacent) * math.fsum(b * b for _, b in adjacent)
    )
    return {
        "n": n,
        "shock_quarters": sum(v != 0 for v in shock),
        "positive_quarters": sum(v > 0 for v in shock),
        "negative_quarters": sum(v < 0 for v in shock),
        "effect": effect,
        "hac_se": se,
        "lower95": effect - 1.96 * se,
        "upper95": effect + 1.96 * se,
        "bandwidth": bandwidth,
        "max_shock_variation_share": max(v * v for v in s) / variation,
        "residual_lag1": numerator / denominator if denominator else 0.0,
    }


def projection(
    levels: Vector,
    shock: Vector,
    endogenous: Vector,
    times: list[int],
    horizon: int,
    lags: int = 4,
    adjust_endogenous: bool = False,
) -> dict[str, float | int]:
    """Estimate log-level change; placebo outcomes use only earlier growth controls."""
    if horizon not in range(-4, 13) or lags not in (4, 8):
        raise ValueError("Unsupported horizon or lag length")
    # Placebos compare earlier levels to t-5, with growth controls at t-5 or earlier.
    base = 5 if horizon < 0 else 1
    if any(t < base + lags or t + horizon >= len(levels) for t in times):
        raise ValueError("Incomplete outcome or lag history")
    y = [levels[t + horizon] - levels[t - base] for t in times]
    controls = [[1.0] * len(times)]
    controls.extend([[shock[t - j] for t in times] for j in range(1, lags + 1)])
    controls.extend(
        [[levels[t - base - j] - levels[t - base - j - 1] for t in times] for j in range(lags)]
    )
    if adjust_endogenous:
        controls.append([endogenous[t] for t in times])
    return regression([shock[t] for t in times], y, controls, times, max(4, horizon + 1))


def evaluate(data: dict[str, Vector], table: list[Vector]) -> dict[str, Any]:
    """Fit the current-vintage distributed lag and a fixed set of LP diagnostics."""
    shock = [100 * (r[2] + r[3]) / g for r, g in zip(table, data["GDP"], strict=True)]
    endogenous = [100 * (r[0] + r[1]) / g for r, g in zip(table, data["GDP"], strict=True)]
    levels = {s: [100 * math.log(v) for v in data[s]] for s in SERIES[1:]}
    growth = [levels["GDPC1"][i] - levels["GDPC1"][i - 1] for i in range(12, len(DATES))]
    columns = [[1.0] * len(growth)] + [shock[12 - i : len(shock) - i] for i in range(13)]
    curve = BENCHMARK["fit"](columns, growth)
    # Use common origins for all post-shock horizons, within each estimation period.
    origins = list(range(12, len(DATES) - 12))
    biggest = max(origins, key=lambda t: abs(shock[t]))
    crisis_years = {1973, 1974, 1975, 1981, 1982, 2001}
    specifications = {
        "baseline": (origins, 4, False),
        "lags8": (origins, 8, False),
        "endogenous_control": (origins, 4, True),
        "omit_largest": ([t for t in origins if t != biggest], 4, False),
        "omit_crisis_origins": (
            [t for t in origins if int(DATES[t][:4]) not in crisis_years],
            4,
            False,
        ),
        "1950_1980": ([t for t in origins if DATES[t + 12] <= "1980Q4"], 4, False),
        "1981_2007": ([t for t in origins if DATES[t] >= "1981Q1"], 4, False),
    }
    responses: list[dict[str, Any]] = []
    for outcome, y in levels.items():
        for name, (times, lags, adjust) in specifications.items():
            for h in range(13):
                responses.append(
                    {
                        "series": outcome,
                        "specification": name,
                        "horizon": h,
                        "first_origin": DATES[times[0]],
                        "last_origin": DATES[times[-1]],
                        **projection(y, shock, endogenous, times, h, lags, adjust),
                    }
                )
        for h in range(-4, 0):
            responses.append(
                {
                    "series": outcome,
                    "specification": "placebo",
                    "horizon": h,
                    "first_origin": DATES[origins[0]],
                    "last_origin": DATES[origins[-1]],
                    **projection(y, shock, endogenous, origins, h),
                }
            )
    return {
        "exact_replication": False,
        "data_vintage": "canonical baseline 2026-12-12",
        "reconstructed_benchmark": curve,
        "largest_omitted_quarter": DATES[biggest],
        "shock_quarters_1947_2007": sum(v != 0 for v in shock),
        "shock_min": min(shock),
        "shock_max": max(shock),
        "local_projections": responses,
    }


def run(workspace: Path, destination: Path) -> None:
    """Write all conditional estimates with their provenance and explicit limitation."""
    result = evaluate(macro(workspace), read_table(TABLE))
    result["data_commit"] = json.loads((HERE / "baseline-inputs.json").read_text(encoding="utf-8"))[
        "commit"
    ]
    result["input_sha256"] = {
        f: digest(HERE / f)
        for f in (
            "narrative-tax-table1.csv",
            "baseline-inputs.json",
            "prepare_baseline.py",
            "m1_benchmark.py",
            "m1_responses.py",
        )
    }
    destination.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    run(args.workspace, args.destination)
