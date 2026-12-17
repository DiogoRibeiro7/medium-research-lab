"""Survival Part 7 (multi-state models, CPS and Eurostat flows) on synthetic inputs only."""

import json
import math
import runpy
from pathlib import Path
from typing import Any

import pytest

PART = (
    Path(__file__).resolve().parents[1]
    / "studies/statistics/survival-analysis-for-data-scientists/parts"
    / "multi-state-labour-flows"
)
M: dict[str, Any] = runpy.run_path(str(PART / "analysis.py"))
P = [[0.95, 0.01, 0.04], [0.30, 0.45, 0.25], [0.05, 0.02, 0.93]]


def test_generator_round_trip_and_powers() -> None:
    q = M["logm"](P)
    assert all(q[i][j] >= 0 for i in range(3) for j in range(3) if i != j)
    assert all(abs(sum(row)) < 1e-12 for row in q)
    back = M["expm"](q)
    assert max(abs(back[i][j] - P[i][j]) for i in range(3) for j in range(3)) < 1e-12
    cubed = M["power"](P, 3)
    three = M["expm"]([[3 * v for v in row] for row in q])
    assert max(abs(cubed[i][j] - three[i][j]) for i in range(3) for j in range(3)) < 1e-10
    pi = M["stationary"](P)
    assert abs(sum(pi) - 1) < 1e-12
    again = [sum(pi[i] * P[i][j] for i in range(3)) for j in range(3)]
    assert max(abs(a - b) for a, b in zip(again, pi, strict=True)) < 1e-12


def test_markov_paths_satisfy_chapman_kolmogorov_and_first_order() -> None:
    dist = {
        path: 1e6 * value
        for path, value in M["markov_path_probabilities"]((0.6, 0.05, 0.35), P).items()
    }
    stats = M["path_statistics"](dist)
    cubed = M["power"](P, 3)
    for i in range(3):
        for j in range(3):
            assert stats["monthly"][i][j] == pytest.approx(P[i][j], abs=1e-12)
            assert stats["three_month"][i][j] == pytest.approx(cubed[i][j], abs=1e-12)
    test = M["second_order_test"](stats["triples"])
    assert test["df"] == 12
    assert test["g2"] == pytest.approx(0.0, abs=1e-6)
    assert test["p_value"] == pytest.approx(1.0)


def test_mover_stayer_em_recovers_the_stayer_share() -> None:
    identity = M["identity"]()
    movers = [[0.80, 0.05, 0.15], [0.35, 0.40, 0.25], [0.20, 0.05, 0.75]]
    truth = M["mixture_path_probabilities"](
        (0.7, 0.3), ((0.6, 0.05, 0.35), (0.5, 0.15, 0.35)), (identity, movers)
    )
    counts = {path: 1e6 * value for path, value in truth.items()}
    fit = M["fit_mixture"](
        counts, [((0.5, 0.5), (identity, M["power"](movers, 1)))], fixed=(True, False)
    )
    assert fit["shares"][0] == pytest.approx(0.7, abs=1e-4)
    for i in range(3):
        for j in range(3):
            assert fit["matrices"][1][i][j] == pytest.approx(movers[i][j], abs=1e-4)
    markov = M["markov_path_probabilities"](
        (0.57, 0.08, 0.35), M["path_statistics"](counts)["monthly"]
    )
    entry = M["model_entry"]("Markov chain", counts, markov, 8)
    mixture = M["model_entry"](
        "Mover-stayer",
        counts,
        M["mixture_path_probabilities"](fit["shares"], fit["alphas"], fit["matrices"]),
        11,
    )
    assert mixture["g2_against_saturated"] < 1e-3 < entry["g2_against_saturated"]
    observed = M["path_statistics"](counts)["three_month"]
    assert mixture["three_month"]["U"]["U"] == pytest.approx(observed[1][1], abs=1e-5)
    assert entry["three_month"]["U"]["U"] < observed[1][1]


def test_chi2_tail_and_wilson_interval() -> None:
    assert M["chi2_sf"](3.841458820694124, 1) == pytest.approx(0.05, abs=1e-9)
    assert M["chi2_sf"](21.02606981748307, 12) == pytest.approx(0.05, abs=1e-9)
    assert M["chi2_sf"](5.226029488, 12) == pytest.approx(0.95, abs=1e-8)
    assert M["chi2_sf"](1e6, 12) == 0.0
    ci = M["proportion"](30, 100)
    assert ci["low"] < 0.3 < ci["high"]
    assert ci["low"] == pytest.approx(0.2189, abs=1e-4)


def test_flows_duration_and_eurostat(tmp_path: Path) -> None:
    rows = [
        {
            "from_state": "U",
            "u_duration": "00-04",
            "to_state": "E",
            "persons": "3",
            "weight_composite": "30.0",
            "age_band": "25-54",
        },
        {
            "from_state": "U",
            "u_duration": "00-04",
            "to_state": "U",
            "persons": "1",
            "weight_composite": "10.0",
            "age_band": "25-54",
        },
        {
            "from_state": "U",
            "u_duration": "53+",
            "to_state": "E",
            "persons": "1",
            "weight_composite": "10.0",
            "age_band": "25-54",
        },
        {
            "from_state": "U",
            "u_duration": "53+",
            "to_state": "U",
            "persons": "3",
            "weight_composite": "30.0",
            "age_band": "75+",
        },
    ]
    assert len(M["kept"](rows)) == 3
    duration = M["duration_dependence"](rows)
    assert duration["00-04"]["weighted"]["E"] == pytest.approx(0.75)
    assert duration["53+"]["weighted"]["E"] == pytest.approx(0.25)

    quarters = M["EU_QUARTERS"]
    geos = M["EU_GEOS"]
    codes = [f"{a}_{b}" for a in ("EMP", "UNE", "INAC") for b in ("EMP", "UNE", "INAC")]
    dims = {
        "freq": ["Q"],
        "unit": ["THS_PER"],
        "s_adj": ["SA"],
        "wstatus": codes,
        "sex": ["T"],
        "geo": list(geos),
        "time": list(quarters),
    }
    level = {
        "EMP_EMP": 900,
        "EMP_UNE": 10,
        "EMP_INAC": 30,
        "UNE_EMP": 20,
        "UNE_UNE": 40,
        "UNE_INAC": 20,
        "INAC_EMP": 30,
        "INAC_UNE": 20,
        "INAC_INAC": 450,
    }
    values = {}
    position = 0
    for code in codes:
        for geo in geos:
            for _ in quarters:
                if geo != "SE":
                    values[str(position)] = level[code]
                position += 1
    document = {
        "id": list(dims),
        "size": [len(v) for v in dims.values()],
        "dimension": {
            k: {"category": {"index": {c: i for i, c in enumerate(v)}, "label": {c: c for c in v}}}
            for k, v in dims.items()
        },
        "value": values,
        "updated": "2026-12-10",
    }
    path = tmp_path / "lfsi.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    eu = M["eurostat"](path)
    assert eu["geos"]["EU27_2020"]["matrix"]["U"]["E"] == pytest.approx(0.25)
    assert eu["geos"]["EU27_2020"]["origin_unemployment_rate"] == pytest.approx(80 / 1020)
    assert eu["geos"]["EU27_2020"]["expected_unemployment_months"] == pytest.approx(3 / 0.5)
    assert eu["geos"]["SE"] == {"missing_cells": 9 * len(quarters)}
    assert not math.isnan(eu["geos"]["DE"]["stationary_unemployment_rate"])
