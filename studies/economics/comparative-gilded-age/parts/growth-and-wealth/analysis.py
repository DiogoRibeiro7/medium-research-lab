"""Descriptive comparisons of historical GDP growth and top-decile wealth shares."""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import cast

Key = tuple[str, int]
Record = Mapping[str, object]
Row = dict[str, object]

COLUMNS = {
    "maddison": ("countrycode", "country", "year", "gdppc"),
    "wealth": ("ccode", "country_name", "year", "wealth_top10_percent", "source_row"),
}


def integer(value: object, field: str) -> int:
    """Reject booleans and implicit truncation."""
    if type(value) is not int:
        raise ValueError(f"{field} must be an integer")
    return cast(int, value)


def text(value: object, field: str) -> str:
    """Require a nonempty string without coercing identifiers."""
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError(f"{field} must be a nonempty, trimmed string")
    return value


def mapping(value: object) -> Record:
    """Require an object with string field names."""
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise ValueError("Expected a JSON object")
    return cast(Record, value)


def number(value: object, *, wealth: bool) -> float | None:
    """Preserve null GDP and require finite, physically meaningful measures."""
    if value is None:
        if wealth:
            raise ValueError("A retained wealth estimate cannot be null")
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Expected a numeric measure")
    result = float(value)
    if not math.isfinite(result) or (not 0 <= result <= 100 if wealth else result <= 0):
        raise ValueError("Measure outside its valid range")
    return result


@dataclass(frozen=True)
class Country:
    """Explicit cross-source identifier mapping, not geographic harmonisation."""

    code: str
    wealth_code: str
    name: str
    primary: bool


@dataclass(frozen=True)
class Design:
    """Predeclared common-window rules."""

    start: int
    end: int
    tolerance: int
    context_year: int
    countries: tuple[Country, ...]

    @classmethod
    def from_config(cls, config: Record) -> Design:
        """Validate the fixed sample and period settings."""
        start = integer(config["start"], "start")
        end = integer(config["end"], "end")
        tolerance = integer(config["tolerance"], "tolerance")
        context = integer(config["context_year"], "context_year")
        if not (0 <= tolerance <= 5 and 0 < start - tolerance < end < context):
            raise ValueError("Invalid benchmark design")
        if start + tolerance >= end - tolerance:
            raise ValueError("Overlapping benchmark windows")
        values = config["countries"]
        if not isinstance(values, list) or not values:
            raise ValueError("Expected country mappings")
        countries = []
        for raw in values:
            row = mapping(raw)
            primary = row["primary"]
            if not isinstance(primary, bool):
                raise ValueError("primary must be boolean")
            countries.append(
                Country(
                    text(row["code"], "code"),
                    text(row["wealth_code"], "wealth_code"),
                    text(row["name"], "name"),
                    primary,
                )
            )
        for field in ("code", "wealth_code", "name"):
            if len({getattr(country, field) for country in countries}) != len(countries):
                raise ValueError(f"Duplicate country {field}")
        if sum(country.primary for country in countries) < 2:
            raise ValueError("At least two primary countries are required")
        return cls(start, end, tolerance, context, tuple(countries))


@dataclass(frozen=True)
class Panel:
    """Separate input series; the absence of a key is not a zero."""

    gdp: dict[Key, float | None]
    wealth: dict[Key, float]
    wealth_rows: dict[Key, int]
    gdp_names: dict[Key, str]

    def complete(self, code: str, year: int) -> bool:
        """Both measures must be present in the exact same country-year."""
        return self.gdp.get((code, year)) is not None and (code, year) in self.wealth


def build_panel(design: Design, gdp: Iterable[Record], wealth: Iterable[Record]) -> Panel:
    """Filter the declared countries and years; refuse duplicate source keys."""
    codes = {country.code for country in design.countries}
    crosswalk = {country.wealth_code: country for country in design.countries}
    panel = Panel({}, {}, {}, {})
    first = design.start - design.tolerance
    last = max(design.end + design.tolerance, design.context_year)
    for row in gdp:
        code = text(row["countrycode"], "countrycode")
        if code not in codes:
            continue
        year = integer(row["year"], "year")
        if not first <= year <= last:
            continue
        key = code, year
        if key in panel.gdp:
            raise ValueError(f"Duplicate GDP key: {key}")
        panel.gdp[key] = number(row["gdppc"], wealth=False)
        panel.gdp_names[key] = text(row["country"], "country")
    for row in wealth:
        source_code = text(row["ccode"], "ccode")
        if source_code not in crosswalk:
            continue
        country = crosswalk[source_code]
        if text(row["country_name"], "country_name") != country.name:
            raise ValueError(f"Wealth country mapping mismatch: {source_code}")
        year = integer(row["year"], "year")
        if not first <= year <= last:
            continue
        key = country.code, year
        if key in panel.wealth:
            raise ValueError(f"Duplicate wealth key: {key}")
        value = number(row["wealth_top10_percent"], wealth=True)
        assert value is not None
        source_row = integer(row["source_row"], "source_row")
        if source_row <= 0:
            raise ValueError("Invalid source row")
        panel.wealth[key] = value
        panel.wealth_rows[key] = source_row
    return panel


def common_windows(design: Design, panel: Panel) -> list[tuple[int, int]]:
    """Rank complete common intervals without changing the primary sample."""
    primary = [country.code for country in design.countries if country.primary]
    starts = range(design.start - design.tolerance, design.start + design.tolerance + 1)
    ends = range(
        design.end - design.tolerance,
        min(design.end + design.tolerance + 1, design.context_year),
    )
    candidates = [
        (a, b)
        for a in starts
        for b in ends
        if a < b and all(panel.complete(code, a) and panel.complete(code, b) for code in primary)
    ]
    return sorted(
        candidates,
        key=lambda pair: (
            abs(pair[0] - design.start) + abs(pair[1] - design.end),
            pair[0],
            pair[1],
        ),
    )


