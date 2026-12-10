"""Part 3: how much of Italy's fuel excise changes reached pump prices.

The analysis reads the Weekly Oil Bulletin (weekly prices of petroleum products
with and without taxes, EU member states, from 2005, and the current VAT rates
of the duties and taxes workbook), either as the curated platform tables named
in the runner's offline report (``--inputs``) or as the canonical registry
workbooks after their SHA-256 check (``--registry-root``, read with the standard
library only). It recovers Italy's excise in force in each reporting week from
its prices and runs the synthetic difference-in-differences recorded in the
study README before the data were acquired.
"""

import argparse
import csv
import hashlib
import json
import math
import re
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from importlib import import_module
from itertools import pairwise
from pathlib import Path
from typing import Any, cast
from xml.etree import ElementTree

from medium_research.synthetic_did import SyntheticDiDFit, fit, placebo

Key = tuple[str, str]  # (geo, product)
Rows = list[dict[str, Any]]

#: Curated tables named in ``article-data.json`` and the runner's report.
INPUT_NAMES = ("prices_with_tax", "prices_wo_tax", "vat")

MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RELS = "{http://schemas.openxmlformats.org/package/2006/relationships}"
DOC_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


# ---------------------------------------------------------------------------
# Workbook reading (standard library)


def _xml(data: bytes) -> ElementTree.Element:
    """Parse workbook XML, refusing document type declarations (entity expansion)."""
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise ValueError("Workbook XML with a document type declaration is not accepted")
    return ElementTree.fromstring(data)


def column_index(reference: str) -> int:
    """Zero-based column of an A1 cell reference."""
    letters = re.match(r"[A-Z]+", reference)
    if letters is None:
        raise ValueError(f"Bad cell reference {reference}")
    index = 0
    for char in letters.group(0):
        index = index * 26 + (ord(char) - 64)
    return index - 1


