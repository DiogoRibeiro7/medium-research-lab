"""Conservative, latent thermal stencil identification on verified UCL observations."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import platform
from dataclasses import dataclass
from datetime import datetime, timedelta
from importlib import import_module
from math import exp, isfinite, sqrt, tanh
from pathlib import Path
from typing import Any

import numpy as np
import scipy
from numpy.typing import NDArray
from scipy.optimize import least_squares

FloatArray = NDArray[np.float64]
HERE = Path(__file__).resolve().parent
HEADERS = (
    ["", "Q_in", "Q_out", "T_int", "T_ext"],
    ["", "W/m2", "W/m2", "Deg C", "Deg C"],
    ["", "Avg", "Avg", "Avg", "Avg"],
)


@dataclass(frozen=True, slots=True)
class Design:
    """Fixed chronological split, time grid and optimiser settings."""

    training_rows: int = 576
    period_rows: int = 288
    substeps: int = 5
    regularisation: float = 0.02
    max_nfev: int = 100
    optimiser_tolerance: float = 1e-6

    def __post_init__(self) -> None:
        if any(
            type(value) is not int or value < 1
            for value in (self.training_rows, self.period_rows, self.substeps, self.max_nfev)
        ):
            raise ValueError("Positive integer design settings are required")
        if self.training_rows < self.period_rows:
            raise ValueError("Training window must contain a complete previous day")
        if self.substeps < 5:
            raise ValueError("At least five substeps are required for these parameter bounds")
        if not isfinite(self.regularisation) or self.regularisation < 0:
            raise ValueError("Invalid regularisation")
        if not 0 < self.optimiser_tolerance < 1:
            raise ValueError("Invalid optimiser tolerance")


def load_design(path: Path) -> Design:
    """Read the versioned experiment configuration."""
    document = json.loads(path.read_text(encoding="utf-8"))
    if document.pop("schema_version", None) != 1:
        raise ValueError("Unsupported experiment configuration")
    return Design(**document)


def resolve_input(contract: dict[str, Any]) -> Path:
    """Use the installed platform's verified raw cache; never select a remote transport."""
    cache = import_module("data_platform_access.cache")
    entry = cache.Cache.from_env().resolve(
        cache.EntryKind.RAW, contract["sha256"], contract["size_bytes"], policy="offline"
    )
    return Path(entry.path)


def load_observations(
    payload: bytes, contract: dict[str, Any]
) -> tuple[list[datetime], FloatArray, FloatArray]:
    """Check exact source identity, schema, finite values and time coverage."""
    if len(payload) != contract["size_bytes"] or (
        hashlib.sha256(payload).hexdigest() != contract["sha256"]
    ):
        raise ValueError("Observation bytes do not match the pinned identity")
    first = datetime.fromisoformat(contract["first_timestamp"])
    delta = timedelta(seconds=contract["interval_seconds"])
    timestamps: list[datetime] = []
    values: list[list[float]] = []
    with io.StringIO(payload.decode("utf-8"), newline="") as stream:
        reader = csv.reader(stream, strict=True)
        for header in HEADERS:
            if next(reader, None) != header:
                raise ValueError("Unexpected CSV schema")
        for i, row in enumerate(reader):
            if len(row) != 5:
                raise ValueError("Invalid CSV row width")
            stamp = datetime.fromisoformat(row[0])
            if stamp != first + delta * i:
                raise ValueError("Irregular observation timestamps")
            sample = [float(item) for item in row[1:]]
            if not all(isfinite(value) for value in sample):
                raise ValueError("Non-finite observation")
            timestamps.append(stamp)
            values.append(sample)
    if len(values) != contract["observations"] or not values:
        raise ValueError("Unexpected observation count")
    if timestamps[-1] != datetime.fromisoformat(contract["last_timestamp"]):
        raise ValueError("Unexpected final observation timestamp")
    table = np.asarray(values, dtype=np.float64)
    return timestamps, table[:, 2:], table[:, :2]


