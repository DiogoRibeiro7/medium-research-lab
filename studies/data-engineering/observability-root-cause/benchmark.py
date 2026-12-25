"""Leakage-controlled RCAEval modality ablation on verified local Parquet tables."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from importlib import import_module
from pathlib import Path
from statistics import median
from typing import Any, NamedTuple

BASELINE = -600
WINDOW = 30
HORIZONS = (30, 120, 300)
MODALITIES = ("metrics", "logs", "traces")
METHODS = (*MODALITIES, "fusion", "random")
MEASURES = ("top1", "top3", "mrr")
# All score construction uses observable values, never labels or source paths.
FeatureKey = tuple[str, str, str, str]  # case, service, modality, feature
Observation = dict[int, float]
Features = dict[FeatureKey, Observation]
Row = Mapping[str, Any]


class Evaluation(NamedTuple):
    top1: float
    top3: float
    mrr: float


def sha256(path: Path) -> str:
    """Hash a local file without loading the complete content into memory."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_inputs(prepared: Path, lock: Path, *, regenerated: bool = False) -> None:
    """Refuse data that differ from the independently pinned workflow bytes."""
    pin = json.loads(lock.read_text(encoding="utf-8"))
    manifest = prepared / "manifest.json"
    if not regenerated and sha256(manifest) != pin["manifest_sha256"]:
        raise ValueError("Preparation manifest differs from the reviewed snapshot")
    actual = json.loads(manifest.read_text(encoding="utf-8"))
    for field in (
        "schema_version",
        "case_count",
        "source_revision",
        "registry_commit",
        "implementation_sha256",
        "pyarrow_version",
        "window_seconds",
        "files",
    ):
        if actual[field] != pin[field]:
            raise ValueError(f"Manifest mismatch: {field}")
    for entry in pin["files"]:
        path = prepared / entry["path"]
        if path.stat().st_size != entry["bytes"] or sha256(path) != entry["sha256"]:
            raise ValueError(f"Invalid prepared file: {path.name}")


def build_features(tables: Mapping[str, Iterable[Row]]) -> tuple[Features, dict[str, set[str]]]:
    """Build per-window features and a pre-injection-only common service inventory."""
    features: Features = defaultdict(dict)
    candidates: dict[str, set[str]] = defaultdict(set)

    def add(case: str, service: str, modality: str, name: str, window: int, value: Any) -> None:
        if BASELINE <= window < 0:
            candidates[case].add(service)
        if value is None or not BASELINE <= window < max(HORIZONS):
            return
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("Nonfinite feature in prepared data")
        series = features[(case, service, modality, name)]
        if window in series:
            raise ValueError("Duplicate feature window")
        series[window] = number

    for row in tables["metric_windows"]:
        c, s, w = str(row["case_id"]), str(row["service"]), int(row["window_start_s"])
        # Mean is the native-scale measurement; missing values stay absent.
        add(c, s, "metrics", str(row["metric"]), w, row["mean"])
    for row in tables["log_windows"]:
        c, s, w = str(row["case_id"]), str(row["service"]), int(row["window_start_s"])
        add(c, s, "logs", "events", w, row["events"])
        fraction = row["keyword_events"] / row["messages"] if row["messages"] else None
        add(c, s, "logs", "keyword_fraction", w, fraction)
    for row in tables["span_windows"]:
        c, s, w = str(row["case_id"]), str(row["service"]), int(row["window_start_s"])
        add(c, s, "traces", "spans", w, row["spans"])
        add(c, s, "traces", "mean_duration", w, row["mean_duration_us"])
        fraction = row["errors"] / row["status_count"] if row["status_count"] else None
        add(c, s, "traces", "error_fraction", w, fraction)
    for row in tables["trace_edges"]:
        c, w = str(row["case_id"]), int(row["window_start_s"])
        caller, callee = str(row["caller"]), str(row["callee"])
        add(c, caller, "traces", f"out:{callee}", w, row["links"])
        add(c, callee, "traces", f"in:{caller}", w, row["links"])
    return dict(features), dict(candidates)


