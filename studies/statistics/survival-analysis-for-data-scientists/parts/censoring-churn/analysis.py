"""Right censoring, Kaplan-Meier and churn labels on Online Retail II (Part 1).

python analysis.py --registry /path/to/data-checkout --output /path/to/new-dir

Reads the UCI workbook pinned in inputs.json (its SHA-256 is checked before it
is read), with the standard library only: the workbook is parsed as the zip of
XML files it is. Writes results.json, which figures.py and the article use.
Every quantity in the article comes from that file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import zipfile
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
EXCEL_EPOCH = date(1899, 12, 30)

# Calendar, as Excel day numbers
FIRST_DAY = 40148  # 2009-12-01, first day in the data
LAST_DAY = 40886  # 2011-12-09, last day in the data
SECOND_SHEET_FROM = 40522  # 2010-12-10: the second sheet repeats 1 to 9 December 2010
NEW_FROM = FIRST_DAY + 365  # 2010-12-01: first purchase after a one-year burn-in counts as new
CUTOFF = 40521  # 2010-12-09: one year of history before, one year of outcome after
HORIZON = 90
WINDOWS = (30, 60, 90, 120, 180, 270, 365)
RECENCY_BANDS = ((0, 30), (30, 60), (60, 90), (90, 120), (120, 180), (180, 270), (270, 374))
FREQUENCY_BANDS = ((1, 1), (2, 3), (4, 9), (10, 10_000))

# Stock codes that are charges, fees, postage or adjustments rather than products
SERVICE_CODES = frozenset(
    {"POST", "DOT", "M", "m", "C2", "D", "S", "BANK CHARGES", "ADJUST", "AMAZONFEE", "PADS"}
    | {"CRUK", "B", "TEST001", "TEST002"}
)


def day_to_date(day: int) -> date:
    """Calendar date of an Excel day number."""
    return EXCEL_EPOCH + timedelta(days=day)


def month_of(day: int) -> str:
    """YYYY-MM of an Excel day number."""
    return day_to_date(day).strftime("%Y-%m")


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


@dataclass(frozen=True, slots=True)
class Line:
    """One invoice line of the workbook."""

    sheet: int
    invoice: str
    stock_code: str
    quantity: float
    day_number: float
    price: float
    customer: str
    country: str


def _shared_strings(book: zipfile.ZipFile) -> list[str]:
    strings: list[str] = []
    if "xl/sharedStrings.xml" not in book.namelist():
        return strings
    with book.open("xl/sharedStrings.xml") as handle:
        for _, element in ElementTree.iterparse(handle, events=("end",)):
            if element.tag == NS + "si":
                strings.append("".join(t.text or "" for t in element.iter(NS + "t")))
                element.clear()
    return strings


def _cell_value(cell: ElementTree.Element, strings: Sequence[str]) -> str:
    kind = cell.get("t")
    if kind == "inlineStr":
        return "".join(t.text or "" for t in cell.iter(NS + "t"))
    value = cell.find(NS + "v")
    if value is None or value.text is None:
        return ""
    return strings[int(value.text)] if kind == "s" else value.text


def read_lines(path: Path) -> Iterator[Line]:
    """Every data row of both sheets, header rows skipped."""
    columns = "ABCDEFGH"
    with zipfile.ZipFile(path) as book:
        strings = _shared_strings(book)
        sheets = sorted(n for n in book.namelist() if n.startswith("xl/worksheets/sheet"))
        for number, name in enumerate(sheets, start=1):
            with book.open(name) as handle:
                header = True
                for _, element in ElementTree.iterparse(handle, events=("end",)):
                    if element.tag != NS + "row":
                        continue
                    values: dict[str, str] = {}
                    for cell in element.iter(NS + "c"):
                        reference = cell.get("r") or ""
                        values["".join(ch for ch in reference if ch.isalpha())] = _cell_value(
                            cell, strings
                        )
                    element.clear()
                    if header:
                        header = False
                        continue
                    row = [values.get(c, "") for c in columns]
                    if not row[4]:
                        continue
                    yield Line(
                        sheet=number,
                        invoice=row[0],
                        stock_code=row[1],
                        quantity=float(row[3] or 0),
                        day_number=float(row[4]),
                        price=float(row[5] or 0),
                        customer=row[6],
                        country=row[7],
                    )


@dataclass
class Purchases:
    """Purchase days per customer: spend on products, net of nothing, by Excel day."""

    spend: dict[str, dict[int, float]]
    country: dict[str, str]
    counts: dict[str, int]


def clean(lines: Iterator[Line] | Sequence[Line]) -> Purchases:
    """Drop the repeated December 2010 rows, cancellations, charges and lines without a customer."""
    spend: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    countries: dict[str, Counter[str]] = defaultdict(Counter)
    counts: Counter[str] = Counter()
    overlap: set[str] = set()
    for line in lines:
        counts["rows"] += 1
        if line.sheet == 2 and line.day_number < SECOND_SHEET_FROM:
            counts["repeated_rows_dropped"] += 1
            overlap.add(line.invoice)
            continue
        if not line.customer:
            counts["no_customer"] += 1
            continue
        if line.invoice[:1] in ("C", "A"):
            counts["cancellation_or_adjustment"] += 1
            continue
        if line.stock_code in SERVICE_CODES:
            counts["charge_or_fee"] += 1
            continue
        if line.quantity <= 0 or line.price <= 0:
            counts["non_positive"] += 1
            continue
        counts["kept"] += 1
        customer = str(int(float(line.customer)))
        spend[customer][int(line.day_number)] += line.quantity * line.price
        countries[customer][line.country] += 1
    counts["repeated_invoices"] = len(overlap)
    country = {c: tally.most_common(1)[0][0] for c, tally in countries.items()}
    return Purchases(
        spend={c: dict(days) for c, days in spend.items()}, country=country, counts=dict(counts)
    )


# ------------------------------------------------------------------ estimators


@dataclass(frozen=True, slots=True)
class Step:
    """One event time of a Kaplan-Meier curve."""

    time: float
    at_risk: int
    events: int
    survival: float
    greenwood: float


def kaplan_meier(times: Sequence[float], events: Sequence[int]) -> list[Step]:
    """Product-limit estimate with Greenwood's sum, one step per distinct event time."""
    if len(times) != len(events):
        raise ValueError("times and events differ in length")
    data = sorted(zip(times, events, strict=True))
    at_risk = len(data)
    survival, greenwood, i = 1.0, 0.0, 0
    steps = [Step(0.0, at_risk, 0, 1.0, 0.0)]
    while i < len(data):
        t = data[i][0]
        died = censored = 0
        while i < len(data) and data[i][0] == t:
            if data[i][1]:
                died += 1
            else:
                censored += 1
            i += 1
        if died:
            survival *= 1 - died / at_risk
            if at_risk > died:
                greenwood += died / (at_risk * (at_risk - died))
            steps.append(Step(t, at_risk, died, survival, greenwood))
        at_risk -= died + censored
    return steps


