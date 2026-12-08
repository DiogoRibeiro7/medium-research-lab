"""Render trusted display maths as fixed-scale Medium publication assets."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory

DPI = 300
WIDTH = 1600
MARGIN = 40
VERTICAL_PAD = 28
PREAMBLE = r"""\documentclass[12pt,border=4pt,multi=eqn]{standalone}
\usepackage{amsmath,amssymb,mathtools,bm,xcolor}
\newenvironment{eqn}{\color[HTML]{292929}}{}
\begin{document}
"""


@dataclass(frozen=True, slots=True)
class Equation:
    """Stable asset identity, trusted TeX body and human-reviewed accessibility text."""

    name: str
    tex: str
    alt_text: str


def load_equations(payload: bytes) -> tuple[Equation, ...]:
    """Validate the article-local manifest before starting external programs."""
    raw: object = json.loads(payload)
    if (
        not isinstance(raw, dict)
        or set(raw) != {"schema_version", "equations"}
        or type(raw["schema_version"]) is not int
        or raw["schema_version"] != 1
    ):
        raise ValueError("Invalid equation manifest")
    items = raw["equations"]
    if not isinstance(items, list) or not 1 <= len(items) <= 50:
        raise ValueError("Declare between one and fifty equations")
    equations: list[Equation] = []
    names: set[str] = set()
    for item in items:
        if not isinstance(item, dict) or set(item) != {"name", "tex", "alt_text"}:
            raise ValueError("Invalid equation fields")
        name, tex, alt = item["name"], item["tex"], item["alt_text"]
        if (
            not isinstance(name, str)
            or not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", name)
            or len(name) > 80
            or name in names
        ):
            raise ValueError("Invalid or duplicate equation name")
        if not isinstance(tex, str) or not tex.strip() or len(tex) > 8000:
            raise ValueError("Invalid equation TeX")
        if not isinstance(alt, str) or not alt.strip() or len(alt) > 1000:
            raise ValueError("Invalid equation alt text")
        names.add(name)
        equations.append(Equation(name, tex, alt))
    return tuple(equations)


def _body(tex: str) -> str:
    """Prepare display math, retaining explicit tags and multiline alignment."""
    tags = list(re.finditer(r"\\tag(\*)?\{([A-Za-z0-9.:-]+)\}", tex))
    if len(tags) > 1:
        raise ValueError("At most one simple equation tag is supported")
    body = re.sub(r"\\tag\*?\{[A-Za-z0-9.:-]+\}|\\label\{[^{}]*\}|\\(?:nonumber|notag)\b", "", tex)
    if re.search(r"\\tag\b", body) or not body.strip():
        raise ValueError("Invalid equation body or tag")
    depth = 0
    top_break = False
    top_align = False
    for token in re.finditer(r"\\begin\{[^}]*\}|\\end\{[^}]*\}|\\\\|\\&|&", body):
        value = token.group()
        if value.startswith(r"\begin"):
            depth += 1
        elif value.startswith(r"\end"):
            depth -= 1
        elif depth == 0:
            top_break |= value == r"\\"
            top_align |= value == "&"
    if top_break or top_align:
        environment = "aligned" if top_align else "gathered"
        body = f"\\begin{{{environment}}}{body}\\end{{{environment}}}"
    if tags:
        label = tags[0].group(2)
        label = label if tags[0].group(1) else f"({label})"
        body += rf"\qquad\text{{{label}}}"
    return rf"\begin{{eqn}}$\displaystyle {body}$\end{{eqn}}" + "\n"


def _compile(equations: tuple[Equation, ...], work: Path) -> list[Path]:
    """Compile one page per equation with shell escape disabled and bounded commands."""
    for tool in ("pdflatex", "pdftoppm"):
        if shutil.which(tool) is None:
            raise RuntimeError(f"Missing local equation renderer: {tool}")
    (work / "equations.tex").write_text(
        PREAMBLE + "".join(_body(eq.tex) for eq in equations) + r"\end{document}" + "\n",
        encoding="utf-8",
    )
    env = os.environ | {"openin_any": "p", "openout_any": "p", "SOURCE_DATE_EPOCH": "0"}
    for command in (
        ["pdflatex", "-no-shell-escape", "-interaction=nonstopmode", "-halt-on-error",
         "equations.tex"],
        ["pdftoppm", "-r", str(DPI), "-png", "equations.pdf", "page"],
    ):
        try:
            subprocess.run(command, cwd=work, env=env, check=True, timeout=60, capture_output=True)
        except subprocess.CalledProcessError as exc:
            detail = exc.stdout.decode(errors="replace")[-1500:]
            raise RuntimeError(f"{command[0]} failed: {detail}") from exc
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise RuntimeError(f"{command[0]} could not complete") from exc
    pages = sorted(work.glob("page-*.png"), key=lambda path: int(path.stem.split("-")[1]))
    if len(pages) != len(equations):
        raise RuntimeError("Unexpected rendered equation page count")
    return pages


def _place(page: Path, target: Path) -> None:
    """Crop ink and center without rescaling; wide maths must be rebroken."""
    image = import_module("PIL.Image")
    with image.open(page) as original:
        ink = original.convert("RGB")
    bounds = ink.convert("L").point(lambda value: 255 if value < 250 else 0).getbbox()
    if bounds is None:
        raise ValueError("Equation rendered without visible ink")
    ink = ink.crop(bounds)
    if ink.width > WIDTH - 2 * MARGIN:
        raise ValueError("Equation exceeds the fixed canvas width; split it into aligned lines")
    canvas = image.new("RGB", (WIDTH, ink.height + 2 * VERTICAL_PAD), "white")
    canvas.paste(ink, ((WIDTH - ink.width) // 2, VERTICAL_PAD))
    canvas.save(target, format="PNG", optimize=True)


def render_equations(manifest: Path, destination: Path) -> Path:
    """Render an article-local manifest into a fresh, fingerprinted output bundle.

    Only compile trusted author-reviewed TeX. Shell-escape and path restrictions
    are defense in depth, not a sandbox. No TeX installation happens here.
    """
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if not destination.parent.is_dir():
        raise ValueError("Equation destination parent must exist")
    if manifest.is_symlink() or not manifest.is_file():
        raise ValueError("Expected a regular equation manifest")
    payload = manifest.read_bytes()
    equations = load_equations(payload)
    with TemporaryDirectory(prefix="equations-", dir=destination.parent) as temp:
        work = Path(temp)
        stage = work / "assets"
        stage.mkdir()
        pages = _compile(equations, work)
        artifacts: list[dict[str, object]] = []
        for equation, page in zip(equations, pages, strict=True):
            target = stage / f"{equation.name}.png"
            _place(page, target)
            data = target.read_bytes()
            artifacts.append({
                "name": equation.name, "tex": equation.tex, "alt_text": equation.alt_text,
                "path": target.name, "sha256": hashlib.sha256(data).hexdigest(),
                "size_bytes": len(data),
            })
        document = {
            "schema_version": 1, "source_sha256": hashlib.sha256(payload).hexdigest(),
            "dpi": DPI, "width_px": WIDTH, "equations": artifacts,
        }
        (stage / "equations.json").write_bytes(
            (json.dumps(document, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
        )
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(destination)
        stage.rename(destination)
    return destination


def main(argv: Sequence[str] | None = None) -> int:
    """Provide a local rendering command and fail without leaving partial assets."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--destination", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        render_equations(args.manifest, args.destination)
    except (OSError, ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
