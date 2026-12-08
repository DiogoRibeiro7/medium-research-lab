"""Command-line entry point for the research catalogue and runner."""

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import cast

from medium_research.catalogue import CatalogueError, discover
from medium_research.execution import EvidenceError
from medium_research.runner import run_experiment


def main(argv: Sequence[str] | None = None) -> int:
    """Validate or list studies, execute or replay a trusted research analysis."""
    parser = argparse.ArgumentParser(prog="medium-research")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Repository root")
    parser.add_argument("command", choices=("validate", "list", "catalogue", "run", "reproduce"))
    parser.add_argument("--spec", help="Repository-relative run.json path")
    parser.add_argument("--destination", type=Path, help="New output directory outside checkout")
    parser.add_argument("--expected", type=Path, help="Manifest to reproduce")
    parser.add_argument("--timeout", type=int, default=60, help="Analysis timeout in seconds")
    args = parser.parse_args(argv)
    root = Path(args.root)
    if args.command in ("run", "reproduce"):
        if args.spec is None or args.destination is None:
            parser.error("run and reproduce require --spec and --destination")
        if (args.command == "reproduce") != (args.expected is not None):
            parser.error("--expected is required for reproduce and not permitted for run")
        try:
            expected = None
            if args.expected is not None:
                document: object = json.loads(args.expected.read_text(encoding="utf-8"))
                if not isinstance(document, dict):
                    raise EvidenceError("Expected manifest must be a JSON object")
                expected = cast(dict[str, object], document)
            run_experiment(
                root, args.spec, args.destination, timeout_seconds=args.timeout, expected=expected
            )
        except (OSError, ValueError, RuntimeError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print("Reproduced run" if args.command == "reproduce" else "Completed run")
        return 0

    try:
        entries = discover(root)
    except CatalogueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if args.command == "validate":
        print(f"Validated {len(entries)} studies")
    elif args.command == "list":
        for entry in entries:
            print(f"{entry.domain}/{entry.id}\t{entry.status}\t{entry.title}")
    else:
        print(json.dumps({"schema_version": 1, "studies": [asdict(e) for e in entries]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
