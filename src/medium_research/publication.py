"""Prepare reviewed publication assets from matching local research bundles."""

import json
import re
import shutil
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import cast

from medium_research.execution import (
    EvidenceError,
    _file,
    _fingerprint,
    _relative,
    manifest_json,
    prepare_run,
    verify_run,
)
from medium_research.runner import _check_outputs, _clean_commit, _git, _pin_path


class PublicationError(EvidenceError):
    """The selected research evidence is not ready for handoff."""


def _read_manifest(bundle: Path) -> dict[str, object]:
    """Accept only the portable fields written by the experiment runner."""
    raw: object = json.loads(_file(bundle, PurePosixPath("manifest.json")).read_bytes())
    if not isinstance(raw, dict) or set(raw) != {
        "schema_version", "python_version", "entrypoint", "evidence", "retrieval"
    }:
        raise PublicationError("Invalid runner manifest fields")
    version = raw["python_version"]
    if (
        type(raw["schema_version"]) is not int
        or raw["schema_version"] != 1
        or not isinstance(version, str)
        or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version)
    ):
        raise PublicationError("Invalid runner manifest version")
    return cast(dict[str, object], raw)


def _check_retrieval(root: Path, plan: dict[str, object], retrieval: object) -> None:
    """Check that portable platform records agree with the declared dataset pins."""
    if plan["data_mode"] != "platform":
        if retrieval is not None:
            raise PublicationError("Unexpected retrieval records for a non-platform run")
        return
    if not isinstance(retrieval, list) or not retrieval:
        raise PublicationError("Missing platform provenance")
    keys = {"dataset_id", "catalog_sha256", "artifact_sha256", "size_bytes"}
    pins: set[tuple[str, str, str]] = set()
    for record in retrieval:
        if not isinstance(record, dict) or set(record) != keys:
            raise PublicationError("Unexpected platform provenance fields")
        name, catalogue, artifact = (
            record["dataset_id"], record["catalog_sha256"], record["artifact_sha256"]
        )
        size = record["size_bytes"]
        if (
            not isinstance(name, str)
            or not re.fullmatch(r"[a-z0-9_-]+\.[a-z0-9_-]+", name)
            or not isinstance(catalogue, str)
            or not re.fullmatch(r"[0-9a-f]{64}", catalogue)
            or not isinstance(artifact, str)
            or not re.fullmatch(r"[0-9a-f]{64}", artifact)
            or type(size) is not int
            or size < 0
        ):
            raise PublicationError("Invalid platform provenance")
        pins.add((name, catalogue, artifact))
    contract = json.loads(_file(root, _relative(_pin_path(plan, "article_data"))).read_bytes())
    try:
        expected = {
            (item["dataset_id"], item["catalog_sha256"], item["parquet_sha256"])
            for item in contract["datasets"]
        }
    except (KeyError, TypeError) as exc:
        raise PublicationError("Invalid article data pins") from exc
    if pins != expected:
        raise PublicationError("Platform provenance differs from article data pins")


def prepare_publication(
    root: Path,
    bundle: Path,
    replay: Path,
    destination: Path,
    *,
    include: Sequence[str],
) -> Path:
    """Stage selected run-relative outputs and their immutable source references.

    Compare both complete bundles to the recorded clean checkout. Require an
    explicit allowlist, flatten asset names for release upload, and never write
    to the source or previous bundles. The caller reviews content and rights;
    this is a local handoff, not a publisher or an independent execution proof.
    """
    root = root.resolve()
    if any(path.is_symlink() or not path.is_dir() for path in (bundle, replay)):
        raise PublicationError("Both input bundles must be regular directories")
    bundle, replay = bundle.resolve(), replay.resolve()
    if bundle == replay or bundle in replay.parents or replay in bundle.parents:
        raise PublicationError("Use two separate run and replay bundles")
    if destination.exists() or destination.is_symlink():
        raise PublicationError("Destination already exists")
    destination = destination.resolve()
    if any(
        parent == destination or parent in destination.parents
        for parent in (root, bundle, replay)
    ):
        raise PublicationError("Destination must be outside the checkout and input bundles")
    if not destination.parent.is_dir():
        raise PublicationError("Destination parent must exist")

    commit = _clean_commit(root)
    manifest = _read_manifest(bundle)
    if manifest_json(manifest) != manifest_json(_read_manifest(replay)):
        raise PublicationError("Run and replay manifests differ")
    raw = manifest["evidence"]
    if not isinstance(raw, dict) or raw.get("code_commit") != commit:
        raise PublicationError("Evidence source commit differs from checkout")
    evidence = cast(dict[str, object], raw)
    specification = evidence.get("specification")
    if not isinstance(specification, dict) or not isinstance(specification.get("path"), str):
        raise PublicationError("Invalid run specification reference")
    spec_path = specification["path"]
    plan, outputs = prepare_run(root, spec_path, code_commit=commit)
    directory = _relative(spec_path).parent
    entrypoint = directory / "analysis.py"
    if manifest["entrypoint"] != _fingerprint(root, entrypoint):
        raise PublicationError("Entrypoint fingerprint differs from checkout")
    keys = ["specification", "study", "configuration", "dependency_lock"]
    if plan["article_data"] is not None:
        keys.append("article_data")
    _git(
        root, "ls-files", "--error-unmatch", "--",
        *(_pin_path(plan, key) for key in keys), entrypoint.as_posix(),
    )
    for source in (bundle, replay):
        _check_outputs(source, (*outputs, PurePosixPath("manifest.json")))
        verify_run(root, evidence, output_root=source)
    _check_retrieval(root, plan, manifest["retrieval"])

    selected = [directory / _relative(path) for path in include]
    if not selected or len(set(selected)) != len(selected) or not set(selected) <= set(outputs):
        raise PublicationError("Select distinct declared outputs explicitly")
    pins = {pin["path"]: pin for pin in cast(list[dict[str, object]], evidence["outputs"])}
    with TemporaryDirectory(prefix="publication-", dir=destination.parent) as temp:
        stage = Path(temp) / "assets"
        stage.mkdir()
        artifacts: list[dict[str, object]] = []
        names: set[str] = set()
        for path in sorted(selected):
            name = "asset--" + path.relative_to(directory).as_posix().replace("/", "--")
            if name.casefold() in names or len(name) > 200:
                raise PublicationError("Publication asset names collide or are too long")
            names.add(name.casefold())
            shutil.copyfile(_file(bundle, path), stage / name)
            copied = _fingerprint(stage, PurePosixPath(name))
            if copied != pins[path.as_posix()] | {"path": name}:
                raise PublicationError("Output changed while preparing publication")
            artifacts.append({**copied, "source_path": path.as_posix()})

        (stage / "run-manifest.json").write_bytes(manifest_json(manifest).encode("utf-8"))
        index: dict[str, object] = {
            "schema_version": 1,
            "study_id": plan["study_id"],
            "analysis_id": plan["analysis_id"],
            "source_commit": commit,
            "run_specification": spec_path,
            "run_manifest": _fingerprint(stage, PurePosixPath("run-manifest.json")),
            "artifacts": artifacts,
        }
        (stage / "publication.json").write_bytes(manifest_json(index).encode("utf-8"))
        if _clean_commit(root) != commit or destination.exists() or destination.is_symlink():
            raise PublicationError("Checkout or destination changed during handoff")
        stage.rename(destination)
    return destination