def coverage(design: Design, panel: Panel) -> list[Row]:
    """Expose gaps and source identifiers, including the 1913 context."""
    rows: list[Row] = []
    for country in design.countries:
        for year in range(design.start - design.tolerance, design.context_year + 1):
            key = country.code, year
            value = panel.gdp.get(key)
            share = panel.wealth.get(key)
            rows.append(
                {
                    "countrycode": country.code,
                    "country": country.name,
                    "maddison_country": panel.gdp_names.get(key),
                    "wealth_code": country.wealth_code,
                    "primary": country.primary,
                    "year": year,
                    "gdppc": value,
                    "wealth_top10_percent": share,
                    "gdp_present": value is not None,
                    "wealth_present": share is not None,
                    "wealth_source_row": panel.wealth_rows.get(key),
                }
            )
    return rows


def compare(design: Design, panel: Panel, windows: Sequence[tuple[int, int]]) -> list[Row]:
    """Compute only aligned endpoints, reporting missing contextual cases explicitly."""
    rows: list[Row] = []
    for rank, (start, end) in enumerate(windows):
        for country in design.countries:
            row: Row = {
                "window": "primary" if rank == 0 else "sensitivity",
                "countrycode": country.code,
                "country": country.name,
                "primary_country": country.primary,
                "start_year": start,
                "end_year": end,
                "interval_years": end - start,
                "status": "insufficient_coverage",
                "gdppc_start": panel.gdp.get((country.code, start)),
                "gdppc_end": panel.gdp.get((country.code, end)),
                "wealth_start": panel.wealth.get((country.code, start)),
                "wealth_end": panel.wealth.get((country.code, end)),
                "gdp_growth_percent": None,
                "gdp_annualised_percent": None,
                "wealth_change_pp": None,
            }
            if panel.complete(country.code, start) and panel.complete(country.code, end):
                first = panel.gdp[country.code, start]
                last = panel.gdp[country.code, end]
                assert first is not None and last is not None
                ratio = last / first
                row.update(
                    status="complete",
                    gdp_growth_percent=100.0 * (ratio - 1.0),
                    gdp_annualised_percent=100.0 * (ratio ** (1.0 / (end - start)) - 1.0),
                    wealth_change_pp=(
                        panel.wealth[country.code, end] - panel.wealth[country.code, start]
                    ),
                )
            rows.append(row)
    return rows


COVERAGE_FIELDS = (
    "countrycode",
    "country",
    "maddison_country",
    "wealth_code",
    "primary",
    "year",
    "gdppc",
    "wealth_top10_percent",
    "gdp_present",
    "wealth_present",
    "wealth_source_row",
)
COMPARISON_FIELDS = (
    "window",
    "countrycode",
    "country",
    "primary_country",
    "start_year",
    "end_year",
    "interval_years",
    "status",
    "gdppc_start",
    "gdppc_end",
    "wealth_start",
    "wealth_end",
    "gdp_growth_percent",
    "gdp_annualised_percent",
    "wealth_change_pp",
)


def write_csv(path: Path, fields: Sequence[str], rows: Iterable[Row]) -> None:
    """Use a stable header even when there are no complete comparisons."""
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_results(design: Design, panel: Panel, output: Path) -> None:
    """Emit the declared numerical evidence and explicitly label incomplete coverage."""
    destination = output / "results"
    destination.mkdir(parents=True, exist_ok=True)
    windows = common_windows(design, panel)
    rows = compare(design, panel, windows)
    write_csv(destination / "coverage.csv", COVERAGE_FIELDS, coverage(design, panel))
    write_csv(destination / "comparisons.csv", COMPARISON_FIELDS, rows)
    summary = {
        "status": "complete" if windows else "insufficient_common_coverage",
        "target_years": [design.start, design.end],
        "primary_window": windows[0] if windows else None,
        "candidate_windows": windows,
        "primary_countries": [c.code for c in design.countries if c.primary],
        "contextual_countries": [c.code for c in design.countries if not c.primary],
        "context_year": design.context_year,
        "comparison_rows": len(rows),
        "complete_rows": sum(row["status"] == "complete" for row in rows),
        "gdp_unit": "2011 international dollars per person",
        "wealth_unit": "percent of wealth held by the richest 10%",
        "wealth_change_unit": "percentage points",
        "inference": "descriptive only; upstream reconstructed estimates; no new imputation",
    }
    (destination / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )


def read_inputs(report_path: Path) -> dict[str, list[Row]]:
    """Consume only the runner's verified offline input report."""
    report = mapping(json.loads(report_path.read_text(encoding="utf-8")))
    datasets = mapping(report["datasets"])
    if set(datasets) != set(COLUMNS):
        raise ValueError("Unexpected input contract aliases")
    parquet = import_module("pyarrow.parquet")
    records: dict[str, list[Row]] = {}
    for name, columns in COLUMNS.items():
        entry = mapping(datasets[name])
        if entry["selected_columns"] != list(columns):
            raise ValueError(f"Unexpected selected columns: {name}")
        table = parquet.read_table(Path(text(entry["path"], "path")), columns=list(columns))
        records[name] = cast(list[Row], table.to_pylist())
    return records


def main() -> int:
    """Run the deterministic, platform-only analysis."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    design = Design.from_config(mapping(json.loads(args.config.read_text(encoding="utf-8"))))
    inputs = read_inputs(args.inputs)
    panel = build_panel(design, inputs["maddison"], inputs["wealth"])
    write_results(design, panel, args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