def flux(left: float, right: float, conductance: float, weights: FloatArray) -> float:
    """Positive, symmetric effective conductance with reciprocal signed heat flux.

    An empty weight vector selects the exact classical constitutive law.
    """
    difference = left - right
    if not len(weights):
        return conductance * difference
    a, b, w11, w12, v1, w21, w22, v2 = weights.tolist()
    midpoint = ((left + right) * 0.5 - 15.0) / 5.0
    magnitude = (sqrt(difference**2 + 1e-6) - 0.001) / 5.0
    correction = a * tanh(w11 * midpoint + w12 * magnitude + v1)
    correction += b * tanh(w21 * midpoint + w22 * magnitude + v2)
    return conductance * difference * exp(correction)


def energy_step(
    x: float,
    y: float,
    capacity1: float,
    capacity2: float,
    q0: float,
    q1: float,
    q2: float,
    step: float,
) -> tuple[float, float]:
    """Apply paired finite-volume updates using the same internal face flux."""
    return x + step * (q0 - q1) / capacity1, y + step * (q1 - q2) / capacity2


def simulate(
    parameters: FloatArray,
    forcing: FloatArray,
    *,
    interval_seconds: int,
    substeps: int,
) -> FloatArray:
    """Integrate two latent cell temperatures and observe the two exterior fluxes.

    Boundary temperatures are prescribed and interpolated between observations.
    No measured flux is used to update the trajectory.
    """
    if parameters.shape not in ((7,), (15,)) or not np.isfinite(parameters).all():
        raise ValueError("Invalid parameter vector")
    if forcing.ndim != 2 or forcing.shape[1] != 2 or not np.isfinite(forcing).all():
        raise ValueError("Expected finite paired boundary temperatures")
    if interval_seconds != 300 or substeps < 5 or len(forcing) == 0:
        raise ValueError("Expected the five-minute grid with at least five substeps")
    g0, g1, g2, c1, c2 = np.exp(parameters[:5]).tolist()
    x, y = parameters[5:7].tolist()
    weights = parameters[7:]
    h = interval_seconds / substeps
    result = np.empty((len(forcing), 4), dtype=np.float64)
    for k, (inside, outside) in enumerate(forcing.tolist()):
        qi = flux(inside, x, g0, weights)
        qm = flux(x, y, g1, weights)
        qo = flux(y, outside, g2, weights)
        result[k] = (qi, qo, x, y)
        if k + 1 == len(forcing):
            continue
        next_i, next_o = forcing[k + 1].tolist()
        for j in range(substeps):
            if j:
                i = inside + (next_i - inside) * j / substeps
                o = outside + (next_o - outside) * j / substeps
                qi, qm, qo = (
                    flux(i, x, g0, weights),
                    flux(x, y, g1, weights),
                    flux(y, o, g2, weights),
                )
            x, y = energy_step(x, y, c1, c2, qi, qm, qo, h)
    if not np.isfinite(result).all():
        raise ValueError("Non-finite thermal trajectory")
    return result


def fit(
    forcing: FloatArray,
    observed: FloatArray,
    design: Design,
    *,
    initial: FloatArray | None = None,
) -> tuple[FloatArray, dict[str, object]]:
    """Fit the classical model or its regularised neural extension on training only."""
    lower = np.r_[np.log([0.1, 0.1, 0.1, 10_000, 10_000]), 8.0, 8.0]
    upper = np.r_[np.log([15.0, 15.0, 15.0, 500_000, 500_000]), 24.0, 24.0]
    classical_initial = np.r_[np.log([6.0, 0.4, 6.0, 100_000, 50_000]), 18.5, 14.0]
    p0 = classical_initial if initial is None else initial.copy()
    scale = observed.std(axis=0)
    if observed.shape != forcing.shape or (scale <= 0).any():
        raise ValueError("Training channels require paired observations and positive variation")
    if initial is not None:
        lower = np.r_[lower, -0.4, -0.4, np.full(6, -2.0)]
        upper = np.r_[upper, 0.4, 0.4, np.full(6, 2.0)]
        p0 = np.r_[p0, 0.05, -0.05, 0.5, 0.5, 0.0, -0.5, 0.5, 0.0]

    def residual(parameters: FloatArray) -> FloatArray:
        prediction = simulate(parameters, forcing, interval_seconds=300, substeps=design.substeps)
        error: FloatArray = ((prediction[:, :2] - observed) / scale).ravel()
        if initial is None:
            return error
        penalised: FloatArray = np.concatenate(
            (error, sqrt(len(observed) * design.regularisation) * parameters[7:])
        )
        return penalised

    tolerance = design.optimiser_tolerance
    result = least_squares(
        residual,
        p0,
        bounds=(lower, upper),
        max_nfev=design.max_nfev,
        ftol=tolerance,
        xtol=tolerance,
        gtol=tolerance,
    )
    if not result.success or not np.isfinite(result.x).all():
        raise RuntimeError(f"Thermal optimisation did not converge: status {result.status}")
    return np.asarray(result.x, dtype=np.float64), {
        "converged": True,
        "status": int(result.status),
        "nfev": int(result.nfev),
        "cost": float(result.cost),
        "parameters": result.x.tolist(),
    }


