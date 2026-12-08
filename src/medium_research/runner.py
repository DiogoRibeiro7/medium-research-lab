"""Run trusted research code in a fresh output directory and verify replay."""

import platform
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import cast

from medium_research.catalogue import load_study
from medium_research.execution import (
    EvidenceError,
    _fingerprint,
    _relative,
    capture_run,
    manifest_json,
    prepare_run,
)
from medium_research.inputs import resolve_article_data


class RunError(EvidenceError):
    """The run could not be completed or reproduced."""


def _git(root: Path, *args: str) -> str:
    """Read Git state with bounded execution time."""
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            check=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RunError(f"Git check failed: {args[0]}") from exc
    return result.stdout.strip()


def _clean_commit(root: Path) -> str:
    if Path(_git(root, "rev-parse", "--show-toplevel")).resolve() != root:
        raise RunError("Use the repository root")
    if _git(root, "status", "--porcelain", "--untracked-files=all"):
        raise RunError("A clean Git checkout is required")
    return _git(root, "rev-parse", "HEAD")


def _pin_path(manifest: dict[str, object], key: str) -> str:
    pin = cast(dict[str, object], manifest[key])
    return cast(str, pin["path"])


def _retrieval_evidence(metadata: dict[str, object]) -> list[dict[str, object]]:
    """Retain only stable, public provenance fields from offline SDK records."""
    records = metadata.get("metadata")
    if not isinstance(records, list) or not records:
        raise RunError("Missing platform retrieval evidence")
    keys = ("dataset_id", "catalog_sha256", "artifact_sha256", "size_bytes")
    evidence: list[dict[str, object]] = []
    for record in records:
        if (
            not isinstance(record, dict)
            or record.get("verified") is not True
            or record.get("from_cache") is not True
            or record.get("policy") != "offline"
            or not all(key in record for key in keys)
        ):
            raise RunError("Expected verified offline platform retrieval")
        identifier = record["dataset_id"]
        size = record["size_bytes"]
        hashes = (record["catalog_sha256"], record["artifact_sha256"])
        if (
            not isinstance(identifier, str)
            or not re.fullmatch(r"[a-z0-9_-]+\.[a-z0-9_-]+", identifier)
            or type(size) is not int
            or size < 0
            or not all(
                isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)
                for value in hashes
            )
        ):
            raise RunError("Invalid platform provenance fields")
        evidence.append({key: record[key] for key in keys})
    return evidence


def _check_outputs(bundle: Path, outputs: tuple[PurePosixPath, ...]) -> None:
    actual: set[str] = set()
    for path in bundle.rglob("*"):
        if path.is_symlink():
            raise RunError("Symbolic link in generated outputs")
        if path.is_file():
            actual.add(path.relative_to(bundle).as_posix())
        elif not path.is_dir():
            raise RunError("Non-regular generated output")
    if actual != {path.as_posix() for path in outputs}:
        raise RunError("Generated files differ from declared outputs")


def run_experiment(
    root: Path,
    spec_path: str,
    destination: Path,
    *,
    timeout_seconds: int = 60,
    expected: dict[str, object] | None = None,
) -> dict[str, object]:
    """Execute a tracked analysis.py and publish a new, verified result bundle.

    The script receives --config, --output-dir, an optional --seed, and, for
    platform inputs, --inputs (a local SDK report). It must create exactly the
    declared outputs. Supplying expected requires a byte-equivalent manifest
    before publishing. This runs trusted code, not a security sandbox.
    """
    if type(timeout_seconds) is not int or timeout_seconds < 1:
        raise RunError("Timeout must be a positive integer")
    root = root.resolve()
    if destination.exists() or destination.is_symlink():
        raise RunError("Destination already exists")
    destination = destination.resolve()
    if destination == root or root in destination.parents:
        raise RunError("Destination must be outside the checkout")
    if not destination.parent.is_dir():
        raise RunError("Destination parent must exist")

    commit = _clean_commit(root)
    plan, outputs = prepare_run(root, spec_path, code_commit=commit)
    load_study(root / _pin_path(plan, "study"), root)
    entrypoint = _relative(spec_path).parent / "analysis.py"
    if entrypoint in outputs:
        raise RunError("Entrypoint cannot be an output")
    source = _fingerprint(root, entrypoint)
    input_keys = ["specification", "study", "dependency_lock", "configuration"]
    if plan["article_data"] is not None:
        input_keys.append("article_data")
    tracked = [_pin_path(plan, key) for key in input_keys]
    _git(root, "ls-files", "--error-unmatch", "--", *tracked, entrypoint.as_posix())

    with TemporaryDirectory(prefix="research-run-", dir=destination.parent) as temp:
        stage = Path(temp)
        bundle = stage / "bundle"
        output_dir = bundle / entrypoint.parent
        output_dir.mkdir(parents=True)
        command = [
            sys.executable,
            str(root / entrypoint),
            "--config",
            str(root / _pin_path(plan, "configuration")),
            "--output-dir",
            str(output_dir),
        ]
        if plan["seed"] is not None:
            command.extend(["--seed", str(plan["seed"])])
        retrieval = None
        if plan["article_data"] is not None:
            resolved = resolve_article_data(root / _pin_path(plan, "article_data"))
            contract = cast(dict[str, object], plan["article_data"])
            if resolved.report.get("contract_sha256") != contract["sha256"]:
                raise RunError("Resolved contract does not match the run specification")
            retrieval = _retrieval_evidence(resolved.retrieval)
            local_report = stage / "inputs.json"
            local_report.write_text(manifest_json(resolved.report), encoding="utf-8")
            command.extend(["--inputs", str(local_report)])

        try:
            subprocess.run(command, cwd=output_dir, check=True, timeout=timeout_seconds)
        except (OSError, subprocess.SubprocessError) as exc:
            raise RunError("Analysis execution failed") from exc

        _check_outputs(bundle, outputs)
        if _clean_commit(root) != commit or _fingerprint(root, entrypoint) != source:
            raise RunError("Source revision changed during execution")
        after, after_outputs = prepare_run(root, spec_path, code_commit=commit)
        if after != plan or after_outputs != outputs:
            raise RunError("Declared inputs changed during execution")
        evidence = capture_run(root, spec_path, code_commit=commit, output_root=bundle)
        manifest: dict[str, object] = {
            "schema_version": 1,
            "python_version": platform.python_version(),
            "entrypoint": source,
            "evidence": evidence,
            "retrieval": retrieval,
        }
        if expected is not None and manifest_json(manifest) != manifest_json(expected):
            raise RunError("Replay differs from expected evidence")
        (bundle / "manifest.json").write_text(manifest_json(manifest), encoding="utf-8")
        # Publish only a complete bundle, without touching any previous result.
        if destination.exists() or destination.is_symlink():
            raise RunError("Destination already exists")
        bundle.rename(destination)
    return manifest
