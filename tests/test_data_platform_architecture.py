"""Offline tests for Part 1 (package-graph) of the data-platform-architecture study."""

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
PART = (
    ROOT / "studies" / "data-engineering" / "data-platform-architecture" / "parts" / "package-graph"
)


def _load(name: str, filename: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, PART / filename)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


analysis = _load("package_graph_analysis", "analysis.py")
extract = _load("package_graph_extract", "extract.py")
CONFIG: dict[str, Any] = json.loads((PART / "config.json").read_text(encoding="utf-8"))


def _graph(edges: list[tuple[str, str]], nodes: list[str]) -> Any:
    return analysis.load_graph(
        {
            "modules": len(nodes),
            "lines": len(nodes),
            "nodes": [{"name": n, "modules": 1, "lines": 1} for n in nodes],
            "edges": [{"from": a, "to": b, "module_edges": 1} for a, b in edges],
        }
    )


def test_components_of_a_cycle_a_chain_and_a_separate_pair() -> None:
    graph = _graph(
        [("a", "b"), ("b", "c"), ("c", "a"), ("c", "d"), ("e", "f"), ("f", "e")],
        ["a", "b", "c", "d", "e", "f"],
    )
    assert analysis.strongly_connected_components(graph) == [("a", "b", "c"), ("e", "f")]


def test_an_acyclic_graph_has_no_components() -> None:
    graph = _graph([("top", "mid"), ("mid", "low"), ("top", "low")], ["low", "mid", "top"])
    assert analysis.strongly_connected_components(graph) == []
    assert analysis.edges_not_pointing_down(graph, ["low", "mid", "top"]) == []
    upward = analysis.edges_not_pointing_down(graph, ["mid", "low", "top"])
    assert [(e.source, e.target) for e in upward] == [("mid", "low")]


@pytest.mark.parametrize(
    "change",
    [
        {"edges": [{"from": "a", "to": "a", "module_edges": 1}]},
        {"edges": [{"from": "a", "to": "zz", "module_edges": 1}]},
        {"edges": [{"from": "a", "to": "b", "module_edges": 0}]},
        {"modules": 3},
    ],
)
def test_invalid_graphs_are_refused(change: dict[str, Any]) -> None:
    raw: dict[str, Any] = {
        "modules": 2,
        "lines": 2,
        "nodes": [{"name": "a", "modules": 1, "lines": 1}, {"name": "b", "modules": 1, "lines": 1}],
        "edges": [],
    }
    raw.update(change)
    with pytest.raises(ValueError):
        analysis.load_graph(raw)


def test_the_committed_graphs_give_the_audited_cycle_and_a_layered_after() -> None:
    before = analysis.load_graph(CONFIG["before"]["graph"])
    after = analysis.load_graph(CONFIG["after"]["graph"])
    layers = CONFIG["after"]["layers"]
    lines = {n["name"]: n["lines"] for n in CONFIG["after"]["graph"]["nodes"]}
    summary = analysis.summarise(before, after, layers, lines)
    assert (summary["before"]["modules"], summary["before"]["lines"]) == (196, 42259)
    assert summary["before"]["strongly_connected_components"] == [
        ["curation", "ingestion", "observability", "orchestration", "research", "serving"]
    ]
    assert (summary["before"]["cycle_edges"], summary["before"]["cycle_module_edges"]) == (16, 112)
    assert summary["after"]["strongly_connected_components"] == []
    assert summary["after"]["edges_not_pointing_down"] == []


def test_every_source_is_pinned_to_a_full_commit() -> None:
    for side in ("before", "after"):
        for source in CONFIG[side]["sources"]:
            assert len(source["commit"]) == 40
            int(source["commit"], 16)
            assert source["repository"].startswith("https://github.com/DiogoRibeiro7/")


def _write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_extraction_counts_lazy_relative_and_submodule_imports(tmp_path: Path) -> None:
    _write(tmp_path, "pkg/__init__.py", "")
    _write(tmp_path, "pkg/low/__init__.py", "")
    _write(tmp_path, "pkg/low/base.py", "import json\n")
    _write(tmp_path, "pkg/mid/__init__.py", "")
    _write(tmp_path, "pkg/mid/work.py", "from ..low import base\nfrom . import helper\n")
    _write(tmp_path, "pkg/mid/helper.py", "def f():\n    from pkg.top import api\n    return api\n")
    _write(tmp_path, "pkg/top/__init__.py", "")
    _write(tmp_path, "pkg/top/api.py", "import pkg.low.base\nimport pkg.mid.work as w\n")
    graph = extract.build_graph(extract.collect([tmp_path], ["pkg"]), "subpackage", ["pkg"])
    edges = {(e["from"], e["to"]): e["module_edges"] for e in graph["edges"]}
    # `from ..low import base` imports both pkg.low and pkg.low.base: two module edges.
    assert edges == {("mid", "low"): 2, ("mid", "top"): 2, ("top", "low"): 1, ("top", "mid"): 1}
    assert graph["modules"] == 8
    assert {n["name"] for n in graph["nodes"]} == {"(root)", "low", "mid", "top"}


def test_distribution_mode_groups_whole_packages(tmp_path: Path) -> None:
    _write(tmp_path / "a", "alpha/__init__.py", "from alpha import core\n")
    _write(tmp_path / "a", "alpha/core.py", "x = 1\n")
    _write(tmp_path / "b", "beta/__init__.py", "")
    _write(tmp_path / "b", "beta/use.py", "from alpha.core import x\nimport alpha\n")
    graph = extract.build_graph(
        extract.collect([tmp_path / "a", tmp_path / "b"], ["alpha", "beta"]),
        "distribution",
        ["alpha", "beta"],
    )
    assert graph["edges"] == [{"from": "beta", "to": "alpha", "module_edges": 2}]
