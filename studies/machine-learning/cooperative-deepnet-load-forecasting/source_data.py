"""Validate materialised Energy-Charts files and construct the hourly UTC panel."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from itertools import pairwise
from math import isfinite
from pathlib import Path
from typing import NamedTuple

COUNTRIES = ("FR", "ES", "IT", "DE")
YEARS = range(2016, 2026)
HOUR = 3600
REGISTRY_COMMIT = "bc1ef7e02e1e6c678c0c55aa26c6d9b84abaeb4b"
DATASET = "energy-charts-public-power-fr-es-it-de-2016-2025-2026-12-07"
Panel = dict[str, dict[int, float | None]]


class HourlySeries(NamedTuple):
    """Hourly power means, with explicit missing values and source audit."""

    first: int
    values: tuple[float | None, ...]
    cadence_seconds: int
    invalid_source_rows: int


def normalize_hourly(
    timestamps: Sequence[int], load: Sequence[object]
) -> HourlySeries:
    """Average full UTC hourly intervals; never stretch or impute observations.

    The reviewed source files have a single regular 15-minute or hourly grid.
    Reject a different or irregular cadence for explicit review.
    """
    if len(timestamps) < 2 or len(timestamps) != len(load):
        raise ValueError("load and timestamp lengths disagree or are insufficient")
    if any(type(timestamp) is not int for timestamp in timestamps):
        raise ValueError("expected integer Unix seconds")
    cadence = timestamps[1] - timestamps[0]
    if cadence not in (900, HOUR):
        raise ValueError("unsupported source cadence")
    if any(b - a != cadence for a, b in pairwise(timestamps)):
        raise ValueError("source timestamps are not regularly spaced")
    # Annual files have hour-aligned local-midnight boundaries in UTC.
    if timestamps[0] % HOUR or (timestamps[-1] + cadence) % HOUR:
        raise ValueError("source does not span whole UTC hours")
    per_hour = HOUR // cadence
    values: list[float | None] = []
    invalid = 0
    for start in range(0, len(load), per_hour):
        valid: list[float] = []
        for value in load[start : start + per_hour]:
            if (
                isinstance(value, (float, int))
                and not isinstance(value, bool)
                and isfinite(value)
                and value >= 0
            ):
                valid.append(float(value))
            else:
                invalid += 1
        values.append(sum(valid) / per_hour if len(valid) == per_hour else None)
    return HourlySeries(timestamps[0], tuple(values), cadence, invalid)


def decode_source(payload: bytes) -> HourlySeries:
    """Select the uniquely named actual Load series from the pinned response."""
    source = json.loads(payload)
    if not isinstance(source, dict) or source.get("deprecated") is True:
        raise ValueError("unexpected or deprecated Energy-Charts response")
    if source.get("license") is not None or source.get("licence") is not None:
        raise ValueError("explicit response licence requires separate review")
    timestamps = source.get("unix_seconds")
    types = source.get("production_types")
    if not isinstance(timestamps, list) or not isinstance(types, list):
        raise ValueError("Energy-Charts timestamps or production types missing")
    matches = [
        item.get("data") for item in types
        if isinstance(item, dict) and item.get("name") == "Load"
    ]
    if len(matches) != 1 or not isinstance(matches[0], list):
        raise ValueError("expected exactly one actual Load series")
    return normalize_hourly(timestamps, matches[0])


def add_series(series: dict[int, float | None], hourly: HourlySeries) -> None:
    """Reject overlapping files instead of silently choosing one vintage."""
    for index, value in enumerate(hourly.values):
        timestamp = hourly.first + index * HOUR
        if timestamp in series:
            raise ValueError("overlapping hourly source files")
        series[timestamp] = value


def load_materialised_panel(
    contract_path: Path, workspace: Path
) -> tuple[Panel, list[dict[str, object]]]:
    """Read the exact contract previously materialised by the access SDK.

    Verification is repeated on the same bytes passed to the parser, so a
    stale or subsequently changed workspace file cannot enter the analysis.
    This function performs no network access and has no acquisition fallback.
    """
    contract = json.loads(contract_path.read_bytes())
    if contract.get("commit") != REGISTRY_COMMIT or contract.get("dataset") != DATASET:
        raise ValueError("unexpected registry identity")
    target = workspace / contract["target"]
    entries = {item["path"]: item for item in contract["files"]}
    expected = {
        f"raw/ec/ec_power_{country.lower()}_{year}.json"
        for country in COUNTRIES for year in YEARS
    }
    if set(entries) != expected or len(contract["files"]) != len(expected):
        raise ValueError("contract must name all 40 unique country-year files")
    panel: Panel = {country: {} for country in COUNTRIES}
    audit: list[dict[str, object]] = []
    for year in YEARS:
        for country in COUNTRIES:
            name = f"raw/ec/ec_power_{country.lower()}_{year}.json"
            item = entries[name]
            payload = (target / name).read_bytes()
            if len(payload) != item["bytes"] or hashlib.sha256(payload).hexdigest() != item[
                "sha256"
            ]:
                raise ValueError(f"source identity mismatch: {name}")
            hourly = decode_source(payload)
            add_series(panel[country], hourly)
            audit.append({
                "country": country,
                "year": year,
                "cadence_seconds": hourly.cadence_seconds,
                "invalid_source_rows": hourly.invalid_source_rows,
                "complete_hours": sum(value is not None for value in hourly.values),
                "missing_hours": hourly.values.count(None),
                "first_timestamp": hourly.first,
                "last_timestamp": (
                    hourly.first + len(hourly.values) * HOUR - hourly.cadence_seconds
                ),
                "sha256": item["sha256"],
                "bytes": len(payload),
            })
    return panel, audit
