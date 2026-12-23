"""Reproduce the scoped study, verify prior receipts and prepare review assets.

The raw registry remains external; full results are generated, not committed.
Only compact tables, figure pairs, and their evidence inventory are handed off.
"""

import argparse
import csv
import hashlib
import json
import runpy
import shutil
import sys
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path
from typing import Any, cast

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MODEL_COMMIT = "3cc9d616e30c661cf870233cda7842cb2ef1d480"
CLOSURES = ("mechanical", "tax-stabilizers", "debt-rate", "responsive")
SCENARIOS = ("erta-1981", "atra-rates", "joint-restricted")
OUTCOMES = ("GDPC1", "GPDIC1", "PCECC96", "PAYEMS")
Row = dict[str, str]

# Independently recorded in the previous gate reports, not the current run.
EXPECTED = {
    "baseline/coverage.json": "188ad08eca45c8ff45b97982fbd67274196ea885bd336981d342ba0e2fc853f6",
    "baseline/fiscal-actuals.csv": (
        "6787ce3251b0058534e90c16b8baca668eebbbe6023ccaad6f701b5fbb7e7859"
    ),
    "baseline/quarterly-macro.csv": (
        "793689c850fcf5d9af350f76b6b10725f4dfbeb610ffc7f4fc4f34f32f5da957"
    ),
    "baseline/vintage-crosschecks.csv": (
        "61d0bd7d25697af1bf5aef5bb309207906510e9124a529e9d383649f372ed900"
    ),
    "m0/control.csv": "b890fc7d686c2b45652faae6495dd43788f9ded2d813491eab64e8e941d5903a",
    "m0/erta-1981.csv": "42b29918119c5f803a13abbf16e25b3167cfbae2db78c1c7546c9dd2a19a4133",
    "m0/atra-rates.csv": "3a7b76ad81698e4df97f16858aad4c806ccce7ef00b1f05ebc9b0d51f535cdc4",
    "m1-responses.json": "aaad7480c8ac4076787a2b803c39e8c5ae719c85e6dc6322edfb1f9c8a97e38c",
    "m2/receipt.json": "a7171d8388a058a73a98db27832dc9eef955539f4b21dd384cc3e17b7dd29165",
    "m2/summary.csv": "57ac494b990e981facf8fe8209033561c6ab697f0c6e8dc650f1c9485160d49d",
    "m3/receipt.json": "4f3ae5ba4e7f08919324f89fa93046281a477f05698292a1167f64625df455b7",
    "m3/sensitivity-envelopes.csv": (
        "2f433548ca85579f114644fb832ae90ff1aa25ccbdadd9eb2043ba71f0a61279"
    ),
    "m3/bootstrap-simulation-intervals.csv": (
        "74e84f462bcccaf3c00b0b448aee33d954680b94dacee0df694bba7c5eabb5cc"
    ),
}


