"""Left truncation and delayed entry on the age of US commercial banks (Part 2).

python analysis.py --registry /path/to/data-checkout --output /path/to/new-dir

Reads the FDIC BankFind snapshot pinned in inputs.json (every file's SHA-256 is
checked before it is read) with the standard library only, and writes
results.json, which figures.py and the article use. Every quantity in the
article comes from that file.
"""

from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import math
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from random import Random
from typing import Any

HERE = Path(__file__).resolve().parent
WINDOW_START = date(1977, 1, 1)  # first year from which every commercial-bank failure links
COMMERCIAL = frozenset({"N", "NM", "SM"})  # national, state non-member, state member banks
AGE_BANDS = ((0, 3), (3, 6), (6, 11), (11, 21), (21, 51), (51, 101), (101, 400))
PERIODS = ((1977, 1983), (1984, 1993), (1994, 2007), (2008, 2014), (2015, 2026))
SURVIVAL_AGES = (2, 5, 10, 20, 30, 49, 50, 75, 100, 150)
YEAR = 365.25


# ------------------------------------------------------------------ inputs


def sha256(path: Path) -> str:
    """Hex digest of a file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verified(root: Path, entry: Mapping[str, str]) -> Path:
    """Path of a pinned registry file, refused if its bytes differ from the pin."""
    path = root / entry["path"]
    if not path.is_file():
        raise FileNotFoundError(f"Missing pinned input: {entry['path']}")
    if sha256(path) != entry["sha256"]:
        raise ValueError(f"Digest mismatch: {entry['path']}")
    return path


def parse_date(text: str | None) -> date | None:
    """An FDIC date, M/D/YYYY; None for empty values and the 9999 placeholders."""
    if not text:
        return None
    month, day, year = (int(p) for p in text.split("/"))
    if year >= 9000:
        return None
    return date(year, month, day)


def records(payloads: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The data rows of BankFind API pages, checked against the declared total."""
    rows: list[dict[str, Any]] = []
    totals = set()
    for page in payloads:
        totals.add(int(page["meta"]["total"]))
        rows.extend(item["data"] for item in page["data"])
    if len(totals) != 1 or len(rows) != totals.pop():
        raise ValueError("BankFind pages do not add up to their declared total")
    return rows


# ------------------------------------------------------------------ banks


@dataclass(frozen=True, slots=True)
class Bank:
    """One commercial bank under observation, on the age scale (years)."""

    cert: int
    established: date
    entry: date
    exit: date
    failed: bool

    @property
    def entry_age(self) -> float:
        return (self.entry - self.established).days / YEAR

    @property
    def exit_age(self) -> float:
        return (self.exit - self.established).days / YEAR


def failure_dates(failures: Sequence[Mapping[str, Any]]) -> dict[int, date]:
    """Earliest failure date of each certificate (assistance transactions are not failures)."""
    out: dict[int, date] = {}
    for row in failures:
        if row.get("RESTYPE") != "FAILURE" or not row.get("CERT"):
            continue
        when = parse_date(row["FAILDATE"])
        if when is None:
            continue
        cert = int(row["CERT"])
        out[cert] = min(out.get(cert, when), when)
    return out


def build_banks(
    institutions: Sequence[Mapping[str, Any]],
    failed_on: Mapping[int, date],
    snapshot: date,
    window_start: date = WINDOW_START,
) -> tuple[list[Bank], dict[str, int]]:
    """Commercial banks observed from max(insurance date, window start, establishment)."""
    banks: list[Bank] = []
    dropped: Counter[str] = Counter()
    for row in institutions:
        if row.get("BKCLASS") not in COMMERCIAL:
            dropped["not_a_commercial_bank"] += 1
            continue
        established = parse_date(row.get("ESTYMD"))
        insured = parse_date(row.get("INSDATE"))
        if established is None or insured is None:
            dropped["no_establishment_or_insurance_date"] += 1
            continue
        end = parse_date(row.get("ENDEFYMD")) or snapshot
        end = min(end, snapshot)
        cert = int(row["CERT"])
        failed = cert in failed_on
        exit_ = failed_on[cert] if failed else end
        entry = max(insured, window_start, established)
        if exit_ <= entry:
            dropped[
                "left_before_the_window" if exit_ < window_start else "exit_not_after_entry"
            ] += 1
            continue
        banks.append(Bank(cert, established, entry, exit_, failed))
    return banks, dict(dropped)