def step_at(curve: Sequence[Step], t: float) -> Step:
    """The curve's last step at or before t."""
    current = curve[0]
    for step in curve:
        if step.time > t:
            break
        current = step
    return current


def survival_at(curve: Sequence[Step], t: float) -> float:
    """S(t) from a Kaplan-Meier curve."""
    return step_at(curve, t).survival


def interval(curve: Sequence[Step], t: float, z: float = 1.959964) -> tuple[float, float]:
    """95% log-log interval for S(t)."""
    step = step_at(curve, t)
    s = step.survival
    if s <= 0.0 or s >= 1.0 or step.greenwood == 0.0:
        return s, s
    spread = z * math.sqrt(step.greenwood) / abs(math.log(s))
    return s ** math.exp(spread), s ** math.exp(-spread)


def median_time(curve: Sequence[Step]) -> float | None:
    """First event time at which S falls to 0.5 or below, if it does."""
    for step in curve:
        if step.survival <= 0.5:
            return step.time
    return None


def restricted_mean(curve: Sequence[Step], tau: float) -> float:
    """Area under S from 0 to tau."""
    area, last_t, last_s = 0.0, 0.0, 1.0
    for step in curve[1:]:
        if step.time >= tau:
            break
        area += last_s * (step.time - last_t)
        last_t, last_s = step.time, step.survival
    return area + last_s * (tau - last_t)


