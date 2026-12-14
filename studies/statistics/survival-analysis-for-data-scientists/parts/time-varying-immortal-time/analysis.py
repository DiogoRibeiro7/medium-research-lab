"""Part 4: a time-varying covariate and immortal-time bias, on Cross Validated answerers.

python analysis.py --registry /path/to/data --output /path/to/new-dir

Reads the aggregate risk sets of Cross Validated answerers pinned in
inputs.json (Stack Exchange data dump, 2025-12-31 release, CC BY-SA): for each
day since a user's first answer, the answerers at risk of stopping and the
number who stopped, by year of first answer and by acceptance status. The
registry keeps no row per user, and none is needed: these counts are the
sufficient statistics of a Cox model with one binary covariate.

The question is whether having an answer accepted is associated with users
answering for longer. The script compares the naive analysis, which classifies
each user once by whether an answer was ever accepted, with acceptance as a
time-varying covariate, with landmark analyses at 7, 30, 90 and 365 days, and
with a simulation in which acceptance has no effect at all. Standard library
only. Every number goes to results.json.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
Z = 1.959964
CURVE_DAYS = (1, 2, 7, 30, 90, 180, 365, 730, 1095, 1826, 3652)
LANDMARKS = (7, 30, 90, 365)
SIM_SEED = 2026
SIM_REPLICATES = 40
SIM_USERS = 20_000
SIM_HORIZON = 3652


# ---------------------------------------------------------------- inputs


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def verified(root: Path, entry: Mapping[str, str]) -> Path:
    """Path of a pinned registry file, refused if its bytes differ from the pin."""
    path = root / entry["path"]
    if not path.is_file():
        raise FileNotFoundError(f"Missing pinned input: {entry['path']}")
    if sha256(path) != entry["sha256"]:
        raise ValueError(f"Digest mismatch: {entry['path']}")
    return path


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


# ------------------------------------------------------------ risk sets


@dataclass(frozen=True)
class EventTime:
    t: int
    deaths: tuple[int, int]  # group 0, group 1
    at_risk: tuple[int, int]


Cells = dict[tuple[Any, int], list[list[int]]]  # (stratum, day) -> [[n0, n1], [d0, d1]]


def cells(rows: Iterable[Mapping[str, str]], time: str, group: str, stratum: str | None) -> Cells:
    out: Cells = defaultdict(lambda: [[0, 0], [0, 0]])
    for row in rows:
        key = (row[stratum] if stratum else 0, int(row[time]))
        g = int(row[group])
        out[key][0][g] += int(row["at_risk"])
        out[key][1][g] += int(row["stopped"])
    return out


def event_table(table: Cells) -> list[EventTime]:
    """Failure days with deaths and risk sets per group; within strata when the keys carry one."""
    return [
        EventTime(t, (d[0], d[1]), (n[0], n[1]))
        for (_, t), (n, d) in sorted(table.items())
        if d[0] + d[1] and n[0] + n[1]
    ]


# ----------------------------------------------------------- estimators


def product_limit(table: Cells) -> dict[int, list[float]]:
    """Product-limit by group at each day of a pooled table (Kaplan-Meier, or Simon-Makuch
    when group membership changes over time), with Greenwood sums."""
    survival = [1.0, 1.0]
    greenwood = [0.0, 0.0]
    started = [False, False]
    out: dict[int, list[float]] = {}
    for (_, t), (n, d) in sorted(table.items()):
        for g in (0, 1):
            if n[g]:
                started[g] = True
                survival[g] *= 1 - d[g] / n[g]
                if n[g] > d[g]:
                    greenwood[g] += d[g] / (n[g] * (n[g] - d[g]))
        out[t] = [survival[0], survival[1], greenwood[0], greenwood[1], n[0], n[1]]
    return out


def curve_at(curve: Mapping[int, list[float]], day: int) -> list[float] | None:
    days = [t for t in curve if t <= day]
    return curve[max(days)] if days else None


@dataclass
class CoxFit:
    beta: float
    se: float
    loglik: float
    loglik_null: float
    events: int


def fit_cox(table: Sequence[EventTime]) -> CoxFit:
    """Breslow partial likelihood for one binary covariate, Newton-Raphson."""

    def evaluate(beta: float) -> tuple[float, float, float]:
        loglik = score = info = 0.0
        w = math.exp(beta)
        for row in table:
            n0, n1 = row.at_risk
            d = row.deaths[0] + row.deaths[1]
            s0 = n0 + n1 * w
            p = n1 * w / s0
            loglik += row.deaths[1] * beta - d * math.log(s0)
            score += row.deaths[1] - d * p
            info += d * p * (1 - p)
        return loglik, score, info

    beta = 0.0
    null, score, info = evaluate(beta)
    loglik = null
    for _ in range(100):
        step = score / info
        while True:
            new, new_score, new_info = evaluate(beta + step)
            if new >= loglik - 1e-12 or abs(step) < 1e-12:
                break
            step /= 2
        converged = abs(new - loglik) < 1e-12
        beta, loglik, score, info = beta + step, new, new_score, new_info
        if converged:
            break
    events = sum(r.deaths[0] + r.deaths[1] for r in table)
    return CoxFit(beta=beta, se=1 / math.sqrt(info), loglik=loglik, loglik_null=null, events=events)


def ratio(fit: CoxFit) -> dict[str, float]:
    return {
        "hr": math.exp(fit.beta),
        "low": math.exp(fit.beta - Z * fit.se),
        "high": math.exp(fit.beta + Z * fit.se),
        "coef": fit.beta,
        "se": fit.se,
        "events": fit.events,
        "lr_chi2": 2 * (fit.loglik - fit.loglik_null),
    }


# ------------------------------------------------------------ simulation


def simulate(rng: random.Random, users: int = SIM_USERS) -> tuple[Cells, Cells]:
    """Answerers whose stopping does not depend on acceptance at all.

    About two in three answer once. The others answer at a rate of one answer every
    20 days until they stop, at a time drawn from a Weibull distribution with shape
    0.6 and scale 300 days. Each answer is accepted with probability 0.25 after an
    exponential delay with a mean of 4 days, whether or not its author has stopped.
    Follow-up ends after SIM_HORIZON days.
    """
    naive: Cells = defaultdict(lambda: [[0, 0], [0, 0]])
    varying: Cells = defaultdict(lambda: [[0, 0], [0, 0]])
    naive_at = [[0] * (SIM_HORIZON + 2) for _ in (0, 1)]
    varying_at = [[0] * (SIM_HORIZON + 2) for _ in (0, 1)]
    for _ in range(users):
        if rng.random() < 0.65:
            last = 0.0
            answers = [0.0]
        else:
            last = rng.weibullvariate(300, 0.6)
            answers = [0.0]
            t = rng.expovariate(1 / 20)
            while t < last:
                answers.append(t)
                t += rng.expovariate(1 / 20)
            answers.append(last)
        stopped = last < SIM_HORIZON - 1
        exit_ = int(last) + 1 if stopped else SIM_HORIZON
        accepted = [a + rng.expovariate(1 / 4) for a in answers if rng.random() < 0.25]
        first = int(min(accepted)) + 1 if accepted else None
        if first is not None and first > SIM_HORIZON:
            first = None
        ever = int(first is not None)
        naive_at[ever][1] += 1
        naive_at[ever][exit_ + 1] -= 1
        if stopped:
            naive[(0, exit_)][1][ever] += 1
        if first is None or first >= exit_:
            varying_at[0][1] += 1
            varying_at[0][exit_ + 1] -= 1
            if stopped:
                varying[(0, exit_)][1][0] += 1
        else:
            varying_at[0][1] += 1
            varying_at[0][first + 1] -= 1
            varying_at[1][first + 1] += 1
            varying_at[1][exit_ + 1] -= 1
            if stopped:
                varying[(0, exit_)][1][1] += 1
    for table, diffs in ((naive, naive_at), (varying, varying_at)):
        running = [0, 0]
        for t in range(1, SIM_HORIZON + 1):
            for g in (0, 1):
                running[g] += diffs[g][t]
            if (0, t) in table:
                table[(0, t)][0] = running[:]
    return naive, varying


def simulation() -> dict[str, Any]:
    rng = random.Random(SIM_SEED)
    naive_hr, varying_hr = [], []
    for _ in range(SIM_REPLICATES):
        naive, varying = simulate(rng)
        naive_hr.append(math.exp(fit_cox(event_table(naive)).beta))
        varying_hr.append(math.exp(fit_cox(event_table(varying)).beta))

    def summary(values: list[float]) -> dict[str, float]:
        ordered = sorted(values)
        return {
            "mean": sum(values) / len(values),
            "min": ordered[0],
            "max": ordered[-1],
            "median": ordered[len(ordered) // 2],
        }

    return {
        "replicates": SIM_REPLICATES,
        "users": SIM_USERS,
        "seed": SIM_SEED,
        "true_hr": 1.0,
        "naive": summary(naive_hr),
        "time_varying": summary(varying_hr),
        "naive_values": naive_hr,
        "time_varying_values": varying_hr,
    }


# ---------------------------------------------------------------- results


def curves(table: Cells) -> dict[str, Any]:
    pooled: Cells = defaultdict(lambda: [[0, 0], [0, 0]])
    for (_, t), (n, d) in table.items():
        cell = pooled[(0, t)]
        for g in (0, 1):
            cell[0][g] += n[g]
            cell[1][g] += d[g]
    curve = product_limit(pooled)
    out: dict[str, Any] = {"points": {}, "series": []}
    for day in CURVE_DAYS:
        point = curve_at(curve, day)
        if point is None:
            continue
        out["points"][str(day)] = {
            "s0": point[0],
            "s1": point[1],
            "at_risk0": int(point[4]),
            "at_risk1": int(point[5]),
        }
    # A thinned series for the figures: every day to 30, then every 10th day.
    for t in sorted(curve):
        if t <= 30 or t % 10 == 0:
            out["series"].append([t, curve[t][0], curve[t][1], int(curve[t][4]), int(curve[t][5])])
    return out


def by_cohort(
    time_varying: list[dict[str, str]], naive: list[dict[str, str]]
) -> list[dict[str, Any]]:
    out = []
    for cohort in sorted({r["cohort"] for r in naive}):
        if not 2010 <= int(cohort) <= 2023:
            continue
        tv = event_table(
            cells([r for r in time_varying if r["cohort"] == cohort], "day", "accepted", None)
        )
        nv = event_table(
            cells([r for r in naive if r["cohort"] == cohort], "day", "ever_accepted", None)
        )
        naive_fit, varying_fit = ratio(fit_cox(nv)), ratio(fit_cox(tv))
        out.append(
            {
                "cohort": int(cohort),
                "naive": naive_fit,
                "time_varying": varying_fit,
                "naive_over_time_varying": naive_fit["hr"] / varying_fit["hr"],
            }
        )
    return out


def analyse(tables: Mapping[str, Any]) -> dict[str, Any]:
    tv_rows = tables["risk_sets_time_varying"]
    naive_rows = tables["risk_sets_ever_accepted"]
    landmark_rows = tables["risk_sets_landmark"]

    cohorts = {int(r["cohort"]): {k: int(v) for k, v in r.items()} for r in tables["cohorts"]}
    totals: dict[str, int] = defaultdict(int)
    for row in cohorts.values():
        for key, value in row.items():
            if key != "cohort":
                totals[key] += value
    ever = totals["ever_accepted"]
    naive_days_ever = sum(int(r["at_risk"]) for r in naive_rows if r["ever_accepted"] == "1")

    accepted_days_by_cohort: dict[str, int] = defaultdict(int)
    for r in naive_rows:
        if r["ever_accepted"] == "1":
            accepted_days_by_cohort[r["cohort"]] += int(r["at_risk"])
    immortal_by_cohort = {
        str(year): {
            "immortal_days": row["immortal_days"],
            "accepted_days": accepted_days_by_cohort[str(year)],
            "share": row["immortal_days"] / accepted_days_by_cohort[str(year)]
            if accepted_days_by_cohort[str(year)]
            else None,
            "ever_accepted_share": row["ever_accepted"] / row["answerers"],
            "single_answer_share": row["single_answer"] / row["answerers"],
            "accepted_after_stopping_share": row["accepted_after_stopping"] / row["ever_accepted"]
            if row["ever_accepted"]
            else None,
        }
        for year, row in sorted(cohorts.items())
    }

    landmarks = []
    for landmark in LANDMARKS:
        rows = [r for r in landmark_rows if int(r["landmark"]) == landmark]
        table = cells(rows, "days_after", "accepted_by_landmark", None)
        fit = fit_cox(event_table(table))
        curve = product_limit(table)
        first = curve[min(curve)]
        one_year = curve_at(curve, 365)
        landmarks.append(
            {
                "landmark": landmark,
                "at_landmark": [int(first[4]), int(first[5])],
                "stopped_before_landmark": totals["answerers"] - int(first[4]) - int(first[5]),
                "cox": ratio(fit),
                "still_answering_one_year_later": None if one_year is None else one_year[:2],
            }
        )

    monthly = tables["monthly_activity"]
    peak = max(monthly, key=lambda r: int(r["answers"]))
    return {
        "data": {
            "answerers": totals["answerers"],
            "stopped": totals["stopped"],
            "single_answer": totals["single_answer"],
            "answers": totals["answers"],
            "person_days": totals["person_days"],
            "ever_accepted": ever,
            "accepted_before_stopping": totals["accepted_before_stopping"],
            "accepted_after_stopping": totals["accepted_after_stopping"],
            "immortal_days": totals["immortal_days"],
            "naive_days_counted_as_accepted": naive_days_ever,
            "immortal_share_of_accepted_days": totals["immortal_days"] / naive_days_ever,
            "at_landmark": {str(lm): totals[f"at_landmark_{lm}"] for lm in LANDMARKS},
            "profile": tables["answerers_profile"],
        },
        "cohorts": cohorts,
        "immortal_by_cohort": immortal_by_cohort,
        "monthly": {
            "peak_month": peak["month"],
            "peak_answers": int(peak["answers"]),
            "series": [
                [r["month"], int(r["answers"]), int(r["new_answerers"]), int(r["questions"])]
                for r in monthly
                if r["month"] >= "2010-07"
            ],
            "by_year": {
                year: {
                    "answers": sum(
                        int(r["answers"]) for r in monthly if r["month"].startswith(year)
                    ),
                    "new_answerers": sum(
                        int(r["new_answerers"]) for r in monthly if r["month"].startswith(year)
                    ),
                }
                for year in sorted({r["month"][:4] for r in monthly})
                if year >= "2010"
            },
        },
        "naive": {
            "pooled": ratio(fit_cox(event_table(cells(naive_rows, "day", "ever_accepted", None)))),
            "stratified": ratio(
                fit_cox(event_table(cells(naive_rows, "day", "ever_accepted", "cohort")))
            ),
            "curves": curves(cells(naive_rows, "day", "ever_accepted", None)),
        },
        "time_varying": {
            "pooled": ratio(fit_cox(event_table(cells(tv_rows, "day", "accepted", None)))),
            "stratified": ratio(fit_cox(event_table(cells(tv_rows, "day", "accepted", "cohort")))),
            "curves": curves(cells(tv_rows, "day", "accepted", None)),
        },
        "landmarks": landmarks,
        "by_cohort": by_cohort(tv_rows, naive_rows),
        "simulation": simulation(),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    inputs = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
    tables: dict[str, Any] = {}
    for name, entry in inputs["files"].items():
        path = verified(args.registry, entry)
        tables[name] = (
            json.loads(path.read_text(encoding="utf-8"))
            if path.suffix == ".json"
            else read_csv(path)
        )
    results = analyse(tables)
    results["inputs"] = {
        "registry_commit": inputs["registry_commit"],
        "dataset_id": inputs["dataset_id"],
        "files": [entry["path"] for entry in inputs["files"].values()],
    }
    args.output.mkdir(parents=False, exist_ok=False)
    (args.output / "results.json").write_text(
        json.dumps(results, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