def digest(path: Path) -> str:
    """SHA-256 of exact file bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    """Read an internal JSON document."""
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def write_json(path: Path, value: object) -> None:
    """Canonical JSON without clock or machine-dependent paths."""
    path.write_text(
        json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def inventory(root: Path) -> dict[str, str]:
    """Inventory regular files, rejecting symlinks before traversal."""
    if not root.is_dir() or root.is_symlink():
        raise ValueError(f"Not a regular directory: {root}")
    result: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Unexpected symlink: {path}")
        if path.is_file():
            name = path.relative_to(root).as_posix()
            if name != "manifest.json":
                result[name] = digest(path)
        elif not path.is_dir():
            raise ValueError(f"Unexpected special file: {path}")
    return result


def verify_bundle(root: Path) -> dict[str, Any]:
    """Check all bytes against the complete manifest inventory."""
    path = root / "manifest.json"
    if path.is_symlink():
        raise ValueError("Manifest cannot be a symlink")
    manifest = read_json(path)
    if manifest.get("schema_version") != 1 or manifest.get("outputs") != inventory(root):
        raise ValueError("Bundle inventory does not match manifest")
    return manifest


def verify_prior(root: Path) -> None:
    """Require the earlier empirical results and their nested receipts to agree."""
    for name, sha in EXPECTED.items():
        if digest(root / name) != sha:
            raise ValueError(f"Prior gate differs: {name}")
    contract = read_json(HERE / "baseline-inputs.json")
    for group in ("m0", "m2", "m3"):
        receipt = read_json(root / group / "receipt.json")
        if receipt["data_commit"] != contract["commit"]:
            raise ValueError(f"Data commit mismatch: {group}")
        for filename, sha in receipt["inputs"].items():
            if digest(HERE / filename) != sha:
                raise ValueError(f"Input mismatch: {group}/{filename}")
        for filename, sha in receipt["outputs"].items():
            if digest(root / group / filename) != sha:
                raise ValueError(f"Output mismatch: {group}/{filename}")


def csv_rows(path: Path) -> list[Row]:
    """Read result cells as strings to preserve decimal precision."""
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(path: Path, rows: list[Row]) -> None:
    """Write nonempty tables with stable field order and line endings."""
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def one(rows: list[Row], **criteria: str) -> Row:
    """Require exactly one row for every selected result."""
    matches = [r for r in rows if all(r.get(k) == v for k, v in criteria.items())]
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one row for {criteria}; got {len(matches)}")
    return matches[0]


def relative_change(observed: str, counterfactual: str) -> str:
    """Percentage difference using unrounded model values."""
    return str(100 * (Decimal(counterfactual) / Decimal(observed) - 1))


def select_tables(root: Path) -> None:
    """Extract charts' exact source values and separate/joint endpoint evidence."""
    dest = root / "tables"
    dest.mkdir()
    summary = csv_rows(root / "m2/summary.csv")
    terminal = [
        one(summary, scenario=scenario, closure=closure)
        for scenario in SCENARIOS
        for closure in CLOSURES
    ]
    write_csv(dest / "terminal.csv", terminal)
    annual: list[Row] = []
    for closure in CLOSURES:
        group = csv_rows(root / "m2" / f"joint-restricted--{closure}.csv")
        if [int(r["fiscal_year"]) for r in group] != list(range(1980, 2026)):
            raise ValueError("Unexpected fiscal-year coverage")
        for r in group:
            annual.append(
                {
                    "closure": closure,
                    **r,
                    "real_gdp_diff_pct": relative_change(
                        r["observed_real_gdp_chained_bn"], r["counterfactual_real_gdp_chained_bn"]
                    ),
                    "real_investment_diff_pct": relative_change(
                        r["observed_real_investment_chained_bn"],
                        r["counterfactual_real_investment_chained_bn"],
                    ),
                }
            )
    write_csv(dest / "annual-joint.csv", annual)
    report = read_json(root / "m1-responses.json")
    estimates = [
        {k: str(v) for k, v in r.items()}
        for r in report["local_projections"]
        if r["specification"] == "baseline"
    ]
    intervals = csv_rows(root / "m3/bootstrap-curve-intervals.csv")
    lp: list[Row] = []
    for series in OUTCOMES:
        for h in range(13):
            row = one(estimates, series=series, horizon=str(h))
            ci = one(intervals, block="16", series=series, horizon=str(h))
            lp.append(
                {
                    "series": series,
                    "horizon": str(h),
                    "effect": row["effect"],
                    "bootstrap_lower": ci["p025"],
                    "bootstrap_median": ci["p50"],
                    "bootstrap_upper": ci["p975"],
                    "valid_draws": ci["valid"],
                }
            )
    write_csv(dest / "m1-responses.csv", lp)
    boot = csv_rows(root / "m3/bootstrap-simulation-intervals.csv")
    grid = csv_rows(root / "m3/sensitivity-envelopes.csv")
    uncertainty: list[Row] = []
    for closure in CLOSURES[1:]:
        keys = {"scenario": "joint-restricted", "closure": closure, "metric": "debt_avoided_usd_bn"}
        ci = one(boot, block="16", **keys)
        envelope = one(grid, family="all", scope="within_individual_support", **keys)
        uncertainty.append(
            {
                "closure": closure,
                "reference_usd_bn": one(terminal, scenario="joint-restricted", closure=closure)[
                    "debt_avoided_usd_bn"
                ],
                "bootstrap_p025_usd_bn": ci["p025"],
                "bootstrap_p50_usd_bn": ci["p50"],
                "bootstrap_p975_usd_bn": ci["p975"],
                "bootstrap_valid": ci["valid"],
                "scenario_min_usd_bn": envelope["min"],
                "scenario_max_usd_bn": envelope["max"],
                "scenario_valid_in_scope": envelope["valid_in_scope"],
                "scenario_attempted": envelope["attempted"],
            }
        )
    write_csv(dest / "joint-uncertainty.csv", uncertainty)
    # Retain all compact uncertainty summaries and diagnostics, not the raw draws.
    for name in (
        "sensitivity-envelopes.csv",
        "bootstrap-simulation-intervals.csv",
        "convergence.csv",
    ):
        shutil.copyfile(root / "m3" / name, dest / name)


