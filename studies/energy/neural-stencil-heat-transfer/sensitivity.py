"""Exploratory regularisation sensitivity, using training-only estimation."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
from dataclasses import replace
from math import exp
from pathlib import Path
from typing import Any

import numpy as np
import scipy
from analysis import (
    HERE,
    FloatArray,
    fit,
    load_design,
    load_observations,
    metrics,
    resolve_input,
    simulate,
)

# Fixed diagnostic grid; do not choose a model using the already inspected day.
PENALTIES = (0.0, 0.0001, 0.001, 0.02, 0.1)


def multiplier_bounds(parameters: FloatArray) -> list[float]:
    """Bound exp(z) for every temperature pair using |tanh| <= 1."""
    radius = abs(float(parameters[7])) + abs(float(parameters[8]))
    return [exp(-radius), exp(radius)]


def run(primary: dict[str, Any]) -> dict[str, Any]:
    """Compare penalties with the same initialisation, split and solver budget."""
    contract = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
    design = load_design(HERE / "config.json")
    for name in ("analysis", "config", "inputs"):
        suffix = ".py" if name == "analysis" else ".json"
        fingerprint = hashlib.sha256((HERE / (name + suffix)).read_bytes()).hexdigest()
        if primary["fingerprints"][name] != fingerprint:
            raise ValueError(f"Primary result has different {name} fingerprint")
    _, forcing, observed = load_observations(resolve_input(contract).read_bytes(), contract)
    split = design.training_rows
    classical, _ = fit(forcing[:split], observed[:split], design)
    rows: list[dict[str, Any]] = []
    for penalty in PENALTIES:
        settings = replace(design, regularisation=penalty)
        row: dict[str, Any] = {"regularisation": penalty}
        try:
            parameters, fit_info = fit(
                forcing[:split], observed[:split], settings, initial=classical
            )
        except RuntimeError as error:
            # Failed fits are retained as failures, not silently discarded or scored.
            row.update(converged=False, reason=str(error))
        else:
            predicted = simulate(
                parameters, forcing, interval_seconds=300, substeps=settings.substeps
            )[:, :2]
            row.update(
                converged=True,
                fit=fit_info,
                training=metrics(predicted[:split], observed[:split]),
                test=metrics(predicted[split:], observed[split:]),
                multiplier_bounds=multiplier_bounds(parameters),
            )
        rows.append(row)
        print(f"lambda={penalty:g}: converged={row['converged']}", flush=True)
    return {
        "schema_version": 1,
        "purpose": "exploratory sensitivity, not new independent validation or model selection",
        "max_nfev": design.max_nfev,
        "primary_fingerprints": primary["fingerprints"],
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
        },
        "sensitivity_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "face_order": primary["face_order"],
        "units": primary["units"],
        "rows": rows,
    }


def main() -> None:
    """Write aggregate sensitivity results, with no row-level measurements."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--primary", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    primary = json.loads(args.primary.read_text(encoding="utf-8"))
    result = run(primary)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
