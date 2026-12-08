"""Validate manifests and optionally exercise real local TeX rendering."""

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from medium_research import equations as eq

EXAMPLES = [
    {
        "name": "mean",
        "tex": r"\bar{x}=\frac{1}{n}\sum_{i=1}^{n} x_i",
        "alt_text": "Sample mean.",
    },
    {
        "name": "matrix",
        "tex": r"A=\begin{pmatrix}1&2\\3&4\end{pmatrix}",
        "alt_text": "Two by two matrix.",
    },
    {
        "name": "aligned",
        "tex": r"x&=y+1\\&=z+2\tag{3}",
        "alt_text": "Two aligned equalities, equation three.",
    },
]


def payload(items: list[dict[str, str]]) -> bytes:
    return json.dumps({"schema_version": 1, "equations": items}).encode()


def test_manifest() -> None:
    parsed = eq.load_equations(payload(EXAMPLES))
    assert tuple(item.name for item in parsed) == ("mean", "matrix", "aligned")
    assert parsed[0].tex == EXAMPLES[0]["tex"]


@pytest.mark.parametrize(
    "items",
    [[], [EXAMPLES[0], EXAMPLES[0]], [EXAMPLES[0] | {"name": "../unsafe"}],
     [EXAMPLES[0] | {"alt_text": " "}], [EXAMPLES[0] | {"tex": ""}],
     [EXAMPLES[0] | {"extra": "unknown"}]],
)
def test_invalid_manifest(items: list[dict[str, str]]) -> None:
    with pytest.raises(ValueError):
        eq.load_equations(payload(items))


def test_display_math() -> None:
    assert r"\begin{aligned}" in eq._body(EXAMPLES[2]["tex"])
    assert r"\text{(3)}" in eq._body(EXAMPLES[2]["tex"])
    assert r"\begin{aligned}" not in eq._body(EXAMPLES[1]["tex"])
    assert r"\begin{gathered}" in eq._body(r"x=1\\y=2")
    assert r"\text{A}" in eq._body(r"x=1\tag*{A}\label{x}")
    with pytest.raises(ValueError, match="one simple"):
        eq._body(r"x=1\tag{1}\tag{2}")


def test_failed_compile_preserves_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest = tmp_path / "input.json"
    manifest.write_bytes(payload(EXAMPLES))
    destination = tmp_path / "output"

    def fail(*args: object) -> list[Path]:
        raise RuntimeError("compiler failed")

    monkeypatch.setattr(eq, "_compile", fail)
    with pytest.raises(RuntimeError, match="compiler failed"):
        eq.render_equations(manifest, destination)
    assert not destination.exists()
    destination.mkdir()
    previous = destination / "previous.png"
    previous.write_bytes(b"previous")
    with pytest.raises(FileExistsError):
        eq.render_equations(manifest, destination)
    assert previous.read_bytes() == b"previous"


def test_real_equations(tmp_path: Path) -> None:
    if not all(shutil.which(tool) for tool in ("pdflatex", "pdftoppm")):
        pytest.skip("Local TeX and Poppler tools are optional")
    image = pytest.importorskip("PIL.Image")
    manifest = tmp_path / "input.json"
    manifest.write_bytes(payload(EXAMPLES))
    first = eq.render_equations(manifest, tmp_path / "first")
    second = eq.render_equations(manifest, tmp_path / "second")
    index = json.loads((first / "equations.json").read_bytes())
    assert index["source_sha256"] == hashlib.sha256(manifest.read_bytes()).hexdigest()
    assert index["width_px"] == 1600
    for item in index["equations"]:
        path = first / item["path"]
        with image.open(path) as figure:
            assert figure.width == 1600
            assert figure.height > 56
        assert hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]
    assert {p.name: p.read_bytes() for p in first.iterdir()} == {
        p.name: p.read_bytes() for p in second.iterdir()
    }


def test_wide_math_is_not_rescaled(tmp_path: Path) -> None:
    image = pytest.importorskip("PIL.Image")
    source = tmp_path / "page.png"
    image.new("RGB", (1600, 100), "black").save(source)
    target = tmp_path / "eq.png"
    with pytest.raises(ValueError, match="fixed canvas width"):
        eq._place(source, target)
    assert not target.exists()
