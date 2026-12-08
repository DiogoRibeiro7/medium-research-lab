"""Capture and verify the declared files behind a research run."""

import hashlib
import json
import re
from importlib.resources import files
from pathlib import Path, PurePosixPath
from typing import cast

from jsonschema import Draft202012Validator, ValidationError


class EvidenceError(ValueError):
    """Invalid run specification, missing file or mismatched evidence."""


# Restrict portable relative paths; never publish absolute paths or traverse links.
_SEGMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_COMMIT = re.compile(r"[0-9a-f]{40}")


def _relative(value: str) -> PurePosixPath:
    parts = value.split("/")
    if not all(_SEGMENT.fullmatch(part) for part in parts):
        raise EvidenceError(f"Invalid relative path: {value!r}")
    return PurePosixPath(value)


def _file(root: Path, relative: PurePosixPath) -> Path:
    path = root
    for part in relative.parts:
        path = path / part
        if path.is_symlink():
            raise EvidenceError(f"Symbolic link refused: {relative}")
    if not path.is_file():
        raise EvidenceError(f"Missing regular file: {relative}")
    return path


def _fingerprint(root: Path, relative: PurePosixPath) -> dict[str, object]:
    digest = hashlib.sha256()
    size = 0
    try:
        with _file(root, relative).open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
                size += len(block)
    except OSError as exc:
        raise EvidenceError(f"Cannot read file: {relative}") from exc
    return {"path": relative.as_posix(), "sha256": digest.hexdigest(), "size_bytes": size}


def _read_spec(root: Path, relative: PurePosixPath) -> tuple[dict[str, object], dict[str, object]]:
    """Validate the exact specification bytes that are fingerprinted."""
    try:
        payload = _file(root, relative).read_bytes()
        raw: object = json.loads(payload)
        schema = json.loads(
            files("medium_research").joinpath("schemas/run-v1.schema.json").read_text(
                encoding="utf-8"
            )
        )
        Draft202012Validator(schema).validate(raw)
    except (OSError, UnicodeError, ValueError, ValidationError) as exc:
        raise EvidenceError(f"Invalid run specification: {relative}") from exc
    data = cast(dict[str, object], raw)
    if type(data["schema_version"]) is not int or (
        data["seed"] is not None and type(data["seed"]) is not int
    ):
        raise EvidenceError("Run version and seed must be exact integers")
    pin: dict[str, object] = {
        "path": relative.as_posix(),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "size_bytes": len(payload),
    }
    return data, pin


def prepare_run(
    root: Path, spec_path: str, *, code_commit: str
) -> tuple[dict[str, object], tuple[PurePosixPath, ...]]:
    """Validate the run and fingerprint inputs before any outputs exist."""
    if not _COMMIT.fullmatch(code_commit):
        raise EvidenceError("A full lowercase source commit SHA is required")
    relative = _relative(spec_path)
    parts = relative.parts
    if (
        len(parts) not in (4, 6)
        or parts[0] != "studies"
        or parts[-1] != "run.json"
        or (len(parts) == 6 and parts[3] != "parts")
    ):
        raise EvidenceError("Expected a study or part run.json path")
    spec, spec_pin = _read_spec(root, relative)
    study_id = cast(str, spec["study_id"])
    analysis_id = cast(str, spec["analysis_id"])
    if (
        parts[2] != study_id
        or (len(parts) == 4 and analysis_id != study_id)
        or (len(parts) == 6 and parts[4] != analysis_id)
    ):
        raise EvidenceError("Run specification path does not match study and analysis IDs")

    directory = relative.parent
    config = directory / _relative(cast(str, spec["configuration"]))
    contract_value = cast(str | None, spec["article_data"])
    contract = directory / _relative(contract_value) if contract_value is not None else None
    outputs = [directory / _relative(path) for path in cast(list[str], spec["outputs"])]
    lock = PurePosixPath("poetry.lock")
    study = PurePosixPath(*parts[:3]) / "study.json"
    inputs = [relative, study, lock, config]
    if contract is not None:
        inputs.append(contract)
    declared = [*inputs, *outputs]
    if len(set(declared)) != len(declared):
        raise EvidenceError("Input and output paths must be distinct")

    manifest: dict[str, object] = {
        "schema_version": 1,
        "study_id": study_id,
        "analysis_id": analysis_id,
        "code_commit": code_commit,
        "data_mode": spec["data_mode"],
        "seed": spec["seed"],
        "specification": spec_pin,
        "study": _fingerprint(root, study),
        "dependency_lock": _fingerprint(root, lock),
        "configuration": _fingerprint(root, config),
        "article_data": _fingerprint(root, contract) if contract is not None else None,
    }
    return manifest, tuple(sorted(outputs))


def capture_run(
    root: Path, spec_path: str, *, code_commit: str, output_root: Path | None = None
) -> dict[str, object]:
    """Fingerprint declared inputs and outputs, optionally from a separate output tree.

    The caller supplies the source commit. This function does not inspect Git,
    execute analysis, verify platform cache contents, or prove seed usage.
    """
    manifest, outputs = prepare_run(root, spec_path, code_commit=code_commit)
    source = root if output_root is None else output_root
    return manifest | {"outputs": [_fingerprint(source, path) for path in outputs]}


def manifest_json(manifest: dict[str, object]) -> str:
    """Serialize an evidence manifest deterministically, without timestamps."""
    return json.dumps(manifest, sort_keys=True, indent=2, allow_nan=False) + "\n"


def verify_run(
    root: Path, manifest: dict[str, object], *, output_root: Path | None = None
) -> None:
    """Recompute the evidence against current files; fail on any difference."""
    spec = manifest.get("specification")
    commit = manifest.get("code_commit")
    if not isinstance(spec, dict) or not isinstance(commit, str):
        raise EvidenceError("Invalid evidence manifest")
    path = spec.get("path")
    if not isinstance(path, str):
        raise EvidenceError("Invalid evidence specification path")
    actual = capture_run(root, path, code_commit=commit, output_root=output_root)
    if manifest_json(actual) != manifest_json(manifest):
        raise EvidenceError("Evidence manifest does not match declared files")