def failures_by_year(
    failures: Sequence[Mapping[str, Any]], certs: set[int]
) -> list[dict[str, int]]:
    """Commercial-bank failures per year, and how many link to an institution record."""
    years: dict[int, list[int]] = defaultdict(lambda: [0, 0])
    for row in failures:
        if row.get("RESTYPE") != "FAILURE" or row.get("CHCLASS1") not in COMMERCIAL:
            continue
        when = parse_date(row["FAILDATE"])
        if when is None:
            continue
        years[when.year][0] += 1
        if row.get("CERT") and int(row["CERT"]) in certs:
            years[when.year][1] += 1
    return [{"year": y, "failures": v[0], "linked": v[1]} for y, v in sorted(years.items())]


# ------------------------------------------------------------------ estimators


@dataclass(frozen=True, slots=True)
class Step:
    """One event age of a product-limit curve."""

    age: float
    at_risk: int
    events: int
    survival: float
    greenwood: float


def product_limit(
    entry: Sequence[float], exit_: Sequence[float], event: Sequence[bool]
) -> list[Step]:
    """Kaplan-Meier with delayed entry: at risk at t when entry < t <= exit."""
    starts = sorted(entry)
    ends = sorted(exit_)
    counts = Counter(t for t, e in zip(exit_, event, strict=True) if e)
    survival, greenwood = 1.0, 0.0
    steps = [Step(0.0, 0, 0, 1.0, 0.0)]
    for t in sorted(counts):
        at_risk = bisect.bisect_left(starts, t) - bisect.bisect_left(ends, t)
        died = counts[t]
        if at_risk <= 0:
            continue
        survival *= 1 - died / at_risk
        if at_risk > died:
            greenwood += died / (at_risk * (at_risk - died))
        steps.append(Step(t, at_risk, died, survival, greenwood))
    return steps


def survival_at(curve: Sequence[Step], t: float) -> float:
    """S(t) from a product-limit curve."""
    value = 1.0
    for step in curve:
        if step.age > t:
            break
        value = step.survival
    return value


def interval_at(curve: Sequence[Step], t: float, z: float = 1.959964) -> tuple[float, float]:
    """95% log-log interval for S(t)."""
    step = curve[0]
    for s in curve:
        if s.age > t:
            break
        step = s
    if step.survival <= 0.0 or step.survival >= 1.0 or step.greenwood == 0.0:
        return step.survival, step.survival
    spread = z * math.sqrt(step.greenwood) / abs(math.log(step.survival))
    return step.survival ** math.exp(spread), step.survival ** math.exp(-spread)


def at_risk(entry: Sequence[float], exit_: Sequence[float], t: float) -> int:
    """Number under observation at age t."""
    return sum(1 for a, b in zip(entry, exit_, strict=True) if a < t <= b)


def rate(events: int, exposure: float) -> dict[str, float]:
    """Events per 1,000 years of exposure with a log-scale 95% interval."""
    if exposure <= 0:
        return {"events": events, "exposure": exposure, "rate": float("nan"), "lo": 0.0, "hi": 0.0}
    value = 1000 * events / exposure
    if events == 0:
        return {
            "events": 0,
            "exposure": exposure,
            "rate": 0.0,
            "lo": 0.0,
            "hi": 1000 * 3.689 / exposure,
        }
    spread = 1.959964 / math.sqrt(events)
    return {
        "events": events,
        "exposure": exposure,
        "rate": value,
        "lo": value * math.exp(-spread),
        "hi": value * math.exp(spread),
    }