def metrics(prediction: FloatArray, observed: FloatArray) -> dict[str, list[float]]:
    """Compute indoor/outdoor MAE, RMSE and signed bias in W/m²."""
    if prediction.shape != observed.shape or len(observed) == 0:
        raise ValueError("Metrics require aligned non-empty predictions")
    error = prediction - observed
    return {
        "mae": np.mean(np.abs(error), axis=0).tolist(),
        "rmse": np.sqrt(np.mean(error**2, axis=0)).tolist(),
        "bias": np.mean(error, axis=0).tolist(),
    }


def evaluate(forcing: FloatArray, observed: FloatArray, design: Design) -> dict[str, object]:
    """Fit on the chronological training window and score the final held-out period."""
    split, period = design.training_rows, design.period_rows
    if len(forcing) != split + period or forcing.shape != observed.shape:
        raise ValueError("The complete grid must match the declared training and test periods")
    classical, fit0 = fit(forcing[:split], observed[:split], design)
    neural, fit1 = fit(forcing[:split], observed[:split], design, initial=classical)
    prev = observed[split - period : split]
    pred0 = simulate(classical, forcing, interval_seconds=300, substeps=design.substeps)[:, :2]
    pred1 = simulate(neural, forcing, interval_seconds=300, substeps=design.substeps)[:, :2]
    return {
        "training_rows": split,
        "test_rows": period,
        "prediction_kind": "conditional-on-recorded-boundary-temperatures",
        "face_order": ["indoor", "outdoor"],
        "units": "W/m²",
        "fit": {"classical": fit0, "neural": fit1},
        "training": {
            "classical": metrics(pred0[:split], observed[:split]),
            "neural": metrics(pred1[:split], observed[:split]),
        },
        "test": {
            "previous_day": metrics(prev, observed[split:]),
            "classical": metrics(pred0[split:], observed[split:]),
            "neural": metrics(pred1[split:], observed[split:]),
        },
    }


def main() -> None:
    """Execute a verified offline analysis and produce aggregate-only local evidence."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.output_dir.exists():
        raise ValueError("Use a fresh destination outside the research checkout")
    contract_path, config_path = HERE / "inputs.json", HERE / "config.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    if contract["schema_version"] != 1 or contract["interval_seconds"] != 300:
        raise ValueError("Unexpected TCWall input contract")
    design = load_design(config_path)
    timestamps, forcing, observations = load_observations(
        resolve_input(contract).read_bytes(), contract
    )
    result = evaluate(forcing, observations, design)
    result.update(
        {
            "source": contract,
            "training_last": timestamps[design.training_rows - 1].isoformat(sep=" "),
            "test_start": timestamps[design.training_rows].isoformat(sep=" "),
            "fingerprints": {
                name: hashlib.sha256(path.read_bytes()).hexdigest()
                for name, path in {
                    "analysis": Path(__file__),
                    "config": config_path,
                    "inputs": contract_path,
                }.items()
            },
            "environment": {
                "python": platform.python_version(),
                "numpy": np.__version__,
                "scipy": scipy.__version__,
            },
        }
    )
    args.output_dir.mkdir(parents=False)
    (args.output_dir / "results.json").write_text(
        json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
