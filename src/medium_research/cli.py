"""Command-line entry point for the research catalogue."""

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from medium_research.catalogue import CatalogueError, discover


def main(argv: Sequence[str] | None = None) -> int:
    """Validate or list studies; return a nonzero status on invalid metadata."""
    parser = argparse.ArgumentParser(prog="medium-research")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Repository root")
    parser.add_argument("command", choices=("validate", "list", "catalogue"))
    args = parser.parse_args(argv)
    root = Path(args.root)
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
