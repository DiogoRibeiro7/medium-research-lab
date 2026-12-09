"""Part 5 preparation: aggregate DGFiP DVF files into residential sales by month.

DVF (Demandes de valeurs foncières) lists every sale recorded from notarial deeds
over five years, one row per disposition, parcel and premises. It contains personal
data: DGFiP requires that its use does not allow the re-identification of the
persons concerned and that reuse is not indexed by external search engines. This
script therefore reads the zipped yearly files from a private folder, checks
their checksums against the study configuration, and writes only an aggregate:
one row per département, deed month, nature of sale and type of dwelling. Price
statistics are left blank for cells with fewer than ``MIN_PRICE_CELL`` sales.

A sale is rebuilt by grouping rows on département, commune, deed date, nature,
price and disposition number. It is kept when it holds exactly one dwelling
(house or flat), possibly with outbuildings or land, no commercial or industrial
premises, a positive price and a positive built area. The script uses only the
standard library so that it runs on a bare hosted runner.

    python -I prepare.py --config config.json --dvf-root /private/dvf --output-dir out
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import zipfile
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

MIN_PRICE_CELL = 11
PRICE_PER_M2_BOUNDS = (100.0, 50_000.0)
NATURES = {"Vente": "sale", "Vente en l'état futur d'achèvement": "vefa"}
DWELLING_TYPES = {"1": "house", "2": "flat"}
COMMERCIAL_TYPE = "4"
REQUIRED_COLUMNS = (
    "No disposition",
    "Date mutation",
    "Nature mutation",
    "Valeur fonciere",
    "Code departement",
    "Code commune",
    "Prefixe de section",
    "Section",
    "No plan",
    "1er lot",
    "Code type local",
    "Surface reelle bati",
    "Nombre pieces principales",
)
OUTPUT_FIELDS = (
    "departement",
    "month",
    "nature",
    "type",
    "sales",
    "priced_sales",
    "price_sum_eur",
    "median_price_eur",
    "median_price_m2",
    "p25_price_m2",
    "p75_price_m2",
    "mean_log_price_m2",
    "sd_log_price_m2",
    "median_surface_m2",
)


# ---------------------------------------------------------------------------
# Checksums


def file_digests(path: Path) -> dict[str, str]:
    """SHA-1 and SHA-256 of a file, read in blocks."""
    sha1, sha256 = hashlib.sha1(), hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            sha1.update(block)
            sha256.update(block)
    return {"sha1": sha1.hexdigest(), "sha256": sha256.hexdigest()}


def verified_files(
    dvf_root: Path, pins: Mapping[str, Mapping[str, str]], *, record_sha256: bool = False
) -> tuple[list[Path], dict[str, dict[str, str]]]:
    """Check every pinned file and return the paths and the digests found.

    Every digest present in the configuration must match. A missing SHA-256 is an
    error unless ``record_sha256`` is set, which is used once, on the run that
    learns the SHA-256 of files pinned upstream only by SHA-1.
    """
    paths: list[Path] = []
    found: dict[str, dict[str, str]] = {}
    for name in sorted(pins):
        path = dvf_root / name
        digests = file_digests(path)
        for kind, expected in pins[name].items():
            if digests[kind] != expected:
                raise ValueError(f"{name}: {kind} {digests[kind]} differs from pinned {expected}")
        if "sha256" not in pins[name] and not record_sha256:
            raise ValueError(f"{name}: no SHA-256 pinned (use --record-sha256 once)")
        paths.append(path)
        found[name] = digests
    return paths, found


# ---------------------------------------------------------------------------
# Parsing


def french_number(text: str) -> float | None:
    """Parse '123456,78' (decimal comma, no thousands separator); blank is None."""
    text = text.strip()
    if not text:
        return None
    try:
        return float(text.replace(",", "."))
    except ValueError:
        return None


def deed_month(text: str) -> str | None:
    """'dd/mm/yyyy' to 'yyyy-mm'."""
    parts = text.strip().split("/")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    _day, month, year = parts
    if len(year) != 4 or not 1 <= int(month) <= 12:
        return None
    return f"{year}-{int(month):02d}"


def departement_code(text: str) -> str:
    """Two-character codes for metropolitan départements ('1' becomes '01')."""
    text = text.strip().upper()
    return text.zfill(2) if text.isdigit() and len(text) < 2 else text


def text_rows(path: Path) -> Iterator[list[str]]:
    """Rows of the single pipe-delimited text file inside a DVF zip, header first."""
    with zipfile.ZipFile(path) as archive:
        members = [info for info in archive.infolist() if not info.is_dir()]
        if len(members) != 1:
            raise ValueError(f"{path.name}: expected one member, found {len(members)}")
        with archive.open(members[0]) as raw:
            stream = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
            for line in stream:
                yield line.rstrip("\r\n").split("|")


@dataclass(slots=True)
class Sale:
    """Rows of one disposition, reduced to what classifies it."""

    departement: str
    month: str
    nature: str
    price: float | None
    dwellings: dict[tuple[str, ...], tuple[str, float | None]] = field(default_factory=dict)
    commercial: bool = False


@dataclass(slots=True)
class FileProfile:
    """Counts that describe a file without exposing any sale."""

    name: str
    header: list[str]
    rows: int = 0
    short_rows: int = 0
    natures: Counter[str] = field(default_factory=Counter)
    local_types: Counter[str] = field(default_factory=Counter)
    bad_dates: int = 0
    first_month: str = ""
    last_month: str = ""
    dispositions: int = 0
    dwellings_per_disposition: Counter[str] = field(default_factory=Counter)
    with_commercial: int = 0
    unpriced: int = 0
    no_surface: int = 0

    def as_json(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "header": self.header,
            "rows": self.rows,
            "short_rows": self.short_rows,
            "natures": dict(sorted(self.natures.items())),
            "local_types": dict(sorted(self.local_types.items())),
            "bad_dates": self.bad_dates,
            "first_month": self.first_month,
            "last_month": self.last_month,
            "dispositions_kept_natures": self.dispositions,
            "dwellings_per_disposition": dict(sorted(self.dwellings_per_disposition.items())),
            "dispositions_with_commercial": self.with_commercial,
            "single_dwelling_unpriced": self.unpriced,
            "single_dwelling_no_surface": self.no_surface,
        }


def read_sales(path: Path, first: str, last: str) -> tuple[list[Sale], FileProfile]:
    """Group the rows of one DVF file into dispositions of the two kept natures."""
    rows = text_rows(path)
    header = [name.strip().lstrip("﻿") for name in next(rows)]
    missing = [name for name in REQUIRED_COLUMNS if name not in header]
    if missing:
        raise ValueError(f"{path.name}: missing columns {missing}")
    col = {name: header.index(name) for name in REQUIRED_COLUMNS}
    width = max(col.values()) + 1
    profile = FileProfile(name=path.name, header=header)
    groups: dict[tuple[str, ...], Sale] = {}
    months: set[str] = set()
    for row in rows:
        profile.rows += 1
        if len(row) < width:
            profile.short_rows += 1
            continue
        nature_text = row[col["Nature mutation"]].strip()
        profile.natures[nature_text] += 1
        type_code = row[col["Code type local"]].strip()
        profile.local_types[type_code or "blank"] += 1
        month = deed_month(row[col["Date mutation"]])
        if month is None:
            profile.bad_dates += 1
            continue
        months.add(month)
        nature = NATURES.get(nature_text)
        if nature is None or not first <= month <= last:
            continue
        departement = departement_code(row[col["Code departement"]])
        price_text = row[col["Valeur fonciere"]].strip()
        key = (
            departement,
            row[col["Code commune"]].strip(),
            row[col["Date mutation"]].strip(),
            nature,
            price_text,
            row[col["No disposition"]].strip(),
        )
        sale = groups.get(key)
        if sale is None:
            sale = Sale(departement, month, nature, french_number(price_text))
            groups[key] = sale
        if type_code == COMMERCIAL_TYPE:
            sale.commercial = True
        elif type_code in DWELLING_TYPES:
            identity = (
                type_code,
                row[col["Surface reelle bati"]].strip(),
                row[col["Nombre pieces principales"]].strip(),
                row[col["Prefixe de section"]].strip(),
                row[col["Section"]].strip(),
                row[col["No plan"]].strip(),
                row[col["1er lot"]].strip(),
            )
            sale.dwellings[identity] = (
                DWELLING_TYPES[type_code],
                french_number(row[col["Surface reelle bati"]]),
            )
    if months:
        profile.first_month, profile.last_month = min(months), max(months)
    sales = list(groups.values())
    profile.dispositions = len(sales)
    for sale in sales:
        count = len(sale.dwellings)
        profile.dwellings_per_disposition[str(min(count, 3)) if count < 3 else "3+"] += 1
        profile.with_commercial += sale.commercial
    return sales, profile


# ---------------------------------------------------------------------------
# Aggregation


def quantile(sorted_values: Sequence[float], q: float) -> float:
    """Linear interpolation between order statistics (R type 7)."""
    if not sorted_values:
        raise ValueError("Empty sample")
    position = (len(sorted_values) - 1) * q
    low = math.floor(position)
    high = min(low + 1, len(sorted_values) - 1)
    weight = position - low
    return sorted_values[low] * (1 - weight) + sorted_values[high] * weight


@dataclass(slots=True)
class Cell:
    """Single-dwelling sales of one département, month, nature and type."""

    sales: int = 0
    prices: list[float] = field(default_factory=list)
    price_m2: list[float] = field(default_factory=list)
    surfaces: list[float] = field(default_factory=list)


def single_dwelling(sale: Sale) -> tuple[str, float, float] | None:
    """(type, price, built area) of a kept sale, or None."""
    if sale.commercial or len(sale.dwellings) != 1:
        return None
    ((dwelling_type, surface),) = sale.dwellings.values()
    if sale.price is None or sale.price <= 0 or surface is None or surface <= 0:
        return None
    return dwelling_type, sale.price, surface


def aggregate(
    sales: Iterable[Sale], profile: FileProfile | None = None
) -> dict[tuple[str, str, str, str], Cell]:
    """Cells keyed by (département, month, nature, type)."""
    cells: dict[tuple[str, str, str, str], Cell] = defaultdict(Cell)
    low, high = PRICE_PER_M2_BOUNDS
    for sale in sales:
        if profile is not None and len(sale.dwellings) == 1 and not sale.commercial:
            ((_, surface),) = sale.dwellings.values()
            profile.unpriced += sale.price is None or sale.price <= 0
            profile.no_surface += surface is None or surface <= 0
        kept = single_dwelling(sale)
        if kept is None:
            continue
        dwelling_type, price, surface = kept
        cell = cells[(sale.departement, sale.month, sale.nature, dwelling_type)]
        cell.sales += 1
        per_m2 = price / surface
        if low <= per_m2 <= high:
            cell.prices.append(price)
            cell.price_m2.append(per_m2)
            cell.surfaces.append(surface)
    return cells


def merge(target: Cell, other: Cell) -> None:
    """Add a cell from another file (a file can hold a few deeds dated in another year)."""
    target.sales += other.sales
    target.prices.extend(other.prices)
    target.price_m2.extend(other.price_m2)
    target.surfaces.extend(other.surfaces)


def cell_row(key: tuple[str, str, str, str], cell: Cell) -> dict[str, str]:
    """One output row, with price statistics blank below ``MIN_PRICE_CELL`` sales."""
    departement, month, nature, dwelling_type = key
    row = dict.fromkeys(OUTPUT_FIELDS, "")
    row.update(
        departement=departement,
        month=month,
        nature=nature,
        type=dwelling_type,
        sales=str(cell.sales),
        priced_sales=str(len(cell.price_m2)),
    )
    if len(cell.price_m2) >= MIN_PRICE_CELL:
        per_m2 = sorted(cell.price_m2)
        logs = [math.log(v) for v in cell.price_m2]
        mean = math.fsum(logs) / len(logs)
        variance = math.fsum((v - mean) ** 2 for v in logs) / (len(logs) - 1)
        row.update(
            price_sum_eur=f"{math.fsum(cell.prices):.2f}",
            median_price_eur=f"{quantile(sorted(cell.prices), 0.5):.2f}",
            median_price_m2=f"{quantile(per_m2, 0.5):.4f}",
            p25_price_m2=f"{quantile(per_m2, 0.25):.4f}",
            p75_price_m2=f"{quantile(per_m2, 0.75):.4f}",
            mean_log_price_m2=f"{mean:.8f}",
            sd_log_price_m2=f"{math.sqrt(variance):.8f}",
            median_surface_m2=f"{quantile(sorted(cell.surfaces), 0.5):.2f}",
        )
    return row


def monthly_totals(cells: Mapping[tuple[str, str, str, str], Cell]) -> dict[str, int]:
    """National single-dwelling sales of existing homes by month (completeness check)."""
    totals: Counter[str] = Counter()
    for (_, month, nature, _), cell in cells.items():
        if nature == "sale":
            totals[month] += cell.sales
    return dict(sorted(totals.items()))


def write_outputs(
    cells: Mapping[tuple[str, str, str, str], Cell],
    profiles: Sequence[FileProfile],
    digests: Mapping[str, Mapping[str, str]],
    output_dir: Path,
) -> Path:
    """Write the aggregate CSV and a profile JSON; return the CSV path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / "dvf_residential_monthly.csv"
    with target.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_FIELDS, lineterminator="\n")
        writer.writeheader()
        for key in sorted(cells):
            writer.writerow(cell_row(key, cells[key]))
    profile = {
        "files": [p.as_json() for p in profiles],
        "input_digests": {name: dict(d) for name, d in sorted(digests.items())},
        "national_sales_by_month": monthly_totals(cells),
        "aggregate_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        "min_price_cell": MIN_PRICE_CELL,
        "price_per_m2_bounds": list(PRICE_PER_M2_BOUNDS),
    }
    (output_dir / "dvf_profile.json").write_text(
        json.dumps(profile, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return target


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--dvf-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--record-sha256", action="store_true")
    args = parser.parse_args(argv)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    pins = cast(Mapping[str, Mapping[str, str]], config["dvf_files"])
    paths, digests = verified_files(args.dvf_root, pins, record_sha256=args.record_sha256)
    first, last = config["dvf_months"]
    cells: dict[tuple[str, str, str, str], Cell] = defaultdict(Cell)
    profiles: list[FileProfile] = []
    for path in paths:
        sales, profile = read_sales(path, first, last)
        for key, cell in aggregate(sales, profile).items():
            merge(cells[key], cell)
        profiles.append(profile)
        print(f"{path.name}: {profile.rows} rows, {profile.dispositions} dispositions")
    target = write_outputs(cells, profiles, digests, args.output_dir)
    print(f"{target}: {len(cells)} cells")
    for name, found in sorted(digests.items()):
        print(f"{name} sha256 {found['sha256']}")


if __name__ == "__main__":
    main()