def chi2_1_p(statistic: float) -> float:
    """Upper tail of a chi-squared variable with one degree of freedom."""
    return math.erfc(math.sqrt(max(statistic, 0.0) / 2.0))


def log_rank(
    times: Sequence[float], events: Sequence[int], group: Sequence[int]
) -> dict[str, float]:
    """Two-group log-rank test: observed and expected events in group 1, chi-squared, p."""
    data = sorted(zip(times, events, group, strict=True))
    n1 = sum(1 for g in group if g)
    n = len(data)
    observed = expected = variance = 0.0
    i = 0
    while i < len(data):
        t = data[i][0]
        d = d1 = c = c1 = 0
        while i < len(data) and data[i][0] == t:
            if data[i][1]:
                d += 1
                d1 += data[i][2]
            else:
                c += 1
                c1 += data[i][2]
            i += 1
        if d and n > 1:
            observed += d1
            expected += d * n1 / n
            variance += d * (n1 / n) * (1 - n1 / n) * (n - d) / (n - 1)
        n -= d + c
        n1 -= d1 + c1
    statistic = (observed - expected) ** 2 / variance if variance > 0 else 0.0
    return {
        "observed": observed,
        "expected": expected,
        "chi2": statistic,
        "p": chi2_1_p(statistic),
    }


def _solve(matrix: Sequence[Sequence[float]], vector: Sequence[float]) -> list[float]:
    size = len(vector)
    rows = [[*matrix[i], vector[i]] for i in range(size)]
    for col in range(size):
        pivot = max(range(col, size), key=lambda r: abs(rows[r][col]))
        rows[col], rows[pivot] = rows[pivot], rows[col]
        if abs(rows[col][col]) < 1e-14:
            raise ValueError("singular matrix")
        for r in range(size):
            if r != col:
                factor = rows[r][col] / rows[col][col]
                rows[r] = [a - factor * b for a, b in zip(rows[r], rows[col], strict=True)]
    return [rows[i][size] / rows[i][i] for i in range(size)]


def _inverse_diagonal(matrix: Sequence[Sequence[float]]) -> list[float]:
    size = len(matrix)
    return [_solve(matrix, [1.0 if i == j else 0.0 for i in range(size)])[j] for j in range(size)]


def logistic(rows: Sequence[Sequence[float]], labels: Sequence[int]) -> dict[str, list[float]]:
    """Logistic regression by Newton-Raphson; rows include the intercept column."""
    k = len(rows[0])
    beta = [0.0] * k
    hessian = [[0.0] * k for _ in range(k)]
    for _ in range(50):
        gradient = [0.0] * k
        hessian = [[0.0] * k for _ in range(k)]
        for x, y in zip(rows, labels, strict=True):
            eta = sum(b * v for b, v in zip(beta, x, strict=True))
            p = 1.0 / (1.0 + math.exp(-eta))
            for i in range(k):
                gradient[i] += (y - p) * x[i]
                for j in range(k):
                    hessian[i][j] += p * (1 - p) * x[i] * x[j]
        step = _solve(hessian, gradient)
        beta = [b + s for b, s in zip(beta, step, strict=True)]
        if max(abs(s) for s in step) < 1e-10:
            break
    return {"coef": beta, "se": [math.sqrt(v) for v in _inverse_diagonal(hessian)]}