def band_rates(
    entry: Sequence[float],
    exit_: Sequence[float],
    event: Sequence[bool],
    bands: Sequence[tuple[int, int]] = AGE_BANDS,
) -> list[dict[str, Any]]:
    """Failures per 1,000 bank-years by age band, exposure counted from each entry age."""
    out = []
    for lo, hi in bands:
        exposure = sum(max(0.0, min(b, hi) - max(a, lo)) for a, b in zip(entry, exit_, strict=True))
        events = sum(1 for b, e in zip(exit_, event, strict=True) if e and lo <= b < hi)
        out.append({"from": lo, "to": hi, **rate(events, exposure)})
    return out


def year_fraction(day: date) -> float:
    """Calendar time in years, for splitting follow-up by period."""
    start = date(day.year, 1, 1)
    return day.year + (day - start).days / YEAR


def lexis_rates(banks: Sequence[Bank]) -> list[dict[str, Any]]:
    """Failures per 1,000 bank-years by calendar period and age band (Lexis split)."""
    exposure: dict[tuple[int, int], float] = defaultdict(float)
    events: Counter[tuple[int, int]] = Counter()
    for bank in banks:
        t0, t1 = year_fraction(bank.entry), year_fraction(bank.exit)
        birth = year_fraction(bank.established)
        for p, (y0, y1) in enumerate(PERIODS):
            c0, c1 = max(t0, y0), min(t1, y1 + 1)
            if c1 <= c0:
                continue
            for k, (lo, hi) in enumerate(AGE_BANDS):
                a0, a1 = max(c0 - birth, lo), min(c1 - birth, hi)
                if a1 > a0:
                    exposure[(p, k)] += a1 - a0
        if bank.failed:
            when, age = year_fraction(bank.exit), bank.exit_age
            p = next(i for i, (y0, y1) in enumerate(PERIODS) if y0 <= int(when) <= y1)
            k = next(i for i, (lo, hi) in enumerate(AGE_BANDS) if lo <= age < hi)
            events[(p, k)] += 1
    out = []
    for p, (y0, y1) in enumerate(PERIODS):
        for k, (lo, hi) in enumerate(AGE_BANDS):
            out.append(
                {
                    "period": f"{y0}-{y1}",
                    "from": lo,
                    "to": hi,
                    **rate(events[(p, k)], exposure[(p, k)]),
                }
            )
    return out


def lexis_surface(banks: Sequence[Bank], age_step: int = 5, max_age: int = 200) -> dict[str, Any]:
    """Bank-years by calendar year and age group, and every failure as (year, age)."""
    years = list(range(WINDOW_START.year, 2027))
    groups = list(range(0, max_age, age_step))
    grid = [[0.0] * len(groups) for _ in years]
    for bank in banks:
        birth = year_fraction(bank.established)
        t0, t1 = year_fraction(bank.entry), year_fraction(bank.exit)
        for i, y in enumerate(years):
            c0, c1 = max(t0, y), min(t1, y + 1)
            if c1 <= c0:
                continue
            for j, g in enumerate(groups):
                a0, a1 = max(c0 - birth, g), min(c1 - birth, g + age_step)
                if a1 > a0:
                    grid[i][j] += a1 - a0
    points = [[round(year_fraction(b.exit), 3), round(b.exit_age, 2)] for b in banks if b.failed]
    return {"years": years, "age_groups": groups, "bank_years": grid, "failures": points}


# ------------------------------------------------------------------ simulation


SIMULATED_HAZARD = (
    (0, 3, 0.003),
    (3, 6, 0.015),
    (6, 11, 0.012),
    (11, 21, 0.007),
    (21, 51, 0.005),
    (51, 400, 0.002),
)
OTHER_EXIT = 0.02


def piecewise_survival(age: float, hazard: Sequence[tuple[int, int, float]]) -> float:
    """True S(age) under a piecewise-constant hazard."""
    total = 0.0
    for lo, hi, h in hazard:
        if age > lo:
            total += h * (min(age, hi) - lo)
    return math.exp(-total)


