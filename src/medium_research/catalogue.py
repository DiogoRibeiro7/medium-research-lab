"""Discover and validate study metadata without accessing research data."""

import json
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import cast

from jsonschema import Draft202012Validator, ValidationError


class CatalogueError(ValueError):
    """Invalid study metadata or repository layout."""


@dataclass(frozen=True, slots=True)
class Study:
    """Validated catalogue entry, independent of the study's implementation."""

    id: str
    domain: str
    title: str
    status: str
    path: str


def study_validator() -> Draft202012Validator:
    """Load the authoritative, packaged JSON schema."""
    schema = json.loads(
        files("medium_research").joinpath("schemas/study-v1.schema.json").read_text(
            encoding="utf-8"
        )
    )
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def load_study(path: Path, root: Path) -> Study:
    """Validate one manifest and enforce its domain/study directory identity."""
    relative = path.relative_to(root)
    try:
        raw: object = json.loads(path.read_text(encoding="utf-8"))
        study_validator().validate(raw)
    except (OSError, UnicodeError, ValueError, ValidationError) as exc:
        raise CatalogueError(f"{relative}: {exc}") from exc

    # The schema establishes the field types before we construct the entry.
    data = cast(dict[str, object], raw)
    domain = cast(str, data["domain"])
    identifier = cast(str, data["id"])
    expected = Path("studies") / domain / identifier / "study.json"
    if relative != expected:
        raise CatalogueError(f"{relative}: expected {expected}")
    return Study(
        identifier, domain, cast(str, data["title"]), cast(str, data["status"]), relative.as_posix()
    )


def discover(root: Path) -> tuple[Study, ...]:
    """Return a deterministic catalogue; reject missing or duplicate manifests."""
    studies = root / "studies"
    if not studies.is_dir():
        raise CatalogueError(f"Missing studies directory: {studies}")

    entries: list[Study] = []
    identifiers: set[str] = set()
    for domain in sorted(studies.iterdir()):
        if not domain.is_dir() or domain.name.startswith("."):
            continue
        for folder in sorted(domain.iterdir()):
            if not folder.is_dir() or folder.name.startswith("."):
                continue
            manifest = folder / "study.json"
            if not manifest.is_file():
                raise CatalogueError(f"Missing study manifest: {manifest.relative_to(root)}")
            entry = load_study(manifest, root)
            if entry.id in identifiers:
                raise CatalogueError(f"Duplicate study id: {entry.id}")
            identifiers.add(entry.id)
            entries.append(entry)
    return tuple(entries)
