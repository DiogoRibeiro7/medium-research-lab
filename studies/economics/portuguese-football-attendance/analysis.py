"""Matched host-season attendance comparisons; no provider access."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import itertools
import json
import re
import statistics
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

SOURCE_SHA256 = "142561989017d379bcf9e72bad0b87e0996bae0e7b710ebb3def9255f464c741"
SOURCE_BYTES = 4_995_595
CLUBS = {294: "Benfica", 720: "Porto", 336: "Sporting"}
SEASONS = tuple(range(2016, 2026))
PRIMARY = tuple(s for s in SEASONS if s not in (2019, 2020))
MISSING_COUNTS = dict(zip(SEASONS, (0, 0, 0, 90, 301, 1, 0, 0, 1, 0), strict=True))
MISSING = {"", "na", "n/a", "nan", "null"}


@dataclass(frozen=True)
class Match:
    """One league match with the provider's recorded attendance or missing."""

    game_id: int
    season: int
    home: int
    away: int
    attendance: int | None


@dataclass(frozen=True)
class HostBlock:
    """A complete visitor triad and, optionally, a complete other-visitor baseline."""

    season: int
    home: int
    counts: tuple[int, int, int]
    baseline: float | None


def integer(value: str) -> int:
    """Accept nonnegative integers and integral decimal CSV representations."""
    value = value.strip()
    if not re.fullmatch(r"[0-9]+(?:\.0+)?", value):
        raise ValueError(f"Invalid integer: {value!r}")
    return int(value.split(".")[0])


def attendance_value(value: str) -> int | None:
    """Do not convert absent attendance to a recorded zero."""
    return None if value.strip().lower() in MISSING else integer(value)


def validate_schedule(matches: Sequence[Match]) -> None:
    """Enforce the previously verified population, identities and missingness."""
    grouped: dict[int, list[Match]] = defaultdict(list)
    ids: set[int] = set()
    for match in matches:
        if match.season not in SEASONS or match.game_id in ids or match.home == match.away:
            raise ValueError("Invalid season or duplicate/invalid game")
        ids.add(match.game_id)
        grouped[match.season].append(match)
    for season in SEASONS:
        rows = grouped[season]
        teams = {team for m in rows for team in (m.home, m.away)}
        pairs = {(m.home, m.away) for m in rows}
        expected = {(h, a) for h in teams for a in teams if h != a}
        if (
            len(teams) != 18
            or not CLUBS.keys() <= teams
            or len(rows) != 306
            or pairs != expected
        ):
            raise ValueError(f"Incomplete or invalid league schedule: {season}")
        if sum(m.attendance is None for m in rows) != MISSING_COUNTS[season]:
            raise ValueError(f"Attendance coverage differs from verified receipt: {season}")
        if any(m.attendance is not None and m.attendance <= 0 for m in rows):
            raise ValueError(f"Unexpected nonpositive attendance in verified source: {season}")


def load_matches(path: Path) -> list[Match]:
    """Read an explicitly supplied, independently pinned local gzip CSV."""
    if path.stat().st_size != SOURCE_BYTES:
        raise ValueError("Source size differs from verified receipt")
    with path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    if digest != SOURCE_SHA256:
        raise ValueError("Source SHA-256 mismatch")
    rows: list[Match] = []
    required = {
        "game_id", "competition_id", "season", "home_club_id", "away_club_id", "attendance"
    }
    with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        headers = reader.fieldnames or []
        if not required <= set(headers) or len(headers) != len(set(headers)):
            raise ValueError("Source schema is missing required or contains duplicate columns")
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"Malformed source row: {reader.line_num}")
            if row["competition_id"] != "PO1":
                continue
            season = integer(row["season"])
            if season not in SEASONS:
                continue
            rows.append(Match(
                integer(row["game_id"]), season, integer(row["home_club_id"]),
                integer(row["away_club_id"]), attendance_value(row["attendance"]),
            ))
    validate_schedule(rows)
    return rows


def complete_blocks(matches: Sequence[Match]) -> list[HostBlock]:
    """Match all three visitors at each non-big-three home club and season."""
    by_host: dict[tuple[int, int], dict[int, int | None]] = defaultdict(dict)
    for match in matches:
        if match.home in CLUBS:
            continue
        visitors = by_host[(match.season, match.home)]
        if match.away in visitors:
            raise ValueError("Duplicate directed fixture within host-season")
        visitors[match.away] = match.attendance
    result: list[HostBlock] = []
    for (season, home), visitors in sorted(by_host.items()):
        benfica, porto, sporting = (visitors.get(club) for club in CLUBS)
        if benfica is None or porto is None or sporting is None:
            continue
        others = [count for club, count in visitors.items() if club not in CLUBS]
        observed = [count for count in others if count is not None]
        baseline = float(statistics.mean(observed)) if len(others) == len(observed) == 14 else None
        result.append(HostBlock(season, home, (benfica, porto, sporting), baseline))
    return result


def average(values: Sequence[int | float]) -> float | None:
    """Return no estimate for an empty comparison sample."""
    return float(statistics.mean(values)) if values else None


def summarize(blocks: Sequence[HostBlock], seasons: Sequence[int]) -> dict[str, object]:
    """Aggregate balanced triads; baseline contrasts use a shared complete subset."""
    selected = [block for block in blocks if block.season in seasons]
    baseline_blocks = [block for block in selected if block.baseline is not None]
    names = tuple(CLUBS.values())
    clubs: dict[str, object] = {}
    for i, name in enumerate(names):
        counts = [block.counts[i] for block in selected]
        increments = [
            block.counts[i] - block.baseline
            for block in baseline_blocks if block.baseline is not None
        ]
        clubs[name] = {
            "total": sum(counts) if counts else None,
            "mean": average(counts),
            "median": float(statistics.median(counts)) if counts else None,
            "outright_highest": sum(
                all(block.counts[i] > block.counts[j] for j in range(3) if j != i)
                for block in selected
            ),
            "tied_highest": sum(
                block.counts[i] == max(block.counts)
                and block.counts.count(block.counts[i]) > 1 for block in selected
            ),
            "mean_increment_above_other_visitors": average(increments),
        }
    comparisons: list[dict[str, object]] = []
    for i, j in itertools.combinations(range(3), 2):
        differences = [block.counts[i] - block.counts[j] for block in selected]
        comparisons.append({
            "first": names[i],
            "second": names[j],
            "mean_difference": average(differences),
            "median_difference": float(statistics.median(differences)) if differences else None,
            "first_higher": sum(d > 0 for d in differences),
            "second_higher": sum(d < 0 for d in differences),
            "ties": differences.count(0),
        })
    return {
        "seasons": list(seasons),
        "expected_host_seasons": 15 * len(seasons),
        "matched_host_seasons": len(selected),
        "baseline_complete_host_seasons": len(baseline_blocks),
        "clubs": clubs,
        "pairwise": comparisons,
    }


def main() -> None:
    """Write aggregate evidence only; never fetch data or overwrite an existing output."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    matches = load_matches(args.input)
    blocks = complete_blocks(matches)
    evidence = {
        "schema_version": 1,
        "source_sha256": SOURCE_SHA256,
        "source_bytes": SOURCE_BYTES,
        "primary": summarize(blocks, PRIMARY),
        "sensitivity_excluding_2021": summarize(blocks, [s for s in PRIMARY if s != 2021]),
        "by_season": [summarize(blocks, [s]) for s in SEASONS],
    }
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(evidence, handle, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    main()