def draw_age(rng: Random, hazard: Sequence[tuple[int, int, float]]) -> float:
    """A failure age drawn from a piecewise-constant hazard by inversion."""
    target = -math.log(1 - rng.random())
    for lo, hi, h in hazard:
        width = hi - lo
        if target <= h * width:
            return lo + target / h
        target -= h * width
    return float("inf")


def simulate(
    n: int = 40_000, seed: int = 2026, window: tuple[float, float] = (1977.0, 2026.95)
) -> dict[str, Any]:
    """Banks founded 1850-2026 with a known hazard, observed only inside the window."""
    rng = Random(seed)
    entry, exit_, event = [], [], []
    founded_before = 0
    for _ in range(n):
        birth = rng.uniform(1850.0, window[1])
        fail_age = draw_age(rng, SIMULATED_HAZARD)
        other_age = rng.expovariate(OTHER_EXIT)
        end_age = min(fail_age, other_age, window[1] - birth)
        start_age = max(0.0, window[0] - birth)
        if end_age <= start_age:
            continue  # left before the window: never seen, as in the FDIC records
        founded_before += birth < window[0]
        entry.append(start_age)
        exit_.append(end_age)
        event.append(fail_age <= min(other_age, window[1] - birth))
    delayed = product_limit(entry, exit_, event)
    naive = product_limit([0.0] * len(entry), exit_, event)
    ages = [float(a) for a in range(0, 151)]
    return {
        "n_drawn": n,
        "n_observed": len(entry),
        "observed_founded_before_window": founded_before,
        "failures_observed": sum(event),
        "hazard": [list(h) for h in SIMULATED_HAZARD],
        "other_exit_rate": OTHER_EXIT,
        "ages": ages,
        "true": [piecewise_survival(a, SIMULATED_HAZARD) for a in ages],
        "delayed_entry": [survival_at(delayed, a) for a in ages],
        "naive": [survival_at(naive, a) for a in ages],
    }


# ------------------------------------------------------------------ analysis


def curve_summary(curve: Sequence[Step]) -> dict[str, Any]:
    """S and its interval at the report ages, and a grid for drawing."""
    at = {}
    for a in SURVIVAL_AGES:
        lo, hi = interval_at(curve, a)
        at[str(a)] = {"survival": survival_at(curve, a), "lo": lo, "hi": hi}
    grid = [[a / 2, survival_at(curve, a / 2)] for a in range(0, 321)]
    return {"at": at, "grid": grid}


def window_sensitivity(
    institutions: Sequence[Mapping[str, Any]],
    failed_on: Mapping[int, date],
    snapshot: date,
    starts: Sequence[int] = (1970, 1977, 1985, 1995),
) -> list[dict[str, Any]]:
    """The delayed-entry estimates with the window opened in other years."""
    out = []
    for year in starts:
        banks, _ = build_banks(institutions, failed_on, snapshot, date(year, 1, 1))
        entry = [b.entry_age for b in banks]
        exit_ = [b.exit_age for b in banks]
        event = [b.failed for b in banks]
        curve = product_limit(entry, exit_, event)
        out.append(
            {
                "window_start": year,
                "banks": len(banks),
                "failures": sum(event),
                "survival_10": survival_at(curve, 10),
                "survival_50": survival_at(curve, 50),
                "hazard": band_rates(entry, exit_, event),
            }
        )
    return out


