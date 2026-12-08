"""Extract a package-level import graph from Python sources at a pinned Git commit.

This is the study's input step, run once by a maintainer on local checkouts of public
repositories; the analysis itself reads only the committed configuration it produces.
Standard library only, no network.

Every ``import`` and ``from ... import`` statement counts, including those inside functions
and under ``if TYPE_CHECKING:``, because a lazy import is still a dependency. Relative imports
are resolved against the importing module. A module edge is one (importing module, imported
module) pair. Modules are grouped into nodes in one of two ways:

* ``subpackage``: the nodes are the direct children of one top-level package, for example
  ``data_platform_lab.serving`` -> ``serving``; the package's own ``__init__`` is ``(root)``.
* ``distribution``: the nodes are whole top-level packages, for example
  ``data_platform_core``.

Imports of modules outside the analysed sources (the standard library, third-party
packages) are ignored. Edges from a node to itself are not counted.

Usage::

    python extract.py --mode subpackage --root CHECKOUT/python/src --package data_platform_lab
    python extract.py --mode distribution --root SRC_A --root SRC_B ... --package NAME_A ...

Each ``--root`` is a directory that contains top-level package directories. The JSON
graph is written to standard output.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Module:
    """One Python source file and its dotted module name."""

    name: str
    path: Path
    is_package: bool


def discover(root: Path, package: str) -> list[Module]:
    """All modules of one top-level package under a source root, sorted by name."""
    base = root / package
    if not (base / "__init__.py").is_file():
        raise ValueError(f"{base} is not a Python package")
    modules: list[Module] = []
    for path in sorted(base.rglob("*.py")):
        parts = list(path.relative_to(root).with_suffix("").parts)
        is_package = parts[-1] == "__init__"
        if is_package:
            parts = parts[:-1]
        modules.append(Module(".".join(parts), path, is_package))
    return modules


def _resolve_relative(module: Module, level: int, target: str | None) -> str:
    """The absolute name of a relative import made inside ``module``."""
    package = module.name if module.is_package else module.name.rpartition(".")[0]
    parts = package.split(".")
    if level - 1 > len(parts) - 1:
        raise ValueError(f"relative import beyond the top-level package in {module.name}")
    base = parts[: len(parts) - (level - 1)]
    return ".".join([*base, target] if target else base)


def imported_names(module: Module, tree: ast.AST) -> Iterator[str]:
    """Every absolute module name a source file may import, function bodies included."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom):
            base = (
                _resolve_relative(module, node.level, node.module)
                if node.level
                else node.module or ""
            )
            yield base
            # `from package import submodule` imports the submodule too.
            for alias in node.names:
                if alias.name != "*":
                    yield f"{base}.{alias.name}"


def _longest_known(name: str, known: set[str]) -> str | None:
    """The longest prefix of a dotted name that is one of the analysed modules."""
    parts = name.split(".")
    for end in range(len(parts), 0, -1):
        candidate = ".".join(parts[:end])
        if candidate in known:
            return candidate
    return None


def node_of(module_name: str, mode: str, packages: Sequence[str]) -> str:
    """The graph node a module belongs to."""
    top, _, rest = module_name.partition(".")
    if mode == "distribution":
        return top
    if top != packages[0]:
        raise ValueError(f"{module_name} is outside {packages[0]}")
    return rest.split(".")[0] if rest else "(root)"


def build_graph(modules: Sequence[Module], mode: str, packages: Sequence[str]) -> dict[str, object]:
    """Nodes with module and line counts, and edges with module-edge counts."""
    known = {module.name for module in modules}
    module_counts: Counter[str] = Counter()
    line_counts: Counter[str] = Counter()
    module_edges: set[tuple[str, str]] = set()
    for module in modules:
        source = module.path.read_text(encoding="utf-8")
        node = node_of(module.name, mode, packages)
        module_counts[node] += 1
        line_counts[node] += len(source.splitlines())
        tree = ast.parse(source, filename=str(module.path))
        for name in imported_names(module, tree):
            target = _longest_known(name, known)
            if target is not None and target != module.name:
                module_edges.add((module.name, target))
    edge_counts: Counter[tuple[str, str]] = Counter()
    for source_module, target_module in module_edges:
        source_node = node_of(source_module, mode, packages)
        target_node = node_of(target_module, mode, packages)
        if source_node != target_node:
            edge_counts[(source_node, target_node)] += 1
    return {
        "modules": len(modules),
        "lines": sum(line_counts.values()),
        "nodes": [
            {"name": name, "modules": module_counts[name], "lines": line_counts[name]}
            for name in sorted(module_counts)
        ],
        "edges": [
            {"from": source, "to": target, "module_edges": count}
            for (source, target), count in sorted(edge_counts.items())
        ],
    }


def collect(roots: Iterable[Path], packages: Sequence[str]) -> list[Module]:
    """Modules of every named package, each found under exactly one root."""
    modules: list[Module] = []
    roots = list(roots)
    for package in packages:
        found = [root for root in roots if (root / package / "__init__.py").is_file()]
        if len(found) != 1:
            raise ValueError(f"package {package} found under {len(found)} roots, expected 1")
        modules.extend(discover(found[0], package))
    return modules


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else None)
    parser.add_argument("--mode", choices=("subpackage", "distribution"), required=True)
    parser.add_argument("--root", type=Path, action="append", required=True)
    parser.add_argument("--package", action="append", required=True)
    args = parser.parse_args(argv)
    if args.mode == "subpackage" and len(args.package) != 1:
        parser.error("subpackage mode takes exactly one --package")
    graph = build_graph(collect(args.root, args.package), args.mode, args.package)
    json.dump(graph, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