def build(workspace: Path, destination: Path) -> None:
    """Execute the unchanged empirical models, then build fingerprinted assets."""
    destination.mkdir(parents=True)
    for name, output, entrypoint, args in (
        ("prepare_baseline", "baseline", "prepare", ()),
        ("m0", "m0", "run", ()),
        ("m1_responses", "m1-responses.json", "run", ()),
        ("m2", "m2", "run", ()),
        ("m3", "m3", "run", (400,)),
    ):
        runpy.run_path(str(HERE / f"{name}.py"))[entrypoint](workspace, destination / output, *args)
    verify_prior(destination)
    select_tables(destination)
    runpy.run_path(str(HERE / "publication_figures.py"))["render"](
        destination / "tables", destination / "figures"
    )
    contract = read_json(HERE / "baseline-inputs.json")
    code = [
        HERE / name
        for name in (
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
            "publication.py",
            "publication_figures.py",
        )
    ] + [ROOT / "poetry.lock", ROOT / "src/medium_research/visualisation.py"]
    write_json(
        destination / "manifest.json",
        {
            "schema_version": 1,
            "model_commit": MODEL_COMMIT,
            "data_commit": contract["commit"],
            "draws_per_block": 400,
            "python": sys.version.split()[0],
            "matplotlib": version("matplotlib"),
            "inputs": {p.relative_to(ROOT).as_posix(): digest(p) for p in code},
            "verified_prior": EXPECTED,
            "outputs": inventory(destination),
        },
    )
    verify_bundle(destination)


def handoff(bundle: Path, replay: Path, destination: Path) -> None:
    """Only copy review assets after two independent identical complete builds."""
    first, second = verify_bundle(bundle), verify_bundle(replay)
    if first != second:
        raise ValueError("Replay differs from original bundle")
    destination.mkdir(parents=True)
    for name in ("tables", "figures"):
        shutil.copytree(bundle / name, destination / name)
    shutil.copyfile(bundle / "manifest.json", destination / "evidence-manifest.json")
    write_json(
        destination / "review-manifest.json",
        {
            "schema_version": 1,
            "evidence_manifest_sha256": digest(destination / "evidence-manifest.json"),
            "replay": "byte-identical full inventory",
            "outputs": inventory(destination),
        },
    )


def main() -> None:
    """Build, verify or hand off a study-specific evidence bundle."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build_parser = commands.add_parser("build")
    build_parser.add_argument("--workspace", type=Path, required=True)
    build_parser.add_argument("--destination", type=Path, required=True)
    verify_parser = commands.add_parser("verify")
    verify_parser.add_argument("--bundle", type=Path, required=True)
    handoff_parser = commands.add_parser("handoff")
    handoff_parser.add_argument("--bundle", type=Path, required=True)
    handoff_parser.add_argument("--replay", type=Path, required=True)
    handoff_parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "build":
        build(args.workspace, args.destination)
    elif args.command == "verify":
        verify_bundle(args.bundle)
    else:
        handoff(args.bundle, args.replay, args.destination)


if __name__ == "__main__":
    main()
