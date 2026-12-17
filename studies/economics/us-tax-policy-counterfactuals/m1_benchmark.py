"""Audit Romer and Romer (2010), equation 6, on a pinned quarterly extract."""

import argparse
import csv
import hashlib
import io
import itertools
import json
import math
from pathlib import Path

FIELDS = ["quarter", "exogenous_nonretro_pct_gdp", "nipa_1_1_3_gdp_20080217"]
DATES = [f"{year}Q{q}" for year in range(1947, 2008) for q in range(1, 5)]
Vector = list[float]


def dot(x: Vector, y: Vector) -> float:
    return math.fsum(a * b for a, b in zip(x, y, strict=True))


def fit(columns: list[Vector], growth: Vector) -> list[dict[str, float]]:
    """OLS via reorthogonalized QR, retaining covariance across all lag estimates."""
    basis: list[Vector] = []
    size = len(columns)
    upper = [[0.0] * size for _ in columns]
    for j, column in enumerate(columns):
        v = column.copy()
        for _ in range(2):
            for i, unit in enumerate(basis):
                projection = dot(unit, v)
                upper[i][j] += projection
                v = [x - projection * y for x, y in zip(v, unit, strict=True)]
        norm = math.sqrt(dot(v, v))
        if norm <= 1e-10 * max(1.0, math.sqrt(dot(column, column))):
            raise ValueError("Rank deficient design")
        upper[j][j] = norm
        basis.append([x / norm for x in v])

    projected = [dot(unit, growth) for unit in basis]
    errors = [
        value - dot(list(row), projected)
        for value, row in zip(growth, zip(*basis, strict=True), strict=True)
    ]
    variance = dot(errors, errors) / (len(growth) - size)
    if variance <= 1e-24:
        raise ValueError("Degenerate residual variance")
    results = []
    for h in range(size - 1):
        # Solve R' w = c for the cumulative contrast c, excluding the intercept.
        weights: Vector = []
        for j in range(size):
            total = math.fsum(upper[i][j] * weights[i] for i in range(j))
            weights.append((float(1 <= j <= h + 1) - total) / upper[j][j])
        effect = dot(weights, projected)
        se = math.sqrt(variance * dot(weights, weights))
        results.append({"horizon": h, "log_percent": effect, "ols_se": se, "t": effect / se})
    return results


def benchmark(payload: bytes, expected_sha256: str) -> dict[str, object]:
    """Require the full lag history and explicit zeros for verified no-change quarters."""
    if hashlib.sha256(payload).hexdigest() != expected_sha256:
        raise ValueError("Extract digest mismatch")
    reader = csv.reader(io.StringIO(payload.decode("utf-8-sig")))
    if next(reader, None) != FIELDS:
        raise ValueError("Incorrect benchmark schema")
    shocks: Vector = []
    levels: Vector = []
    for date, (label, shock, index) in zip(DATES, reader, strict=True):
        if date != label or not math.isfinite(float(shock)):
            raise ValueError(f"Invalid observation at {date}")
        shocks.append(float(shock))
        if date < "1949Q4":
            continue
        if not math.isfinite(float(index)) or float(index) <= 0:
            raise ValueError(f"Invalid GDP at {date}")
        levels.append(math.log(float(index)))
    growth = [100 * (y - x) for x, y in itertools.pairwise(levels)]
    regressors = [[1.0] * len(growth)] + [shocks[12 - lag : len(shocks) - lag] for lag in range(13)]
    curve = fit(regressors, growth)
    trough = min(curve, key=lambda row: row["log_percent"])
    matches = (
        trough["horizon"] == 10
        and round(trough["log_percent"], 2) == -3.08
        and round(trough["t"], 2) == -3.53
    )
    return {
        "extract_sha256": expected_sha256,
        "observations": len(growth),
        "matches_printed_trough": matches,
        "responses": curve,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extract", type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    report = benchmark(args.extract.read_bytes(), args.sha256)
    print(json.dumps(report, indent=2, allow_nan=False))
    if not report["matches_printed_trough"]:
        raise SystemExit(1)
