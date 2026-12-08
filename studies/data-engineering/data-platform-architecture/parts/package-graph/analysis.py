"""Package import graphs of a Python data platform before and after its split (descriptive).

Reads the two graphs that extract.py produced from pinned public commits and reports:

* before: the lab's subpackage graph at the Phase 0 audit, its strongly connected
  components and the import edges inside the cycle;
* after: the five packages at their tags, whether their graph is acyclic and whether every
  edge points to a lower layer of the declared order.

Writes summary.json and one paired figure. No network, no randomness.
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Any, cast

from medium_research.visualisation import (
    ExportableFigure,
    FigureMetadata,
    FigureProfile,
    export_pair,
)

CYCLE_INK = "#257de0"  # categorical slot 1 of the lab's reference palette
NEUTRAL_INK = "#666666"
TEXT_INK = "#191919"
SURFACE = "#ffffff"


@dataclass(frozen=True, slots=True)
class Edge:
    """Imports from one node into another, counted as distinct module pairs."""

    source: str
    target: str
    module_edges: int


@dataclass(frozen=True, slots=True)
class Graph:
    """A package-level import graph with the size of the code behind it."""

    nodes: tuple[str, ...]
    edges: tuple[Edge, ...]
    modules: int
    lines: int


def _positive_int(value: object, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{what} must be a positive integer")
    return value


def load_graph(raw: Mapping[str, Any]) -> Graph:
    """Validate one extracted graph: known nodes, positive counts, no self or duplicate edges."""
    nodes = tuple(str(node["name"]) for node in raw["nodes"])
    if len(set(nodes)) != len(nodes) or not nodes:
        raise ValueError("graph nodes must be unique and non-empty")
    seen: set[tuple[str, str]] = set()
    edges: list[Edge] = []
    for item in raw["edges"]:
        edge = Edge(
            str(item["from"]),
            str(item["to"]),
            _positive_int(item["module_edges"], "module_edges"),
        )
        if edge.source not in nodes or edge.target not in nodes:
            raise ValueError(f"edge {edge.source} -> {edge.target} names an unknown node")
        if edge.source == edge.target or (edge.source, edge.target) in seen:
            raise ValueError(f"self or duplicate edge {edge.source} -> {edge.target}")
        seen.add((edge.source, edge.target))
        edges.append(edge)
    modules = _positive_int(raw["modules"], "modules")
    lines = _positive_int(raw["lines"], "lines")
    if sum(_positive_int(n["modules"], "node modules") for n in raw["nodes"]) != modules:
        raise ValueError("node module counts do not add up to the total")
    if sum(_positive_int(n["lines"], "node lines") for n in raw["nodes"]) != lines:
        raise ValueError("node line counts do not add up to the total")
    return Graph(nodes, tuple(edges), modules, lines)


def strongly_connected_components(graph: Graph) -> list[tuple[str, ...]]:
    """Components with more than one node (Tarjan, iterative), each and all sorted."""
    successors: dict[str, list[str]] = {node: [] for node in graph.nodes}
    for edge in graph.edges:
        successors[edge.source].append(edge.target)
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    components: list[tuple[str, ...]] = []
    counter = 0
    for start in graph.nodes:
        if start in index:
            continue
        work: list[tuple[str, int]] = [(start, 0)]
        while work:
            node, position = work.pop()
            if position == 0:
                index[node] = low[node] = counter
                counter += 1
                stack.append(node)
                on_stack.add(node)
            children = successors[node]
            if position < len(children):
                work.append((node, position + 1))
                child = children[position]
                if child not in index:
                    work.append((child, 0))
                elif child in on_stack:
                    low[node] = min(low[node], index[child])
                continue
            if low[node] == index[node]:
                component: list[str] = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    component.append(member)
                    if member == node:
                        break
                if len(component) > 1:
                    components.append(tuple(sorted(component)))
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
    return sorted(components)


def edges_within(graph: Graph, members: Sequence[str]) -> list[Edge]:
    """The edges whose two ends are both in ``members``."""
    inside = set(members)
    return [edge for edge in graph.edges if edge.source in inside and edge.target in inside]


def edges_not_pointing_down(graph: Graph, layers: Sequence[str]) -> list[Edge]:
    """Edges whose target is not in a strictly lower layer than their source."""
    rank = {name: position for position, name in enumerate(layers)}
    if set(rank) != set(graph.nodes):
        raise ValueError("the layer order must name every node exactly once")
    return [edge for edge in graph.edges if rank[edge.target] >= rank[edge.source]]


def summarise(
    before: Graph, after: Graph, layers: Sequence[str], after_lines: Mapping[str, int]
) -> dict[str, object]:
    """The numbers the figure and the manuscript use."""
    components = strongly_connected_components(before)
    cycle = components[0] if len(components) == 1 else ()
    cycle_edges = edges_within(before, cycle)
    mutual = sorted(
        (edge.source, edge.target)
        for edge in cycle_edges
        if edge.source < edge.target
        and any(e.source == edge.target and e.target == edge.source for e in cycle_edges)
    )
    return {
        "before": {
            "modules": before.modules,
            "lines": before.lines,
            "nodes": len(before.nodes),
            "edges": len(before.edges),
            "module_edges": sum(edge.module_edges for edge in before.edges),
            "strongly_connected_components": [list(c) for c in components],
            "cycle_edges": len(cycle_edges),
            "cycle_module_edges": sum(edge.module_edges for edge in cycle_edges),
            "mutual_pairs": [list(pair) for pair in mutual],
        },
        "after": {
            "modules": after.modules,
            "lines": after.lines,
            "nodes": len(after.nodes),
            "edges": len(after.edges),
            "module_edges": sum(edge.module_edges for edge in after.edges),
            "strongly_connected_components": [
                list(c) for c in strongly_connected_components(after)
            ],
            "edges_not_pointing_down": [
                [e.source, e.target] for e in edges_not_pointing_down(after, layers)
            ],
            "layers": list(layers),
            "lines_by_package": {name: after_lines[name] for name in layers},
        },
    }


def _short(name: str) -> str:
    return name.removeprefix("data_platform_")


def _draw_edges(
    axes: Any,
    patches: Any,
    positions: Mapping[str, tuple[float, float]],
    edges: Sequence[Edge],
    colour: str,
    width_scale: float,
    curvature: Mapping[tuple[str, str], float],
    font: int,
) -> None:
    # Sizes are in points: scale gaps and widths with the medium's font size.
    size = font / 10
    for edge in edges:
        start, end = positions[edge.source], positions[edge.target]
        arrow = patches.FancyArrowPatch(
            start,
            end,
            arrowstyle="-|>",
            mutation_scale=9 * size,
            linewidth=size * (0.6 + width_scale * math.sqrt(edge.module_edges)),
            color=colour,
            shrinkA=1.4 * font,
            shrinkB=1.4 * font,
            connectionstyle=f"arc3,rad={curvature.get((edge.source, edge.target), 0.18)}",
            zorder=1,
        )
        axes.add_patch(arrow)


def _draw_nodes(
    axes: Any, positions: Mapping[str, tuple[float, float]], edge_colour: str, font: int
) -> None:
    for name, (x, y) in positions.items():
        axes.text(
            x,
            y,
            name,
            ha="center",
            va="center",
            fontsize=font,
            color=TEXT_INK,
            zorder=3,
            bbox={
                "boxstyle": "round,pad=0.35",
                "facecolor": SURFACE,
                "edgecolor": edge_colour,
                "linewidth": 1.2,
            },
        )


def write_outputs(directory: Path, config: Mapping[str, Any]) -> dict[str, object]:
    """Validate the configuration, write summary.json and the paired figure."""
    before = load_graph(config["before"]["graph"])
    after = load_graph(config["after"]["graph"])
    layers = [str(name) for name in config["after"]["layers"]]
    after_lines = {str(n["name"]): int(n["lines"]) for n in config["after"]["graph"]["nodes"]}
    summary = summarise(before, after, layers, after_lines)
    document = {
        "schema_version": 1,
        "data_kind": "empirical",
        "sources": {
            "before": config["before"]["sources"],
            "after": config["after"]["sources"],
        },
        **summary,
    }
    (directory / "summary.json").write_text(
        json.dumps(document, sort_keys=True, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    before_summary = cast(dict[str, Any], summary["before"])
    cycle = tuple(before_summary["strongly_connected_components"][0])
    cycle_edges = edges_within(before, cycle)
    figure_module = import_module("matplotlib.figure")
    patches = import_module("matplotlib.patches")
    other_nodes = len(before.nodes) - len(cycle)
    metadata = FigureMetadata(
        figure_id="package-graph",
        title="Package imports before and after the split",
        caption=(
            f"Left: the six packages of data-platform-lab that formed one import cycle at the "
            f"audited commit, with {before_summary['cycle_edges']} import directions and "
            f"{before_summary['cycle_module_edges']} module-level edges between them "
            f"({other_nodes} other packages not drawn). Right: the five packages at their "
            f"tags, {len(after.edges)} import directions, all pointing to a lower layer. "
            "Arrows point from the importing package to the imported one; line width grows "
            "with the number of module-level edges."
        ),
        alt_text=(
            "Two node-link diagrams. On the left, six packages in a ring, curation, ingestion, "
            "observability, orchestration, research and serving, joined by blue arrows in many "
            "directions, several pairs importing each other. On the right, five packages in a "
            "column, pipelines, access, lakehouse, connectors and core from top to bottom, "
            "with grey arrows that all point downwards."
        ),
        source=(
            "Import graphs extracted with extract.py from data-platform-lab at 6e7287b and "
            "data-platform-core v0.2.0, -connectors v0.2.0, -lakehouse v0.3.0, "
            "-access v0.3.0 and -pipelines v0.4.0."
        ),
        data_kind="empirical",
    )
    ring = {
        name: (
            math.cos(math.pi / 2 - 2 * math.pi * position / len(cycle)),
            math.sin(math.pi / 2 - 2 * math.pi * position / len(cycle)),
        )
        for position, name in enumerate(cycle)
    }
    column = {_short(name): (0.0, float(position)) for position, name in enumerate(layers)}
    after_edges = [
        Edge(_short(edge.source), _short(edge.target), edge.module_edges) for edge in after.edges
    ]
    bends = {
        (edge.source, edge.target): -0.28 * (column[edge.source][1] - column[edge.target][1])
        for edge in after_edges
    }

    def draw(profile: FigureProfile) -> ExportableFigure:
        figure = figure_module.Figure(
            figsize=(profile.width_inches, profile.height_inches), layout="constrained"
        )
        left, right = figure.subplots(1, 2, gridspec_kw={"width_ratios": [1.25, 1.0]})
        font = profile.font_points
        _draw_edges(left, patches, ring, cycle_edges, CYCLE_INK, 0.55, {}, font)
        _draw_nodes(left, ring, CYCLE_INK, font)
        left.set_xlim(-1.55, 1.55)
        left.set_ylim(-1.4, 1.4)
        left.set_title(
            f"Before: one cycle of six packages\n{before_summary['cycle_module_edges']} "
            "module edges inside it",
            fontsize=font,
            color=TEXT_INK,
        )
        _draw_edges(right, patches, column, after_edges, NEUTRAL_INK, 0.45, bends, font)
        _draw_nodes(right, column, TEXT_INK, font)
        right.set_xlim(-0.9, 1.9)
        right.set_ylim(-0.7, len(layers) - 0.3)
        right.set_title(
            f"After: five packages, one direction\n{len(after.edges)} import directions, "
            "none upwards",
            fontsize=font,
            color=TEXT_INK,
        )
        for axes in (left, right):
            axes.set_aspect("equal" if axes is left else "auto")
            axes.axis("off")
        if profile.show_title:
            figure.suptitle(metadata.title, color=TEXT_INK)
        return cast(ExportableFigure, figure)

    figures = directory / "figures"
    figures.mkdir()
    export_pair(figures, metadata, draw, height_ratio=0.62)
    return document


def main() -> None:
    """Execute the part through the standard runner interface."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    if config.get("schema_version") != 1:
        raise ValueError("unsupported configuration schema version")
    write_outputs(args.output_dir, config)


if __name__ == "__main__":
    main()