def cox(
    rows: Sequence[Sequence[float]], times: Sequence[float], events: Sequence[int]
) -> dict[str, list[float]]:
    """Cox proportional hazards by Newton-Raphson on Breslow's partial likelihood."""
    k = len(rows[0])
    order = sorted(range(len(times)), key=lambda i: -times[i])
    beta = [0.0] * k
    hessian = [[0.0] * k for _ in range(k)]
    for _ in range(50):
        gradient = [0.0] * k
        hessian = [[0.0] * k for _ in range(k)]
        s0 = 0.0
        s1 = [0.0] * k
        s2 = [[0.0] * k for _ in range(k)]
        i = 0
        while i < len(order):
            t = times[order[i]]
            j = i
            while j < len(order) and times[order[j]] == t:
                x = rows[order[j]]
                w = math.exp(sum(b * v for b, v in zip(beta, x, strict=True)))
                s0 += w
                for a in range(k):
                    s1[a] += w * x[a]
                    for c in range(k):
                        s2[a][c] += w * x[a] * x[c]
                j += 1
            for m in range(i, j):
                if events[order[m]]:
                    x = rows[order[m]]
                    for a in range(k):
                        gradient[a] += x[a] - s1[a] / s0
                        for c in range(k):
                            hessian[a][c] += s2[a][c] / s0 - s1[a] * s1[c] / s0**2
            i = j
        step = _solve(hessian, gradient)
        beta = [b + s for b, s in zip(beta, step, strict=True)]
        if max(abs(s) for s in step) < 1e-10:
            break
    return {"coef": beta, "se": [math.sqrt(v) for v in _inverse_diagonal(hessian)]}


# ------------------------------------------------------------------ analysis


@dataclass(frozen=True, slots=True)
class NewCustomer:
    """A customer first seen after the burn-in, followed to the second purchase day."""

    customer: str
    first_day: int
    time: int
    event: int
    first_spend: float
    uk: bool

    @property
    def follow_up(self) -> int:
        return LAST_DAY - self.first_day


def new_customers(purchases: Purchases) -> list[NewCustomer]:
    """Customers whose first purchase day is on or after NEW_FROM."""
    out = []
    for customer, days in purchases.spend.items():
        ordered = sorted(days)
        first = ordered[0]
        if first < NEW_FROM:
            continue
        repeat = len(ordered) > 1
        out.append(
            NewCustomer(
                customer=customer,
                first_day=first,
                time=(ordered[1] - first) if repeat else (LAST_DAY - first),
                event=1 if repeat else 0,
                first_spend=days[first],
                uk=purchases.country[customer] == "United Kingdom",
            )
        )
    return sorted(out, key=lambda c: (c.first_day, c.customer))


def _naive(group: Sequence[NewCustomer], horizon: int) -> float:
    return sum(1 for c in group if c.event and c.time <= horizon) / len(group)


def _complete(group: Sequence[NewCustomer], horizon: int) -> tuple[float | None, int]:
    full = [c for c in group if c.follow_up >= horizon]
    if not full:
        return None, 0
    return _naive(full, horizon), len(full)


def _km_at(group: Sequence[NewCustomer], horizon: int) -> dict[str, float] | None:
    """Kaplan-Meier repeat probability at the horizon, or None when no one is followed that long."""
    if max(c.time for c in group) < horizon:
        return None
    curve = kaplan_meier([c.time for c in group], [c.event for c in group])
    lo, hi = interval(curve, horizon)
    return {"value": 1 - survival_at(curve, horizon), "lo": 1 - hi, "hi": 1 - lo}


def cohort_table(
    group: Sequence[NewCustomer], horizons: Sequence[int] = (30, HORIZON)
) -> list[dict[str, Any]]:
    """Repeat within each horizon by month of first purchase, three ways."""
    months: dict[str, list[NewCustomer]] = defaultdict(list)
    for c in group:
        months[month_of(c.first_day)].append(c)
    table = []
    for month in sorted(months):
        members = months[month]
        row: dict[str, Any] = {
            "month": month,
            "n": len(members),
            "max_follow_up": max(c.follow_up for c in members),
        }
        for horizon in horizons:
            complete, complete_n = _complete(members, horizon)
            row[str(horizon)] = {
                "short_follow_up": sum(1 for c in members if c.follow_up < horizon),
                "naive": _naive(members, horizon),
                "complete_case": complete,
                "complete_case_n": complete_n,
                "kaplan_meier": _km_at(members, horizon),
            }
        table.append(row)
    return table


def curve_points(curve: Sequence[Step], until: int) -> list[list[float]]:
    """S at every day from 0 to until, for drawing."""
    return [[float(t), survival_at(curve, t)] for t in range(until + 1)]


def share(flags: Sequence[bool]) -> float | None:
    """Share of true flags, None for an empty group."""
    return sum(flags) / len(flags) if flags else None