def analyse(
    institutions: Sequence[Mapping[str, Any]],
    failures: Sequence[Mapping[str, Any]],
    snapshot: date,
) -> dict[str, Any]:
    """Every number the article reports."""
    certs = {int(r["CERT"]) for r in institutions}
    failed_on = failure_dates(failures)
    banks, dropped = build_banks(institutions, failed_on, snapshot)
    entry = [b.entry_age for b in banks]
    exit_ = [b.exit_age for b in banks]
    event = [b.failed for b in banks]
    zeros = [0.0] * len(banks)
    delayed = product_limit(entry, exit_, event)
    naive = product_limit(zeros, exit_, event)
    de_novo = [i for i, b in enumerate(banks) if b.established >= WINDOW_START]
    de_novo_curve = product_limit(
        [entry[i] for i in de_novo], [exit_[i] for i in de_novo], [event[i] for i in de_novo]
    )
    by_year = failures_by_year(failures, certs)
    resolution = Counter(r.get("RESTYPE") for r in failures)
    no_cert = [r for r in failures if r.get("RESTYPE") == "FAILURE" and not r.get("CERT")]
    risk_ages = [0.5, 1, 2, 5, 10, 20, 50, 100, 150, 200]
    return {
        "data": {
            "institutions": len(institutions),
            "failure_records": len(failures),
            "failures": resolution.get("FAILURE", 0),
            "assistance": resolution.get("ASSISTANCE", 0),
            "failures_without_certificate": len(no_cert),
            "failures_without_certificate_before_1970": sum(
                1 for r in no_cert if int(str(r["FAILYR"])) < 1970
            ),
            "commercial_bank_failures_by_year": by_year,
            "snapshot": snapshot.isoformat(),
            "window_start": WINDOW_START.isoformat(),
        },
        "banks": {
            "n": len(banks),
            "failures": sum(event),
            "dropped": dropped,
            "alive_at_window_start": sum(1 for b in banks if b.entry == WINDOW_START),
            "other_exits_in_window": sum(1 for b in banks if not b.failed and b.exit < snapshot),
            "open_at_snapshot": sum(1 for b in banks if not b.failed and b.exit >= snapshot),
            "entered_after_age_1": sum(1 for a in entry if a > 1),
            "founded_in_window": len(de_novo),
            "founded_in_window_failures": sum(event[i] for i in de_novo),
            "entry_age_median": sorted(entry)[len(entry) // 2],
            "founded_before_1900": sum(1 for b in banks if b.established.year < 1900),
            "exposure_delayed": sum(b - a for a, b in zip(entry, exit_, strict=True)),
            "exposure_naive": sum(exit_),
        },
        "survival": {
            "delayed_entry": curve_summary(delayed),
            "naive": curve_summary(naive),
            "founded_in_window": curve_summary(de_novo_curve),
            "at_risk": {
                str(a): {
                    "delayed_entry": at_risk(entry, exit_, a),
                    "naive": at_risk(zeros, exit_, a),
                }
                for a in risk_ages
            },
            "at_risk_grid": [
                [float(a), at_risk(entry, exit_, a), at_risk(zeros, exit_, a)]
                for a in range(1, 201, 2)
            ],
        },
        "hazard": {
            "delayed_entry": band_rates(entry, exit_, event),
            "naive": band_rates(zeros, exit_, event),
            "founded_in_window": band_rates(
                [entry[i] for i in de_novo],
                [exit_[i] for i in de_novo],
                [event[i] for i in de_novo],
            ),
        },
        "lexis_rates": lexis_rates(banks),
        "lexis_surface": lexis_surface(banks),
        "simulation": simulate(),
        "window_sensitivity": window_sensitivity(institutions, failed_on, snapshot),
    }


def load(
    registry: Path, inputs: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The verified institution pages and failure list."""
    pages = [
        json.loads(verified(registry, e).read_text(encoding="utf-8"))
        for e in inputs["fdic_institutions"]
    ]
    failures_page = json.loads(
        verified(registry, inputs["fdic_failures"]).read_text(encoding="utf-8")
    )
    return records(pages), records([failures_page])


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    inputs = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
    institutions, failures = load(args.registry, inputs)
    results = analyse(institutions, failures, date.fromisoformat(inputs["snapshot_date"]))
    results["inputs"] = {
        "registry_commit": inputs["registry_commit"],
        "files": [e["path"] for e in inputs["fdic_institutions"]]
        + [inputs["fdic_failures"]["path"]],
    }
    args.output.mkdir(parents=False, exist_ok=False)
    (args.output / "results.json").write_text(
        json.dumps(results, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