def feature_score(series: Observation, horizon: int) -> float | None:
    """Empirical two-sided baseline-deviation score, requiring observed support.

    This is a bounded anomaly score, not a calibrated hypothesis-test p-value.
    No observation from the future of the requested cutoff is consulted.
    """
    before = [v for w, v in series.items() if BASELINE <= w < 0]
    after = [v for w, v in series.items() if 0 <= w < horizon]
    if len(before) < 4 or not after:
        return None
    centre = median(before)
    displacement = abs(median(after) - centre)
    count = sum(abs(v - centre) >= displacement for v in before)
    return math.log10((len(before) + 1) / (count + 1))


def rank_scores(
    features: Features, candidates: Mapping[str, set[str]], horizon: int
) -> tuple[dict[tuple[str, str], dict[str, float]], dict[tuple[str, str], int]]:
    """Compare equal-weight modality evidence on the same service inventory."""
    grouped: dict[tuple[str, str, str], list[float]] = defaultdict(list)
    for (case, service, modality, _), series in features.items():
        if service not in candidates.get(case, set()):
            continue
        score = feature_score(series, horizon)
        if score is not None:
            grouped[(case, service, modality)].append(score)
    scores: dict[tuple[str, str], dict[str, float]] = {}
    support: dict[tuple[str, str], int] = {}
    for case, services in sorted(candidates.items()):
        for modality in MODALITIES:
            values = {}
            n_supported = 0
            for service in sorted(services):
                evidence = grouped.get((case, service, modality), [])
                n_supported += bool(evidence)
                # Average up to three strongest features; no evidence is neutral.
                strongest = sorted(evidence, reverse=True)[:3]
                values[service] = sum(strongest) / len(strongest) if strongest else 0.0
            scores[(case, modality)] = values
            support[(case, modality)] = n_supported
        scores[(case, "fusion")] = {
            service: sum(scores[(case, m)][service] for m in MODALITIES) / len(MODALITIES)
            for service in sorted(services)
        }
        scores[(case, "random")] = dict.fromkeys(sorted(services), 0.0)
    return scores, support


def evaluate(scores: Mapping[str, float], root: str) -> Evaluation:
    """Expected top-k and reciprocal rank under uniform random ordering within ties."""
    if root not in scores:
        return Evaluation(0.0, 0.0, 0.0)
    value = scores[root]
    higher = sum(v > value for v in scores.values())
    tied = sum(v == value for v in scores.values())
    return Evaluation(
        min(1.0, max(0, 1 - higher) / tied),
        min(1.0, max(0, 3 - higher) / tied),
        sum(1 / i for i in range(higher + 1, higher + tied + 1)) / tied,
    )


def paired_interval(
    groups: Mapping[tuple[str, str], Sequence[float]], seed: int = 20261224
) -> tuple[float, float, float]:
    """Paired cluster bootstrap by injected service/fault, retaining repeat groups."""
    values = [tuple(groups[k]) for k in sorted(groups)]
    if not values or any(not v for v in values):
        raise ValueError("Empty evaluation cluster")
    point = sum(map(sum, values)) / sum(map(len, values))
    rng = random.Random(seed)
    sums = [(sum(v), len(v)) for v in values]
    draws = []
    for _ in range(2000):
        sampled = rng.choices(sums, k=len(sums))
        draws.append(sum(x[0] for x in sampled) / sum(x[1] for x in sampled))
    draws.sort()
    return point, draws[49], draws[1949]