def read_sheet(path: Path, name: str) -> list[list[Any]]:
    """Cell values of one worksheet as rows; numbers as float, text as str, blanks as None."""
    with zipfile.ZipFile(path) as archive:
        workbook = _xml(archive.read("xl/workbook.xml"))
        relations = _xml(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {r.get("Id"): r.get("Target", "") for r in relations.iter(f"{RELS}Relationship")}
        sheet_target = None
        for sheet in workbook.iter(f"{MAIN}sheet"):
            if sheet.get("name") == name:
                sheet_target = targets[sheet.get(f"{DOC_REL}id")]
        if sheet_target is None:
            raise KeyError(f"No sheet named {name}")
        member = sheet_target.lstrip("/")
        if not member.startswith("xl/"):
            member = "xl/" + member
        shared: list[str] = []
        if "xl/sharedStrings.xml" in archive.namelist():
            for item in _xml(archive.read("xl/sharedStrings.xml")).iter(f"{MAIN}si"):
                shared.append("".join(t.text or "" for t in item.iter(f"{MAIN}t")))
        sheet_xml = _xml(archive.read(member))
    rows: list[list[Any]] = []
    for row in sheet_xml.iter(f"{MAIN}row"):
        values: dict[int, Any] = {}
        for cell in row.iter(f"{MAIN}c"):
            kind = cell.get("t")
            raw = cell.find(f"{MAIN}v")
            if kind == "inlineStr":
                values[column_index(cell.get("r", "A"))] = "".join(
                    t.text or "" for t in cell.iter(f"{MAIN}t")
                )
                continue
            if raw is None or raw.text is None:
                continue
            index = column_index(cell.get("r", "A"))
            if kind == "s":
                values[index] = shared[int(raw.text)]
            elif kind in ("str", "e"):
                values[index] = raw.text
            else:
                values[index] = float(raw.text)
        width = max(values) + 1 if values else 0
        rows.append([values.get(i) for i in range(width)])
    return rows


def excel_date(serial: float) -> date:
    """Date of an Excel serial day number (1900 date system)."""
    return date(1899, 12, 30) + timedelta(days=int(serial))


# ---------------------------------------------------------------------------
# Inputs


def verified_inputs(registry_root: Path, config: Mapping[str, Any]) -> dict[str, Path]:
    """Locate the registry files and refuse any whose SHA-256 differs from the pin."""
    folder = registry_root / "datasets" / str(config["registry_dataset"]) / "raw"
    paths: dict[str, Path] = {}
    for name, expected in cast(Mapping[str, str], config["registry_files"]).items():
        path = folder / name
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != expected:
            raise ValueError(f"{name}: SHA-256 {digest} differs from pinned {expected}")
        paths[name] = path
    return paths


@dataclass(frozen=True, slots=True)
class Panel:
    """Weekly prices with and without taxes, euro per 1,000 litres, oldest week first."""

    weeks: list[date]
    with_tax: dict[Key, list[float | None]]
    net: dict[Key, list[float | None]]


def _price_sheet(
    path: Path, sheet: str, stem: str, products: Sequence[str], excluded: set[str], first: date
) -> tuple[list[date], dict[Key, list[float | None]]]:
    rows = read_sheet(path, sheet)
    header = rows[0]
    columns: dict[Key, int] = {}
    pattern = re.compile(rf"^([A-Z]{{2,3}})_{stem}_({'|'.join(map(re.escape, products))})$")
    for index, label in enumerate(header):
        if isinstance(label, str):
            match = pattern.match(label)
            if match and match.group(1) not in excluded:
                columns[(match.group(1), match.group(2))] = index
    dated = [
        (excel_date(row[0]), row)
        for row in rows[1:]
        if row and isinstance(row[0], float) and row[0] > 20000
    ]
    dated = sorted((d, r) for d, r in dated if d >= first)
    weeks = [d for d, _ in dated]
    series: dict[Key, list[float | None]] = {}
    for key, index in columns.items():
        values: list[float | None] = []
        for _, row in dated:
            value = row[index] if index < len(row) else None
            values.append(float(value) if isinstance(value, float) and value > 0 else None)
        series[key] = values
    return weeks, series


def _price_rows(
    rows: Sequence[Mapping[str, Any]],
    stem: str,
    products: Sequence[str],
    excluded: set[str],
    first: date,
) -> tuple[list[date], dict[Key, list[float | None]]]:
    """The weeks and series of a curated price table, as ``_price_sheet`` reads its sheet.

    The table holds every reporting week of every column of the sheet (null where the cell
    is empty), so its weeks and (geo, product) keys are the sheet's.
    """
    wanted = {f"{stem}_{product}": product for product in products}
    weeks = sorted({cast(date, row["date"]) for row in rows if row["date"] >= first})
    position = {week: index for index, week in enumerate(weeks)}
    series: dict[Key, list[float | None]] = {}
    for row in rows:
        product = wanted.get(str(row["series"]))
        if product is None or row["geo"] in excluded:
            continue
        values = series.setdefault((str(row["geo"]), product), [None] * len(weeks))
        index = position.get(row["date"])
        value = row["value"]
        if index is not None and isinstance(value, float) and value > 0:
            values[index] = value
    return weeks, series


def _checked_panel(
    weeks: list[date],
    with_tax: dict[Key, list[float | None]],
    weeks_net: list[date],
    net: dict[Key, list[float | None]],
) -> Panel:
    if weeks != weeks_net:
        raise ValueError("Price sheets cover different weeks")
    for previous, current in pairwise(weeks):
        if (current - previous).days % 7 or current <= previous:
            raise ValueError(f"Reporting dates are not a weekly sequence at {current}")
    return Panel(weeks, with_tax, net)


def _panel_settings(config: Mapping[str, Any]) -> tuple[list[str], set[str], date]:
    products = list(cast(Mapping[str, str], config["products"]))
    excluded = set(cast(Sequence[str], config["excluded_geos"]))
    return products, excluded, date.fromisoformat(str(config["first_week"]))


def load_panel(path: Path, config: Mapping[str, Any]) -> Panel:
    """Read prices with and without taxes for the configured products."""
    products, excluded, first = _panel_settings(config)
    weeks, with_tax = _price_sheet(
        path, "Prices with taxes", "price_with_tax", products, excluded, first
    )
    weeks_net, net = _price_sheet(
        path, "Prices wo taxes", "price_wo_tax", products, excluded, first
    )
    return _checked_panel(weeks, with_tax, weeks_net, net)


def panel_from_rows(with_tax: Rows, without_tax: Rows, config: Mapping[str, Any]) -> Panel:
    """The same panel from the curated price tables."""
    products, excluded, first = _panel_settings(config)
    weeks, gross = _price_rows(with_tax, "price_with_tax", products, excluded, first)
    weeks_net, net = _price_rows(without_tax, "price_wo_tax", products, excluded, first)
    return _checked_panel(weeks, gross, weeks_net, net)


def missing_weeks(weeks: Sequence[date]) -> list[str]:
    """Reporting weeks absent from the bulletin (holiday weeks), as ISO dates."""
    gaps: list[str] = []
    for previous, current in pairwise(weeks):
        skipped = previous + timedelta(days=7)
        while skipped < current:
            gaps.append(skipped.isoformat())
            skipped += timedelta(days=7)
    return gaps


VAT_PRODUCTS = ("euro95", "diesel", "heating_oil")  # columns C to E of the VAT sheet


def vat_from_rows(rows: Sequence[Mapping[str, Any]], products: Sequence[str]) -> dict[Key, float]:
    """Current VAT rates from the curated VAT table, as ``load_vat`` reads the sheet."""
    rates: dict[Key, float] = {}
    for row in rows:
        value = row["value"]
        product = row["product"]
        if product in VAT_PRODUCTS and product in products and isinstance(value, float):
            rates[(str(row["geo"]), str(product))] = value / 100.0
    return rates


def read_parquet_rows(path: Path, columns: Sequence[str]) -> Rows:
    """Rows of a verified curated Parquet file, with the selected columns."""
    parquet = import_module("pyarrow.parquet")
    return cast(Rows, parquet.read_table(path, columns=list(columns)).to_pylist())


def platform_rows(report_path: Path) -> dict[str, Rows]:
    """Read the verified Parquet files named in the runner's offline SDK report."""
    report = json.loads(report_path.read_text(encoding="utf-8"))
    datasets = cast(Mapping[str, Mapping[str, Any]], report["datasets"])
    if set(datasets) != set(INPUT_NAMES):
        raise ValueError(f"Expected platform inputs {sorted(INPUT_NAMES)}, got {sorted(datasets)}")
    return {
        name: read_parquet_rows(
            Path(str(entry["path"])), cast(Sequence[str], entry["selected_columns"])
        )
        for name, entry in datasets.items()
    }


def load_vat(path: Path, products: Sequence[str]) -> dict[Key, float]:
    """Current VAT rate (as a fraction) by country and product, from the duties workbook."""
    rows = read_sheet(path, "VAT")
    order = list(VAT_PRODUCTS)
    rates: dict[Key, float] = {}
    for row in rows:
        if row and isinstance(row[0], str) and re.fullmatch(r"[A-Z]{2}_", row[0]):
            geo = row[0][:2]
            for position, product in enumerate(order):
                value = row[2 + position] if 2 + position < len(row) else None
                if product in products and isinstance(value, float):
                    rates[(geo, product)] = value / 100.0
    return rates


# ---------------------------------------------------------------------------
# Italy's excise path


def recovered_excise(
    with_tax: Sequence[float | None], net: Sequence[float | None], vat: float
) -> list[float | None]:
    """Excise per 1,000 litres implied by p = (n + e)(1 + v)."""
    return [
        None if p is None or n is None else p / (1.0 + vat) - n
        for p, n in zip(with_tax, net, strict=True)
    ]


@dataclass(frozen=True, slots=True)
class Spell:
    """A run of reporting weeks with the same excise level (within tolerance)."""

    level: float
    first: int
    last: int


def spells(excise: Sequence[float | None], tolerance: float) -> tuple[list[Spell], list[int]]:
    """Split the excise path into stable spells; weeks belonging to no spell are partial.

    A week is stable if it is within `tolerance` of the previous or the next week.
    Consecutive stable weeks within tolerance of each other form a spell; a week
    that straddles a legal change (a weekly average over two rates) is partial.
    """
    count = len(excise)

    def close(a: int, b: int) -> bool:
        x, y = excise[a], excise[b]
        return x is not None and y is not None and abs(x - y) <= tolerance

    stable = [
        excise[t] is not None
        and ((t > 0 and close(t, t - 1)) or (t + 1 < count and close(t, t + 1)))
        for t in range(count)
    ]
    result: list[Spell] = []
    partial: list[int] = []
    t = 0
    while t < count:
        if not stable[t]:
            if excise[t] is not None:
                partial.append(t)
            t += 1
            continue
        start = t
        while t + 1 < count and stable[t + 1] and close(t + 1, t):
            t += 1
        values = [cast(float, excise[k]) for k in range(start, t + 1)]
        result.append(Spell(sorted(values)[len(values) // 2], start, t))
        t += 1
    return result, partial


@dataclass(frozen=True, slots=True)
class Step:
    """A change between two consecutive spells."""

    before: Spell
    after: Spell

    @property
    def change(self) -> float:
        return self.after.level - self.before.level


def steps(path: Sequence[Spell], threshold: float) -> list[Step]:
    """Consecutive spell pairs whose levels differ by at least `threshold`."""
    return [Step(a, b) for a, b in pairwise(path) if abs(b.level - a.level) >= threshold]


# ---------------------------------------------------------------------------
# Donor screens


def donor_pool(
    panel: Panel,
    product: str,
    vat: Mapping[Key, float],
    treated: str,
    window: range,
    pre: Sequence[int],
    config: Mapping[str, Any],
) -> tuple[list[str], dict[str, str]]:
    """Donors passing completeness, tax and rigidity screens, and the reason for each exclusion."""
    keep: list[str] = []
    reasons: dict[str, str] = {}
    limit = float(config["tax_screen"])
    rigid = float(config["rigidity_change"])
    for geo, prod in sorted(panel.net):
        if prod != product or geo == treated:
            continue
        p, n = panel.with_tax[(geo, prod)], panel.net[(geo, prod)]
        if any(p[t] is None or n[t] is None for t in window):
            reasons[geo] = "incomplete"
            continue
        if (geo, prod) not in vat:
            reasons[geo] = "no VAT rate"
            continue
        v = vat[(geo, prod)]
        flagged = None
        for t in window:
            if t == window.start:
                continue
            wedge_change = (cast(float, p[t]) - cast(float, n[t])) - (
                cast(float, p[t - 1]) - cast(float, n[t - 1])
            )
            residual = wedge_change - v * (cast(float, n[t]) - cast(float, n[t - 1]))
            if abs(residual) > limit:
                flagged = t
                break
        if flagged is not None:
            reasons[geo] = f"tax change in week {panel.weeks[flagged].isoformat()}"
            continue
        unchanged = sum(
            1 for t in pre[1:] if abs(cast(float, n[t]) - cast(float, n[t - 1])) < rigid
        )
        if unchanged > len(pre) / 2:
            reasons[geo] = "rigid net price"
            continue
        keep.append(geo)
    return keep, reasons


def tax_flags(
    panel: Panel,
    product: str,
    vat: Mapping[Key, float],
    geos: Sequence[str],
    weeks: range,
    limit: float,
) -> dict[str, list[str]]:
    """Weeks in which each donor's own tax wedge moved by more than `limit` (contamination)."""
    flags: dict[str, list[str]] = {}
    for geo in geos:
        p, n = panel.with_tax[(geo, product)], panel.net[(geo, product)]
        v = vat[(geo, product)]
        hits = []
        for t in weeks:
            if t == 0 or None in (p[t], n[t], p[t - 1], n[t - 1]):
                continue
            residual = (
                (cast(float, p[t]) - cast(float, n[t]))
                - (cast(float, p[t - 1]) - cast(float, n[t - 1]))
                - v * (cast(float, n[t]) - cast(float, n[t - 1]))
            )
            if abs(residual) > limit:
                hits.append(panel.weeks[t].isoformat())
        if hits:
            flags[geo] = hits
    return flags


# ---------------------------------------------------------------------------
# Episodes


def mean(values: Sequence[float]) -> float:
    return math.fsum(values) / len(values)


def extended_gaps(
    result: SyntheticDiDFit,
    treated: Sequence[float | None],
    donors: Mapping[str, Sequence[float | None]],
    pre: Sequence[int],
    weeks: Sequence[int],
) -> dict[int, float]:
    """Gaps g(t) for any week with complete data, using the fitted unit and time weights."""

    def base(path: Sequence[float | None]) -> float:
        return math.fsum(
            lam * cast(float, path[t]) for lam, t in zip(result.time_weights, pre, strict=True)
        )

    treated_base = base(treated)
    donor_base = {geo: base(path) for geo, path in donors.items()}
    gaps: dict[int, float] = {}
    for t in weeks:
        if treated[t] is None or any(path[t] is None for path in donors.values()):
            continue
        gaps[t] = (cast(float, treated[t]) - treated_base) - math.fsum(
            weight * (cast(float, donors[geo][t]) - donor_base[geo])
            for geo, weight in result.unit_weights.items()
        )
    return gaps


def run_episode(
    panel: Panel,
    vat: Mapping[Key, float],
    excise: Mapping[str, list[float | None]],
    episode: Mapping[str, Any],
    product: str,
    config: Mapping[str, Any],
) -> dict[str, Any]:
    """Synthetic DiD for one product at one onset, with placebo, leave-one-out and steps."""
    weeks = panel.weeks
    treated = str(config["treated"])
    tolerance = float(config["spell_tolerance"])
    threshold = float(config["step_threshold"])
    path, partial = spells(excise[product], tolerance)
    lo, hi = (date.fromisoformat(d) for d in episode["onset_search"])
    candidates = [s for s in steps(path, threshold) if lo <= weeks[s.after.first] <= hi]
    if not candidates:
        raise ValueError(f"{episode['id']} {product}: no excise step found in the search window")
    onset = candidates[0]
    # Pre-period: full weeks of the spells before the onset, latest first, up to pre_weeks.
    if episode["pre_from_previous_step"]:
        pre = list(range(onset.before.first, onset.before.last + 1))[-int(episode["pre_weeks"]) :]
    else:
        stable_before = [
            t for s in path if s.last <= onset.before.last for t in range(s.first, s.last + 1)
        ]
        pre = stable_before[-int(episode["pre_weeks"]) :]
    post = list(range(onset.after.first, onset.after.last + 1))[
        : int(episode["primary_post_weeks"])
    ]
    window = range(pre[0], post[-1] + 1)
    donors, reasons = donor_pool(panel, product, vat, treated, window, pre, config)
    record: dict[str, Any] = {
        "episode": episode["id"],
        "product": product,
        "onset_week": weeks[onset.after.first].isoformat(),
        "partial_weeks": [weeks[t].isoformat() for t in partial if pre[0] <= t <= post[-1]],
        "pre_weeks": [weeks[pre[0]].isoformat(), weeks[pre[-1]].isoformat(), len(pre)],
        "post_weeks": [weeks[post[0]].isoformat(), weeks[post[-1]].isoformat(), len(post)],
        "excise_before": onset.before.level,
        "excise_after": onset.after.level,
        "donors": donors,
        "excluded": reasons,
    }
    excise_series = excise[product]
    delta = mean([cast(float, excise_series[t]) for t in post]) - mean(
        [cast(float, excise_series[t]) for t in pre]
    )
    record["delta_excise"] = delta
    if len(donors) < int(config["minimum_donors"]):
        record["status"] = "too few donors"
        return record
    columns = pre + post
    y = [cast(float, panel.net[(treated, product)][t]) for t in columns]
    donor_paths = {g: [cast(float, panel.net[(g, product)][t]) for t in columns] for g in donors}
    result = fit(y, donor_paths, len(pre))
    summary = placebo(result, donor_paths, len(pre))
    theta = 1 + result.tau / delta
    placebo_theta = {g: 1 + tau / delta for g, tau in summary.estimates.items()}
    leave_one_out: dict[str, float] = {}
    for geo, weight in result.unit_weights.items():
        if weight > 0.01 and len(donors) > 2:
            others = {g: p for g, p in donor_paths.items() if g != geo}
            leave_one_out[geo] = 1 + fit(y, others, len(pre)).tau / delta
    sensitivity: dict[str, Any] = {}
    if episode.get("sensitivity_pre_end"):
        cutoff = date.fromisoformat(str(episode["sensitivity_pre_end"]))
        early = [t for t in pre if weeks[t] <= cutoff]
        if len(early) >= 2:
            cols = early + post
            y_early = [cast(float, panel.net[(treated, product)][t]) for t in cols]
            paths_early = {
                g: [cast(float, panel.net[(g, product)][t]) for t in cols] for g in donors
            }
            fit_early = fit(y_early, paths_early, len(early))
            spread = placebo(fit_early, paths_early, len(early))
            delta_early = mean([cast(float, excise_series[t]) for t in post]) - mean(
                [cast(float, excise_series[t]) for t in early]
            )
            sensitivity = {
                "pre_end": cutoff.isoformat(),
                "pre_weeks": len(early),
                "theta": 1 + fit_early.tau / delta_early,
                "placebo_theta_se": spread.standard_error / abs(delta_early),
            }
    # Post hoc: Italy reports weekly averages (methodological note), so the first post week
    # can average days before and after the legal change. Refit without it, and compare the
    # first-week gap with the share of pre-change days in that week, assuming the bulletin
    # week dated D averages D-7 to D-1.
    without_first: dict[str, Any] = {}
    if len(post) > 1:
        cols = pre + post[1:]
        y_late = [cast(float, panel.net[(treated, product)][t]) for t in cols]
        paths_late = {g: [cast(float, panel.net[(g, product)][t]) for t in cols] for g in donors}
        fit_late = fit(y_late, paths_late, len(pre))
        spread_late = placebo(fit_late, paths_late, len(pre))
        delta_late = mean([cast(float, excise_series[t]) for t in post[1:]]) - mean(
            [cast(float, excise_series[t]) for t in pre]
        )
        without_first = {
            "theta": 1 + fit_late.tau / delta_late,
            "placebo_theta_se": spread_late.standard_error / abs(delta_late),
        }
    expected_artefact = None
    if episode.get("legal_date"):
        legal = date.fromisoformat(str(episode["legal_date"]))
        label = weeks[post[0]]
        days_before = sum(1 for k in range(1, 8) if label - timedelta(days=k) < legal)
        expected_artefact = {"days_before_change": days_before, "gap": -days_before / 7 * delta}
    record |= {
        "status": "estimated",
        "sensitivity_without_first_week": without_first,
        "first_week_averaging": expected_artefact,
        "sensitivity_pre_end": sensitivity,
        "first_week_gap": result.gaps[len(pre)],
        "unit_weights": {g: w for g, w in result.unit_weights.items() if w > 1e-6},
        "time_weights": {
            weeks[t].isoformat(): w
            for t, w in zip(pre, result.time_weights, strict=True)
            if w > 1e-6
        },
        "tau": result.tau,
        "theta": theta,
        "pre_rmse": result.pre_rmse,
        "placebo_tau_se": summary.standard_error,
        "placebo_theta_se": summary.standard_error / abs(delta),
        "placebo_theta": placebo_theta,
        "rank": summary.rank,
        "p_value": summary.p_value,
        "leave_one_out": leave_one_out,
    }
    # Extended path and later steps, with the onset weights.
    end = date.fromisoformat(episode["extended_end"]) if episode["extended_end"] else weeks[-1]
    span = [t for t in range(pre[0], len(weeks)) if weeks[t] <= end]
    full_net = {g: panel.net[(g, product)] for g in donors}
    gaps = extended_gaps(result, panel.net[(treated, product)], full_net, pre, span)
    pre_level = mean([cast(float, excise_series[t]) for t in pre])
    record["path"] = [
        {
            "week": weeks[t].isoformat(),
            "gap": gaps.get(t),
            "excise_change": None
            if excise_series[t] is None
            else cast(float, excise_series[t]) - pre_level,
            "treated": panel.net[(treated, product)][t],
            "partial": t in partial,
        }
        for t in span
    ]
    window_k = int(config["step_window"])
    later = [
        s
        for s in steps(path, threshold)
        if weeks[s.after.first] > weeks[onset.after.first] and weeks[s.after.first] <= end
    ]
    record["steps"] = []
    for step in later:
        before = [t for t in range(step.before.first, step.before.last + 1)][-window_k:]
        after = [t for t in range(step.after.first, step.after.last + 1)][:window_k]
        if not all(t in gaps for t in before + after):
            continue
        change = mean([gaps[t] for t in after]) - mean([gaps[t] for t in before])
        record["steps"].append(
            {
                "week": weeks[step.after.first].isoformat(),
                "excise_before": step.before.level,
                "excise_after": step.after.level,
                "weeks_before": len(before),
                "weeks_after": len(after),
                "theta": 1 + change / step.change,
                "donor_tax_changes": tax_flags(
                    panel,
                    product,
                    vat,
                    donors,
                    range(before[0], after[-1] + 1),
                    float(config["tax_screen"]),
                ),
            }
        )
    record["donor_tax_changes_extended"] = tax_flags(
        panel, product, vat, donors, range(post[-1] + 1, span[-1] + 1), float(config["tax_screen"])
    )
    return record


def placebo_product(
    panel: Panel,
    vat: Mapping[Key, float],
    record: Mapping[str, Any],
    config: Mapping[str, Any],
) -> dict[str, Any]:
    """Post hoc: the same synthetic DiD on Italian heating gas oil, whose excise did not change.

    A gap here is a movement of the comparison product itself, which the within-Italy
    diesel minus heating oil difference would wrongly attribute to the excise change.
    """
    product = cast(Mapping[str, str], config["within_italy"])["comparison_product"]
    treated = str(config["treated"])
    weeks = panel.weeks
    index = {w.isoformat(): t for t, w in enumerate(weeks)}
    pre = list(range(index[record["pre_weeks"][0]], index[record["pre_weeks"][1]] + 1))
    post = list(range(index[record["post_weeks"][0]], index[record["post_weeks"][1]] + 1))
    pre = [t for t in pre if weeks[t].isoformat() not in record["partial_weeks"]]
    donors, _ = donor_pool(panel, product, vat, treated, range(pre[0], post[-1] + 1), pre, config)
    result: dict[str, Any] = {"episode": record["episode"], "product": product, "donors": donors}
    if len(donors) < int(config["minimum_donors"]):
        result["status"] = "too few donors"
        return result
    cols = pre + post
    y = [cast(float, panel.net[(treated, product)][t]) for t in cols]
    paths = {g: [cast(float, panel.net[(g, product)][t]) for t in cols] for g in donors}
    estimate = fit(y, paths, len(pre))
    spread = placebo(estimate, paths, len(pre))
    return result | {
        "status": "estimated",
        "tau": estimate.tau,
        "placebo_tau_se": spread.standard_error,
        "rank": spread.rank,
        "units": len(donors) + 1,
        "p_value": spread.p_value,
    }


def within_italy(
    panel: Panel,
    excise: Mapping[str, list[float | None]],
    record: Mapping[str, Any],
    config: Mapping[str, Any],
) -> dict[str, Any]:
    """Diesel minus heating gas oil net price in Italy, before and after the onset."""
    spec = cast(Mapping[str, str], config["within_italy"])
    treated = str(config["treated"])
    weeks = panel.weeks
    index = {w.isoformat(): t for t, w in enumerate(weeks)}
    pre = range(index[record["pre_weeks"][0]], index[record["pre_weeks"][1]] + 1)
    post = range(index[record["post_weeks"][0]], index[record["post_weeks"][1]] + 1)
    a = panel.net[(treated, spec["treated_product"])]
    b = panel.net[(treated, spec["comparison_product"])]
    pre_t = [t for t in pre if a[t] is not None and b[t] is not None]
    post_t = [t for t in post if a[t] is not None and b[t] is not None]
    difference = mean([cast(float, a[t]) - cast(float, b[t]) for t in post_t]) - mean(
        [cast(float, a[t]) - cast(float, b[t]) for t in pre_t]
    )
    heating = excise[spec["comparison_product"]]
    heating_change = mean([cast(float, heating[t]) for t in post_t]) - mean(
        [cast(float, heating[t]) for t in pre_t]
    )
    return {
        "episode": record["episode"],
        "difference_change": difference,
        "theta": 1 + difference / float(record["delta_excise"]),
        "heating_oil_excise_change": heating_change,
        "weeks": [len(pre_t), len(post_t)],
    }


# ---------------------------------------------------------------------------
# Figures


def draw_figures(
    output: Path, records: Sequence[Mapping[str, Any]], within: Sequence[Mapping[str, Any]]
) -> None:
    from medium_research.visualisation import FigureMetadata, FigureProfile, export_pair

    figure_module = import_module("matplotlib.figure")
    dates_module = import_module("matplotlib.dates")
    figures = output / "figures"
    figures.mkdir(exist_ok=True)
    blue, red, grey = "#1f4e79", "#b5402a", "#7a7a7a"
    names = {"euro95": "Petrol", "diesel": "Diesel"}
    estimated = [r for r in records if r.get("status") == "estimated"]

    def new_figure(profile: FigureProfile) -> Any:
        return figure_module.Figure(
            figsize=(profile.width_inches, profile.height_inches), layout="constrained"
        )

    def draw_episode(episode_ids: Sequence[str], title: str) -> Any:
        def draw(profile: FigureProfile) -> Any:
            figure = new_figure(profile)
            axes = figure.subplots(2, 1, sharex=True)
            for axis, product in zip(axes, ("euro95", "diesel"), strict=True):
                for record in estimated:
                    if record["product"] != product or record["episode"] not in episode_ids:
                        continue
                    # A later episode in the same figure is drawn from its onset, so the
                    # weeks it shares with the earlier episode appear once.
                    start = "" if record["episode"] == episode_ids[0] else record["onset_week"]
                    points = [
                        p for p in record["path"] if p["gap"] is not None and p["week"] >= start
                    ]
                    xs = [date.fromisoformat(p["week"]) for p in points]
                    axis.plot(xs, [p["gap"] / 10 for p in points], color=blue, lw=1.8)
                    axis.step(
                        xs,
                        [-(p["excise_change"] or 0.0) / 10 for p in points],
                        where="mid",
                        color=grey,
                        lw=1.2,
                        ls="--",
                    )
                axis.axhline(0, color="#444444", lw=0.6)
                axis.set_ylabel(f"{names[product]}\ncents per litre", fontsize=profile.font_points)
                axis.grid(alpha=0.25)
                axis.xaxis.set_major_formatter(dates_module.DateFormatter("%b %Y"))
            axes[0].plot([], [], color=blue, lw=1.8, label="Net price gap, Italy minus synthetic")
            axes[0].plot(
                [],
                [],
                color=grey,
                lw=1.2,
                ls="--",
                label="Gap if the net price absorbed the whole tax change",
            )
            axes[0].legend(frameon=False, fontsize=profile.font_points - 1, loc="upper left")
            if profile.show_title:
                axes[0].set_title(title, fontsize=profile.font_points + 2)
            return figure

        return draw

    meta_2022 = FigureMetadata(
        figure_id="italy-2022-net-price-gap",
        title="Italy 2022: net fuel prices against a synthetic Italy",
        caption=(
            "Weekly net price (without taxes) of Italian petrol and diesel minus its synthetic "
            "difference-in-differences counterfactual from EU donors, relative to the pre-period, "
            "and the gap that zero pass-through of the excise cut would produce. A gap at zero "
            "means full pass-through."
        ),
        alt_text="Two panels, petrol and diesel, with a gap line near zero and a dashed step line.",
        source="European Commission, Weekly Oil Bulletin, own calculations.",
        data_kind="empirical",
    )
    export_pair(figures, meta_2022, draw_episode(["cut-2022"], meta_2022.title), height_ratio=0.75)

    meta_2026 = FigureMetadata(
        figure_id="italy-2026-net-price-gap",
        title="Italy 2026: the alignment and the cuts in net fuel prices",
        caption=(
            "As the 2022 figure, for the January 2026 alignment (petrol down, diesel up) and the "
            "excise cuts from March 2026, each with its own synthetic counterfactual."
        ),
        alt_text="Two panels with gap lines and dashed excise paths for 2025 and 2026.",
        source="European Commission, Weekly Oil Bulletin, own calculations.",
        data_kind="empirical",
    )
    export_pair(
        figures,
        meta_2026,
        draw_episode(["alignment-2026", "cut-2026"], meta_2026.title),
        height_ratio=0.75,
    )

    meta_theta = FigureMetadata(
        figure_id="pass-through-estimates",
        title="Pass-through of Italian excise changes to pump prices",
        caption=(
            "Synthetic difference-in-differences estimates of pass-through at each onset, with "
            "plus and minus two placebo standard errors, and the within-Italy comparison of "
            "diesel with heating gas oil. 1 means full pass-through. In 2022 Italian heating gas "
            "oil moved against its own synthetic control, so that comparison is not valid for "
            "2022."
        ),
        alt_text="Dot plot of pass-through estimates with error bars for each onset and fuel.",
        source="European Commission, Weekly Oil Bulletin, own calculations.",
        data_kind="empirical",
    )

    def draw_theta(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        labels: list[str] = []
        position = 0
        labels_for = {
            "cut-2022": "2022 cut",
            "alignment-2026": "2026 alignment",
            "cut-2026": "2026 cut",
        }
        for record in estimated:
            label = f"{labels_for[record['episode']]}, {names[record['product']].lower()}"
            colour = red if record["delta_excise"] > 0 else blue
            se = record["placebo_theta_se"]
            axes.errorbar(
                record["theta"], position, xerr=2 * se, fmt="o", color=colour, capsize=3, ms=5
            )
            labels.append(label)
            position += 1
        for item in within:
            axes.plot(item["theta"], position, marker="D", color=grey, ms=5)
            labels.append(f"{labels_for[item['episode']]}, diesel vs heating oil")
            position += 1
        axes.plot([], [], "o", color=blue, label="Excise cut")
        axes.plot([], [], "o", color=red, label="Excise rise")
        axes.plot([], [], "D", color=grey, label="Diesel minus heating oil, Italy only")
        axes.legend(
            frameon=False,
            fontsize=profile.font_points - 1,
            loc="upper center",
            bbox_to_anchor=(0.5, -0.12),
            ncol=3,
        )
        axes.axvline(1, color="#444444", lw=0.8)
        axes.axvline(0, color="#444444", lw=0.6, ls=":")
        axes.set_yticks(range(len(labels)), labels, fontsize=profile.font_points - 1)
        axes.invert_yaxis()
        axes.set_xlabel("Pass-through (1 = full, 0 = none)")
        axes.grid(axis="x", alpha=0.25)
        if profile.show_title:
            axes.set_title(meta_theta.title, fontsize=profile.font_points + 2)
        return figure

    export_pair(figures, meta_theta, draw_theta, height_ratio=0.6)


# ---------------------------------------------------------------------------
# Main


def rounded(value: Any) -> Any:
    if isinstance(value, float):
        return None if math.isnan(value) else round(value, 6)
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [rounded(v) for v in value]
    return value


def main(argv: Sequence[str] | None = None, *, with_figures: bool = True) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--registry-root", type=Path)
    source.add_argument("--inputs", type=Path, help="Offline SDK report written by the runner")
    args = parser.parse_args(argv)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    products = list(cast(Mapping[str, str], config["products"]))
    provenance: dict[str, Any]
    if args.registry_root is not None:
        inputs = verified_inputs(args.registry_root, config)
        panel = load_panel(inputs[str(config["history_file"])], config)
        vat = load_vat(inputs[str(config["duties_file"])], products)
        provenance = {
            "registry_dataset": config["registry_dataset"],
            "registry_files": config["registry_files"],
        }
    else:
        rows = platform_rows(args.inputs)
        panel = panel_from_rows(rows["prices_with_tax"], rows["prices_wo_tax"], config)
        vat = vat_from_rows(rows["vat"], products)
        provenance = {"platform_inputs": sorted(rows)}
    treated = str(config["treated"])
    italy_vat = float(config["treated_vat"])
    excise = {
        product: recovered_excise(
            panel.with_tax[(treated, product)], panel.net[(treated, product)], italy_vat
        )
        for product in products
    }
    output: Path = args.output_dir
    (output / "results").mkdir(parents=True, exist_ok=True)

    records: list[dict[str, Any]] = []
    within: list[dict[str, Any]] = []
    placebo_products: list[dict[str, Any]] = []
    for episode in cast(Sequence[Mapping[str, Any]], config["episodes"]):
        for product in cast(Sequence[str], episode["products"]):
            record = run_episode(panel, vat, excise, episode, product, config)
            records.append(record)
            if product == cast(Mapping[str, str], config["within_italy"])["treated_product"]:
                within.append(within_italy(panel, excise, record, config))
                placebo_products.append(placebo_product(panel, vat, record, config))

    alignment = {r["product"]: r for r in records if r["episode"] == "alignment-2026"}
    difference: dict[str, Any] = {}
    if all(alignment.get(p, {}).get("status") == "estimated" for p in ("euro95", "diesel")):
        petrol, diesel = alignment["euro95"], alignment["diesel"]
        common = sorted(set(petrol["placebo_theta"]) & set(diesel["placebo_theta"]))
        diffs = [petrol["placebo_theta"][g] - diesel["placebo_theta"][g] for g in common]
        centre = mean(diffs) if diffs else math.nan
        difference = {
            "petrol_minus_diesel": petrol["theta"] - diesel["theta"],
            "placebo_se": math.sqrt(mean([(d - centre) ** 2 for d in diffs]))
            if diffs
            else math.nan,
            "common_donors": common,
        }

    spell_rows: list[list[Any]] = []
    for product in products:
        path, partial = spells(excise[product], float(config["spell_tolerance"]))
        for s in path:
            spell_rows.append(
                [
                    product,
                    panel.weeks[s.first].isoformat(),
                    panel.weeks[s.last].isoformat(),
                    round(s.level, 2),
                ]
            )
        for t in partial:
            spell_rows.append(
                [
                    product,
                    panel.weeks[t].isoformat(),
                    "partial",
                    round(cast(float, excise[product][t]), 2),
                ]
            )
    with (output / "results" / "italy-excise-spells.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["product", "first_week", "last_week", "excise_per_1000_litres"])
        spell_rows.sort(key=lambda row: (str(row[0]), str(row[1])))
        writer.writerows(spell_rows)

    with (output / "results" / "gaps.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(
            ["episode", "product", "week", "gap", "excise_change", "net_price", "partial"]
        )
        for record in records:
            for point in record.get("path", []):
                writer.writerow(
                    [
                        record["episode"],
                        record["product"],
                        point["week"],
                        "" if point["gap"] is None else round(point["gap"], 4),
                        "" if point["excise_change"] is None else round(point["excise_change"], 4),
                        "" if point["treated"] is None else round(point["treated"], 4),
                        int(point["partial"]),
                    ]
                )

    estimates = {
        "study_id": "eu-tax-incidence",
        "analysis_id": "fuel-excise-pass-through",
        **provenance,
        "weeks": [panel.weeks[0].isoformat(), panel.weeks[-1].isoformat(), len(panel.weeks)],
        "missing_weeks": missing_weeks(panel.weeks),
        "episodes": [{k: v for k, v in r.items() if k != "path"} for r in records],
        "within_italy": within,
        "post_hoc_heating_oil_placebo": placebo_products,
        "alignment_difference": difference,
    }
    (output / "results" / "estimates.json").write_text(
        json.dumps(rounded(estimates), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    if with_figures:
        draw_figures(output, records, within)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