def label_backtest(purchases: Purchases) -> dict[str, Any]:
    """Inactivity labels set at CUTOFF, checked against purchases in the following 365 days."""
    history = {c: sorted(d for d in days if d < CUTOFF) for c, days in purchases.spend.items()}
    history = {c: d for c, d in history.items() if d}
    recency = {c: CUTOFF - d[-1] for c, d in history.items()}
    returns = {
        c: min((d - CUTOFF for d in purchases.spend[c] if d >= CUTOFF), default=None)
        for c in history
    }
    back_365 = {c: r is not None and r < 365 for c, r in returns.items()}
    back_90 = {c: r is not None and r < 90 for c, r in returns.items()}
    windows = []
    for w in WINDOWS:
        churned = [c for c in history if recency[c] > w]
        active = [c for c in history if recency[c] <= w]
        windows.append(
            {
                "window": w,
                "labelled_churned": len(churned),
                "labelled_churned_share": len(churned) / len(history),
                "churned_who_returned": share([back_365[c] for c in churned]),
                "active_who_did_not_return": share([not back_365[c] for c in active]),
            }
        )
    bands = []
    for lo, hi in RECENCY_BANDS:
        members = [c for c in history if lo <= recency[c] < hi]
        bands.append(
            {
                "from": lo,
                "to": hi,
                "n": len(members),
                "return_365": share([back_365[c] for c in members]),
                "return_90": share([back_90[c] for c in members]),
            }
        )
    frequency = []
    for lo, hi in FREQUENCY_BANDS:
        members = [c for c in history if lo <= len(history[c]) <= hi]
        if not members:
            continue
        times = []
        for c in members:
            back = returns[c]
            times.append(float(back) if back is not None and back < 365 else 365.0)
        events = [1 if back_365[c] else 0 for c in members]
        curve = kaplan_meier(times, events)
        ordered_recency = sorted(recency[c] for c in members)
        frequency.append(
            {
                "from": lo,
                "to": hi,
                "n": len(members),
                "return_90": share([back_90[c] for c in members]),
                "return_365": share([back_365[c] for c in members]),
                "median_recency": ordered_recency[len(ordered_recency) // 2],
                "curve": [[float(t), 1 - survival_at(curve, t)] for t in range(0, 366, 5)],
            }
        )
    return {
        "cutoff": day_to_date(CUTOFF).isoformat(),
        "customers": len(history),
        "returned_365": sum(back_365.values()),
        "windows": windows,
        "recency": bands,
        "frequency": frequency,
    }


def gap_tail(purchases: Purchases) -> dict[str, float]:
    """S(t) of the time between consecutive purchase days of a customer, censored at LAST_DAY."""
    times: list[float] = []
    events: list[int] = []
    for days in purchases.spend.values():
        ordered = sorted(days)
        for a, b in pairwise(ordered):
            times.append(b - a)
            events.append(1)
        times.append(LAST_DAY - ordered[-1])
        events.append(0)
    curve = kaplan_meier(times, events)
    return {str(t): survival_at(curve, t) for t in (90, 180, 365)}


FEATURES = ("log_first_spend", "uk", "months_since_start")
SEASON_FEATURES = (*FEATURES, "december", "autumn")


def feature_row(c: NewCustomer, season: bool) -> list[float]:
    """Covariates at the first purchase: spend, country, acquisition date and season."""
    month = day_to_date(c.first_day).month
    row = [math.log(c.first_spend), 1.0 if c.uk else 0.0, (c.first_day - NEW_FROM) / 30.0]
    if season:
        row += [1.0 if month == 12 else 0.0, 1.0 if month in (9, 10, 11) else 0.0]
    return row


def _named(fit: Mapping[str, list[float]], names: Sequence[str]) -> dict[str, dict[str, float]]:
    return {n: {"coef": b, "se": s} for n, b, s in zip(names, fit["coef"], fit["se"], strict=True)}


def models(group: Sequence[NewCustomer], horizon: int = HORIZON) -> dict[str, Any]:
    """A classifier on the naive label, the same on complete cases, and a Cox model."""
    out: dict[str, Any] = {}
    for season in (False, True):
        names = SEASON_FEATURES if season else FEATURES
        rows = [feature_row(c, season) for c in group]
        label = [1 if c.event and c.time <= horizon else 0 for c in group]
        full = [i for i, c in enumerate(group) if c.follow_up >= horizon]
        suffix = "_season" if season else ""
        out["naive_logistic" + suffix] = _named(
            logistic([[1.0, *r] for r in rows], label), ("intercept", *names)
        )
        out["complete_case_logistic" + suffix] = _named(
            logistic([[1.0, *rows[i]] for i in full], [label[i] for i in full]),
            ("intercept", *names),
        )
        out["cox" + suffix] = _named(
            cox(rows, [float(c.time) for c in group], [c.event for c in group]), names
        )
    out["complete_case_n"] = sum(1 for c in group if c.follow_up >= horizon)
    return out


def analyse(lines: Iterator[Line] | Sequence[Line]) -> dict[str, Any]:
    """Every number the article reports."""
    purchases = clean(lines)
    first_seen = Counter(month_of(min(days)) for days in purchases.spend.values())
    group = new_customers(purchases)
    curve = kaplan_meier([c.time for c in group], [c.event for c in group])
    horizons = {}
    for h in (30, 60, 90, 180, 270, 365):
        lo, hi = interval(curve, h)
        horizons[str(h)] = {"repeat": 1 - survival_at(curve, h), "lo": 1 - hi, "hi": 1 - lo}
    complete, complete_n = _complete(group, HORIZON)
    cohorts = cohort_table(group)
    weighted = [row[str(HORIZON)] | {"n": row["n"]} for row in cohorts]
    weighted = [row for row in weighted if row["kaplan_meier"] is not None]
    cohort_weighted = sum(r["n"] * r["kaplan_meier"]["value"] for r in weighted) / sum(
        r["n"] for r in weighted
    )
    naive_share = [
        [float(t), sum(1 for c in group if c.event and c.time <= t) / len(group)]
        for t in range(366)
    ]
    december = [1 if month_of(c.first_day) == "2010-12" else 0 for c in group]
    median_spend = sorted(c.first_spend for c in group)[len(group) // 2]
    times = [float(c.time) for c in group]
    events = [c.event for c in group]
    return {
        "data": {
            **purchases.counts,
            "customers": len(purchases.spend),
            "purchase_days": sum(len(d) for d in purchases.spend.values()),
            "first_seen_by_month": dict(sorted(first_seen.items())),
            "gap_survival": gap_tail(purchases),
            "first_day": day_to_date(FIRST_DAY).isoformat(),
            "last_day": day_to_date(LAST_DAY).isoformat(),
            "new_from": day_to_date(NEW_FROM).isoformat(),
        },
        "new_customers": {
            "n": len(group),
            "repeaters": sum(events),
            "uk": sum(1 for c in group if c.uk),
            "horizons": horizons,
            "median_days": median_time(curve),
            "restricted_mean_180": restricted_mean(curve, 180),
            "restricted_mean_365": restricted_mean(curve, 365),
            "curve": curve_points(curve, 365),
            "naive_share": naive_share,
            "follow_up": [[c.first_day - NEW_FROM, c.time, c.event] for c in group],
        },
        "pooled_90": {
            "naive": _naive(group, HORIZON),
            "complete_case": complete,
            "complete_case_n": complete_n,
            "kaplan_meier": horizons[str(HORIZON)]["repeat"],
            "cohort_weighted_kaplan_meier": cohort_weighted,
        },
        "cohorts": cohorts,
        "log_rank": {
            "december_2010_vs_rest": log_rank(times, events, december),
            "uk_vs_rest": log_rank(times, events, [1 if c.uk else 0 for c in group]),
            "first_spend_above_median": log_rank(
                times, events, [1 if c.first_spend > median_spend else 0 for c in group]
            ),
        },
        "labels": label_backtest(purchases),
        "models": models(group),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    inputs = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
    workbook = verified(args.registry, inputs["online_retail_ii"])
    results = analyse(read_lines(workbook))
    results["inputs"] = {
        "registry_commit": inputs["registry_commit"],
        "path": inputs["online_retail_ii"]["path"],
        "sha256": inputs["online_retail_ii"]["sha256"],
    }
    args.output.mkdir(parents=False, exist_ok=False)
    (args.output / "results.json").write_text(
        json.dumps(results, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
