"""Population forecast backtest on synthetic inputs only, never the registry files."""

import importlib.util
import itertools
import json
import math
import random
import sys
from pathlib import Path
from types import ModuleType

import pytest

STUDY = Path(__file__).resolve().parents[1] / "studies/statistics/population-forecast-backtest"


def load(name: str) -> ModuleType:
    """Import one study module without leaving the study folder on the path."""
    spec = importlib.util.spec_from_file_location(name, STUDY / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


models = load("models")
analysis = load("analysis")


def test_student_t_quantiles_match_published_values() -> None:
    for probability, df, expected in (
        (0.90, 1, 3.077684),
        (0.90, 8, 1.396815),
        (0.975, 8, 2.306004),
        (0.975, 68, 1.995469),
    ):
        assert math.isclose(models.student_t_quantile(probability, df), expected, abs_tol=1e-5)
    assert math.isclose(models.student_t_quantile(0.5, 5), 0.0, abs_tol=1e-6)


def test_forecast_centres() -> None:
    growth = [0.04, 0.02, 0.03, 0.01]
    assert math.isclose(models.brownian(growth, 3).centre, 0.075)
    assert math.isclose(models.last_growth(growth, 3).centre, 0.03)
    assert models.no_change(growth, 3).centre == 0.0
    assert math.isclose(models.damped_growth(growth, 2, 0.5).centre, 0.01 * 0.75)


def test_variance_of_each_model_matches_simulation() -> None:
    rng = random.Random(1)
    growth = [rng.gauss(0.0, 1.0) for _ in range(400)]
    q = math.sqrt(models.mean([(b - a) ** 2 for a, b in itertools.pairwise(growth)]))
    totals = []
    for _ in range(20_000):
        rate = total = 0.0
        for _ in range(4):
            rate += rng.gauss(0.0, q)
            total += rate
        totals.append(total)
    simulated = math.sqrt(models.mean([t * t for t in totals]))
    assert math.isclose(models.last_growth(growth, 4).scale, simulated, rel_tol=0.03)


def test_brownian_interval_covers_a_true_brownian_motion() -> None:
    rng = random.Random(2)
    inside = 0
    trials = 4000
    for _ in range(trials):
        growth = [rng.gauss(0.01, 0.02) for _ in range(10)]
        low, high = models.brownian(growth, 5).interval(0.80)
        inside += low <= math.fsum(rng.gauss(0.01, 0.02) for _ in range(5)) <= high
    assert abs(inside / trials - 0.80) < 0.025


def test_pooled_phi_recovers_persistence() -> None:
    rng = random.Random(3)
    panel = {}
    for name in "abcdefgh":
        series = [0.0]
        for _ in range(500):
            series.append(0.7 * series[-1] + rng.gauss(0.0, 1.0))
        panel[name] = series
    assert abs(models.pooled_phi(panel) - 0.7) < 0.03


def test_invalid_inputs_are_refused() -> None:
    with pytest.raises(ValueError, match="positive"):
        models.log_growth([1.0, 2.0, 0.0, 3.0])
    with pytest.raises(ValueError, match="phi"):
        models.damped_growth([0.1, 0.1], 2, 1.2)


@pytest.mark.parametrize(
    ("revision", "origin"), [(1992, 1990), (1998, 1995), (2002, 2000), (2012, 2010), (2019, 2015)]
)
def test_origin(revision: int, origin: int) -> None:
    assert analysis.origin_of(revision) == origin


def synthetic_table() -> dict[int, dict[str, dict[str, dict[int, float]]]]:
    """Two countries at constant growth and one that slows down; the UN doubles the second."""
    rates = {"AAA": 0.01, "BBB": -0.005}
    truth = {
        c: {y: 1000 * math.exp(r * (y - 1950)) for y in range(1950, 2025, 5)}
        for c, r in rates.items()
    }
    truth["CCC"] = {y: 1000 * math.exp(-(0.5 ** ((y - 1950) // 5))) for y in range(1950, 2025, 5)}
    table: dict[int, dict[str, dict[str, dict[int, float]]]] = {2024: {"estimate": truth}}
    for revision in analysis.REVISIONS:
        origin = analysis.origin_of(revision)
        past = {c: {y: v for y, v in s.items() if y <= origin} for c, s in truth.items()}
        future = {c: {y: v for y, v in s.items() if y > origin} for c, s in truth.items()}
        future["BBB"] = {y: 2 * v for y, v in future["BBB"].items()}
        table[revision] = {"estimate": past, "medium": future}
    return table


def test_backtest_uses_only_the_past_and_scores_changes() -> None:
    cases, phis = analysis.build_cases(synthetic_table())
    assert set(phis) == {str(r) for r in analysis.REVISIONS}
    assert all(c.target > c.origin and c.target <= analysis.LAST_TARGET for c in cases)
    steady = [c for c in cases if c.country != "CCC"]
    for case in steady:
        assert math.isclose(case.error("brownian"), 0.0, abs_tol=1e-9)
        assert math.isclose(case.error("last_growth"), 0.0, abs_tol=1e-9)
        expected = 0.0 if case.country == "AAA" else math.log(2)
        assert math.isclose(case.error("un"), expected, abs_tol=1e-9)
    scores = analysis.score(steady)
    assert math.isclose(scores["un"]["mean_absolute"], 50 * math.log(2), rel_tol=1e-9)
    assert scores["brownian"]["direction_right"] == 1.0


def test_border_years_are_dropped() -> None:
    series = {y: 100.0 for y in range(1918, 1921)} | {1921: 60.0, 1922: 60.0}
    kept = analysis.long_growth(series, "GBR", 1918, 1922, True)
    assert len(kept) == 3 and all(g == 0.0 for g in kept)
    assert min(analysis.long_growth(series, "GBR", 1918, 1922, False)) < -0.5


def test_panel_regression_recovers_known_coefficients() -> None:
    rng = random.Random(4)
    y, x1, x2, rows, columns = [], [], [], [], []
    for i in range(30):
        for t in range(8):
            if rng.random() < 0.1:
                continue
            a, b = rng.gauss(0, 1) + i, rng.gauss(0, 1) + t
            x1.append(a)
            x2.append(b)
            y.append(2.0 * a - 1.0 * b + 5 * i - 3 * t + rng.gauss(0, 0.1))
            rows.append(i)
            columns.append(t)
    clean = [analysis.demean_two_ways(v, rows, columns) for v in (y, x1, x2)]
    fit = analysis.two_regressors(clean[0], clean[1], clean[2], rows)
    assert abs(fit["relative_income"] - 2.0) < 0.05
    assert abs(fit["relative_growth"] + 1.0) < 0.05


def test_simulated_brownian_paths_match_the_formula() -> None:
    rng = random.Random(5)
    growth = [rng.gauss(0.003, 0.005) for _ in range(70)]
    table, shown = analysis.simulate(growth, 77, "brownian", random.Random(6), 8000, 27)
    ends = sorted(row[-1] for row in table[1:])
    forecast = models.brownian(growth, 77)
    low, high = forecast.interval(0.80)
    assert math.isclose(analysis.quantile(ends, 0.10), low, abs_tol=0.01)
    assert math.isclose(analysis.quantile(ends, 0.90), high, abs_tol=0.01)
    assert len(shown) == 12 and len(shown[0]) == 77
    with pytest.raises(ValueError, match="Unknown"):
        analysis.simulate(growth, 5, "other", rng, 2, 2)


def test_changed_input_is_refused(tmp_path: Path) -> None:
    (tmp_path / "a.csv").write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="Digest"):
        analysis.verified(tmp_path, {"path": "a.csv", "sha256": "0" * 64})
    with pytest.raises(FileNotFoundError):
        analysis.verified(tmp_path, {"path": "b.csv", "sha256": "0" * 64})


def test_pins_and_transcription_are_well_formed() -> None:
    pins = json.loads((STUDY / "inputs.json").read_text(encoding="utf-8"))
    assert len(pins["registry_commit"]) == 40
    assert all(len(f["sha256"]) == 64 for f in pins["files"].values())
    euro = json.loads((STUDY / "eurostat-2026-projections.json").read_text(encoding="utf-8"))
    assert len(euro["percent_change_2025_2100"]) == 25
