"""Check arithmetic, provenance and deterministic output of the published benchmark."""

import csv
import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "studies/social-sciences/food-intolerance-risk-perception"


def test_published_benchmark(tmp_path: Path) -> None:
    module = runpy.run_path(str(STUDY / "analysis.py"))
    module["write_outputs"](STUDY / "config.json", tmp_path)
    result = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert result["data_kind"] == "published_aggregate"
    assert result["microdata_reproduced"] is False
    assert result["changes"]["avoidance"]["absolute_change_pp"] == pytest.approx(1.17)
    assert result["changes"]["avoidance"]["relative_change_pct"] == pytest.approx(225.0)
    assert result["changes"]["avoidance"]["reported_p_value_last_vs_first"] == 0.001
    assert result["changes"]["coeliac"]["absolute_change_pp"] == pytest.approx(-0.12)
    assert result["changes"]["coeliac"]["relative_change_pct"] == pytest.approx(-17.1429)
    assert result["changes"]["coeliac"]["reported_p_value_last_vs_first"] == 0.49
    with (tmp_path / "prevalence.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 6
    assert sum(int(row["sample_n"]) for row in rows if row["outcome"] == "coeliac") == 22278
    assert rows[-1]["upper_pct"] == "2.31"
    replay = tmp_path / "replay"
    module["write_outputs"](STUDY / "config.json", replay)
    for name in ("summary.json", "prevalence.csv"):
        assert (replay / name).read_bytes() == (tmp_path / name).read_bytes()


def test_reject_invalid_interval(tmp_path: Path) -> None:
    module = runpy.run_path(str(STUDY / "analysis.py"))
    data = json.loads((STUDY / "config.json").read_text(encoding="utf-8"))
    data["cycles"][0]["avoidance"]["lower_pct"] = 0.9
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="interval"):
        module["load_config"](path)