def read_tables(prepared: Path, names: Sequence[str]) -> dict[str, list[Row]]:
    """Read typed prepared Parquet using the existing optional platform runtime."""
    pq = import_module("pyarrow.parquet")

    return {name: pq.read_table(prepared / f"{name}.parquet").to_pylist() for name in names}


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write deterministic CSV outputs."""
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def run(prepared: Path, lock: Path, output: Path, *, regenerated: bool = False) -> None:
    """Rank without loading labels, then evaluate the full independently labelled cohort."""
    verify_inputs(prepared, lock, regenerated=regenerated)
    features, candidates = build_features(
        read_tables(prepared, ("metric_windows", "log_windows", "span_windows", "trace_edges"))
    )
    # Freeze all rankings before loading labels or full-record coverage audits.
    rankings = {h: rank_scores(features, candidates, h) for h in HORIZONS}
    evaluation_tables = read_tables(prepared, ("labels", "cases"))
    labels = sorted(evaluation_tables["labels"], key=lambda row: row["case_id"])
    if len(labels) != 90 or len({row["case_id"] for row in labels}) != 90:
        raise ValueError("Expected 90 distinct labelled cases")
    audits = {row["case_id"]: row for row in evaluation_tables["cases"]}
    if set(audits) != {row["case_id"] for row in labels}:
        raise ValueError("Case audit/label mismatch")
    details: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []
    differences: list[dict[str, Any]] = []
    strata: list[dict[str, Any]] = []
    for h, (scores, support) in rankings.items():
        evaluations: dict[tuple[str, str], Evaluation] = {}
        for label in labels:
            case, root, fault = label["case_id"], label["root_service"], label["fault"]
            for method in METHODS:
                ranking = scores.get((case, method), {})
                result = evaluate(ranking, root)
                evaluations[(case, method)] = result
                details.append(
                    {
                        "horizon_s": h,
                        "case_id": case,
                        "root_service": root,
                        "fault": fault,
                        "repetition": label["repetition"],
                        "method": method,
                        "candidates": len(ranking),
                        "root_in_inventory": root in ranking,
                        "supported_services": support.get((case, method), ""),
                        "top1": result.top1,
                        "top3": result.top3,
                        "mrr": result.mrr,
                    }
                )
        for method in METHODS:
            selected = [evaluations[(label["case_id"], method)] for label in labels]
            summaries.append(
                {
                    "horizon_s": h,
                    "method": method,
                    "cases": len(selected),
                    **{
                        m: sum(r[i] for r in selected) / len(selected)
                        for i, m in enumerate(MEASURES)
                    },
                }
            )
            for fault in sorted({label["fault"] for label in labels}):
                subset = [
                    evaluations[(label["case_id"], method)]
                    for label in labels
                    if label["fault"] == fault
                ]
                strata.append(
                    {
                        "horizon_s": h,
                        "method": method,
                        "fault": fault,
                        "cases": len(subset),
                        **{
                            m: sum(r[i] for r in subset) / len(subset)
                            for i, m in enumerate(MEASURES)
                        },
                    }
                )
        for method in MODALITIES:
            for i, measure in enumerate(MEASURES):
                groups: dict[tuple[str, str], list[float]] = defaultdict(list)
                for label in labels:
                    case = label["case_id"]
                    groups[(label["root_service"], label["fault"])].append(
                        evaluations[(case, "fusion")][i] - evaluations[(case, method)][i]
                    )
                point, lo, hi = paired_interval(groups)
                differences.append(
                    {
                        "horizon_s": h,
                        "comparison": f"fusion-minus-{method}",
                        "measure": measure,
                        "clusters": len(groups),
                        "difference": point,
                        "lower_95": lo,
                        "upper_95": hi,
                    }
                )
    # Coverage is an audit, never an eligibility filter or a predictive feature.
    coverage = [
        {
            "horizon_s": h,
            "modality": modality,
            "cases_reaching_cutoff": sum(row[column] >= h - 1 for row in audits.values()),
        }
        for h in HORIZONS
        for modality, column in (
            ("metrics", "metrics_last_s"),
            ("logs", "logs_last_s"),
            ("traces", "spans_last_s"),
        )
    ]
    output.mkdir(parents=True, exist_ok=False)
    for name, rows in (
        ("summary", summaries),
        ("case_scores", details),
        ("paired", differences),
        ("by_fault", strata),
        ("coverage", coverage),
    ):
        write_csv(output / f"{name}.csv", rows)


def main() -> None:
    """Command line entry point for the standalone study."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepared", required=True, type=Path)
    parser.add_argument("--lock", type=Path, default=Path(__file__).with_name("source-lock.json"))
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--regenerated",
        action="store_true",
        help="Permit a new acquisition receipt only when all pinned table bytes still match.",
    )
    args = parser.parse_args()
    run(args.prepared, args.lock, args.output, regenerated=args.regenerated)


if __name__ == "__main__":
    main()
