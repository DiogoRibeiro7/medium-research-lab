"""Part 6: corporate tax events, the stacked estimator and the benchmark."""

import importlib.util
import io
import math
import sys
import zipfile
from pathlib import Path
from types import ModuleType

import pytest

PATH = (
    Path(__file__).resolve().parents[1]
    / "studies/economics/eu-tax-incidence/parts/corporate-income-tax/analysis.py"
)


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("eu_tax_incidence_part6", PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def flat(value: float, first: int = 2000, last: int = 2025) -> dict[int, float]:
    return {y: value for y in range(first, last + 1)}


def test_events_and_stability() -> None:
    module = load()
    rates = {"AAA": flat(20.0), "BBB": flat(30.0)}
    rates["AAA"].update({y: 10.0 for y in range(2010, 2026)})
    rates["BBB"][2012] = 30.5
    events = module.find_events(rates, 2.0, 2004, 2017)
    assert [(e.country, e.year, e.cut) for e in events] == [("AAA", 2010, 10.0)]
    assert module.stable(rates["BBB"], 2006, 2012, 1.0)
    assert not module.stable(rates["AAA"], 2006, 2012, 1.0)
    assert module.isolated(events[0], rates, (-4, 2), 1.0)


def test_stacked_effect_and_slope() -> None:
    module = load()
    rates = {"AAA": flat(20.0), "BBB": flat(25.0), "CCC": flat(25.0)}
    rates["AAA"].update({y: 15.0 for y in range(2010, 2026)})
    outcome = {c: {y: float(y - 2000) for y in range(2000, 2026)} for c in rates}
    for y in range(2010, 2026):
        outcome["AAA"][y] += 0.5 * 5
    event = module.find_events(rates, 2.0, 2004, 2017)[0]
    peers = module.controls(event, rates, outcome, (-4, 2), 1.0)
    assert peers == ["BBB", "CCC"]
    effects = module.event_effects(event, outcome, peers, (-4, 2))
    assert effects is not None
    assert effects[-4] == pytest.approx(0.0)
    assert effects[2] == pytest.approx(2.5)
    assert module.slope([(5.0, 2.5), (-2.0, -1.0)]) == pytest.approx(0.5)
    assert module.slope([]) is None


def test_benchmark_per_point() -> None:
    module = load()
    event = module.Event("HUN", 2017, 19.0, 9.0)
    revenue = {"HUN": {2016: 2.0}}
    wages = {"HUN": {2016: 40.0}}
    gdp = {"HUN": {2016: 100.0}}
    per_point = module.benchmark_per_point(event, revenue, wages, gdp)
    assert per_point == pytest.approx(0.02 / (19.0 * 0.40))
    # b(1) for the whole cut: R (τ0 - τ1) / τ0 / W
    assert per_point * event.cut == pytest.approx(0.02 * 10 / 19 / 0.40)


def test_bundling_flag() -> None:
    module = load()
    contributions = {"AAA": flat(25.0)}
    contributions["AAA"].update({y: 20.0 for y in range(2011, 2026)})
    assert module.bundled(module.Event("AAA", 2010, 20.0, 15.0), contributions, 1.0) is True
    assert module.bundled(module.Event("AAA", 2015, 20.0, 15.0), contributions, 1.0) is False
    assert module.bundled(module.Event("ZZZ", 2015, 20.0, 15.0), contributions, 1.0) is None


def test_country_bootstrap_is_reproducible() -> None:
    module = load()
    events = [module.Event(c, 2010, 20.0, 18.0) for c in ("A", "B", "C", "D")]
    values = [1.0, 2.0, 3.0, 4.0]

    def statistic(indices: list[int]) -> dict[str, float | None]:
        return {"mean": sum(values[i] for i in indices) / len(indices)}

    first = module.country_bootstrap(statistic, events, 99, 3)
    second = module.country_bootstrap(statistic, events, 99, 3)
    assert first == second
    assert first["mean"].estimate == pytest.approx(2.5)
    assert first["mean"].low <= 2.5 <= first["mean"].high


def test_ameco_reader(tmp_path: Path) -> None:
    module = load()
    text = (
        "CODE;COUNTRY;SUB-CHAPTER;TITLE;UNIT;2015;2016;2027;\n"
        "HUN.1.0.0.0.HWCDW;Hungary;x;Pay;HUF;10;11;12;\n"
        "ROM.1.0.0.0.HWCDW;Romania;x;Pay;RON;5;NA;7;\n"
        "EU27.1.0.0.0.HWCDW;EU;x;Pay;EUR;1;1;1;\n"
    )
    path = tmp_path / "ameco0.zip"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("AMECO7.TXT", text.encode("latin-1"))
    path.write_bytes(buffer.getvalue())
    series = module.ameco_series(path, {"pay": "1.0.0.0.HWCDW"}, 2025)
    assert series["pay"]["HUN"] == {2015: 10.0, 2016: 11.0}
    assert series["pay"]["ROU"] == {2015: 5.0}
    assert "EU2" not in series["pay"]


def test_outcomes_from_ameco() -> None:
    module = load()
    ameco = {
        "pay": {"HUN": {2016: 200.0}},
        "deflator": {"HUN": {2016: 100.0}},
        "wage_share": {"HUN": {2016: 50.0}},
        "gfcf": {"HUN": {2016: 20.0}},
        "cit_revenue": {"HUN": {2016: 2.0}},
        "gdp": {"HUN": {2016: 100.0}},
    }
    out = module.outcomes_from_ameco(ameco)
    assert out["real_pay"]["HUN"][2016] == pytest.approx(100 * math.log(2.0))
    assert out["investment"]["HUN"][2016] == pytest.approx(20.0)
    assert out["cit"]["HUN"][2016] == pytest.approx(2.0)
