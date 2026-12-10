"""Part 5 analysis: staggered differences on a synthetic département panel."""

import hashlib
import importlib.util
import json
import math
import random
import sys
from pathlib import Path
from types import ModuleType

import pytest

PATH = (
    Path(__file__).resolve().parents[1]
    / "studies/economics/eu-tax-incidence/parts/property-transfer-duties/analysis.py"
)
COHORTS = {"2025-04": ["A1", "A2"], "2025-05": ["M1", "M2", "M3"], "2026-01": ["J1"]}
NEVER = ["N1", "N2", "N3"]


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("eu_tax_incidence_part5", PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def synthetic_rows(module: ModuleType, noise: float = 0.0) -> list[dict[str, str]]:
    """Every département sells 100 houses a month at 2,000 per m², with seasonality.

    Treated départements sell 20 % more in the month before their rise and 20 % less in
    the month of the rise, and their prices are 1 % lower from four months after it.
    """
    rng = random.Random(7)
    cohort = {d: g for g, deps in COHORTS.items() for d in deps}
    rows: list[dict[str, str]] = []
    for departement in [*cohort, *NEVER]:
        level = 50 + 10 * len(rows) % 7
        for month in module.month_range("2023-01", "2026-05"):
            season = 1 + 0.1 * math.sin(int(month[5:]))
            sales = level * season
            price = 2000.0 * season
            g = cohort.get(departement)
            if g is not None:
                event = module.months_between(g, month)
                sales *= {-1: 1.2, 0: 0.8}.get(event, 1.0)
                if event >= 4:
                    price *= 0.99
            price *= math.exp(noise * rng.gauss(0, 1))
            rows.append(
                {
                    "departement": departement,
                    "month": month,
                    "nature": "sale",
                    "type": "house",
                    "sales": f"{sales:.6f}",
                    "median_price_m2": f"{price:.6f}",
                    "mean_log_price_m2": f"{math.log(price):.8f}",
                }
            )
    return rows


def config() -> dict[str, object]:
    return {
        "analysis_months": ["2023-01", "2026-05"],
        "reference_months": ["2023-01", "2024-12"],
        "events": [-12, 12],
        "rates": {"before_total": 5.80665, "after_total": 6.3185},
        "cohorts": COHORTS,
        "never_treated": NEVER,
        "dose_cases": {},
        "main_cohorts": ["2025-04", "2025-05"],
        "later_cohorts": ["2026-01"],
        "clean_lead_months": 2,
        "bootstrap": {"replications": 49, "seed": 1},
    }


def test_calendar_helpers() -> None:
    module = load()
    assert module.month_range("2024-11", "2025-02") == ["2024-11", "2024-12", "2025-01", "2025-02"]
    assert module.shift("2025-01", -1) == "2024-12"
    assert module.shift("2025-04", 12) == "2026-04"
    assert module.months_between("2025-03", "2025-05") == 2


def test_benchmark_and_total_rate() -> None:
    module = load()
    assert module.total_rate(4.5) == pytest.approx(5.80665)
    assert module.total_rate(5.0) == pytest.approx(6.3185)
    assert 100 * module.benchmark({"before_total": 5.80665, "after_total": 6.3185}) == (
        pytest.approx(0.4826, abs=1e-4)
    )


def test_relative_logs_remove_level_and_season() -> None:
    module = load()
    months = module.month_range("2023-01", "2025-12")
    panel = {"X": {m: 10.0 * (2 if m[5:] == "03" else 1) for m in months}}
    result = module.relative_logs(panel, months, module.month_range("2023-01", "2024-12"))
    assert all(abs(v) < 1e-12 for v in result["X"].values())
    panel["Y"] = {m: 0.0 for m in months}
    assert "Y" not in module.relative_logs(panel, months, months)


def test_controls_respect_the_clean_lead() -> None:
    module = load()
    design = module.design_from_config(config())
    available: dict[str, dict[str, float]] = {d: {} for deps in COHORTS.values() for d in deps}
    available |= {d: {} for d in NEVER}
    march = design.controls("2025-03", available)
    assert {"M1", "M2", "M3", "J1"} <= set(march)
    assert "M1" not in design.controls("2025-04", available)
    assert "J1" in design.controls("2025-11", available)
    assert "J1" not in design.controls("2025-12", available)


def test_event_curve_recovers_the_timing_effect() -> None:
    module = load()
    cfg = config()
    rows = synthetic_rows(module)
    months = module.month_range("2023-01", "2026-05")
    counts = module.count_panel(rows, "sale", ["house"])
    sales = module.relative_logs(counts, months, module.month_range("2023-01", "2024-12"))
    design = module.design_from_config(cfg)
    curve = module.event_curve(sales, design, ["2025-04", "2025-05"], range(-3, 4), months)
    assert curve[-1] == pytest.approx(math.log(1.2))
    assert curve[0] == pytest.approx(math.log(0.8))
    assert curve[2] == pytest.approx(0.0, abs=1e-12)
    stats = module.count_statistics(
        sales, counts, design, ["2025-04", "2025-05"], months, range(-12, 13), None
    )
    assert stats["net_share_m2_p2"] == pytest.approx(0.0, abs=1e-6)


def test_run_recovers_prices_and_is_reproducible() -> None:
    module = load()
    rows = synthetic_rows(module, noise=0.002)
    first = module.run(config(), rows)
    second = module.run(config(), rows)
    assert first == second
    assert first["timing"]["e-1"]["estimate"] == pytest.approx(100 * math.log(1.2), abs=0.01)
    assert first["prices"]["house_4_12"]["estimate"] == pytest.approx(-1.005, abs=0.2)
    low, high = first["prices"]["house_4_12"]["ci90"]
    assert low <= first["prices"]["house_4_12"]["estimate"] <= high
    assert first["groups"]["2025-05"] == ["M1", "M2", "M3"]


def test_aggregate_checksum_is_enforced(tmp_path: Path) -> None:
    module = load()
    path = tmp_path / "aggregate.csv"
    path.write_text("departement,month\n01,2025-01\n")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert module.verified_aggregate(path, digest) == [{"departement": "01", "month": "2025-01"}]
    with pytest.raises(ValueError, match="differs"):
        module.verified_aggregate(path, "0" * 64)


def test_registry_aggregate_reads_the_pinned_registry_file(tmp_path: Path) -> None:
    module = load()
    folder = tmp_path / "datasets" / "dvf-aggregate" / "derived"
    folder.mkdir(parents=True)
    (folder / "aggregate.csv").write_text("departement,sales\n2A,3\n")
    digest = hashlib.sha256((folder / "aggregate.csv").read_bytes()).hexdigest()
    pins = {"aggregate_dataset": "dvf-aggregate", "aggregate_file": "aggregate.csv"}
    rows = module.registry_aggregate(tmp_path, {**pins, "aggregate_sha256": digest})
    assert rows == [{"departement": "2A", "sales": "3"}]
    with pytest.raises(ValueError, match="differs"):
        module.registry_aggregate(tmp_path, {**pins, "aggregate_sha256": "0" * 64})


def test_curated_rows_read_like_the_aggregate_csv(tmp_path: Path) -> None:
    arrow = pytest.importorskip("pyarrow")
    parquet = pytest.importorskip("pyarrow.parquet")
    module = load()
    table = arrow.table(
        {
            "departement": ["01", "2A"],
            "month": ["2025-04", "2025-05"],
            "nature": ["sale", "vefa"],
            "type": ["house", "flat"],
            "sales": arrow.array([42, 7], type=arrow.int32()),
            "median_price_m2": [2104.5, None],
            "mean_log_price_m2": [7.651234567890123, None],
        }
    )
    path = tmp_path / "dvf.parquet"
    parquet.write_table(table, path)
    columns = ["departement", "month", "nature", "type", "sales", "median_price_m2"]
    rows = module.read_parquet_rows(path, columns)
    assert rows == [
        {
            "departement": "01",
            "month": "2025-04",
            "nature": "sale",
            "type": "house",
            "sales": "42",
            "median_price_m2": "2104.5",
        },
        {
            "departement": "2A",
            "month": "2025-05",
            "nature": "vefa",
            "type": "flat",
            "sales": "7",
            "median_price_m2": "",
        },
    ]
    full = module.read_parquet_rows(path, [*columns, "mean_log_price_m2"])
    assert float(full[0]["mean_log_price_m2"]) == 7.651234567890123
    assert module.count_panel(rows, "sale", ["house"]) == {"01": {"2025-04": 42.0}}
    assert module.price_panel(rows, "vefa", "flat") == {}

    report = tmp_path / "inputs.json"
    entry = {"path": str(path), "selected_columns": columns}
    report.write_text(json.dumps({"datasets": {"dvf_aggregate": entry}}), encoding="utf-8")
    assert module.platform_aggregate(report) == rows
    report.write_text(json.dumps({"datasets": {"other": entry}}), encoding="utf-8")
    with pytest.raises(ValueError, match="Expected platform input"):
        module.platform_aggregate(report)
