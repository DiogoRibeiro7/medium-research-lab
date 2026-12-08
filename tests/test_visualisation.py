"""Fast export-contract tests plus optional real rendering checks."""

import json
import struct
from contextlib import nullcontext
from pathlib import Path

import pytest

from medium_research import visualisation as viz

META = viz.FigureMetadata(
    "example", "Example title", "Example caption", "Example alt text", "Synthetic data", "synthetic"
)


class FakeFigure:
    """Record export settings without importing Matplotlib."""

    def __init__(self) -> None:
        self.size: tuple[float, float] | None = None

    def set_size_inches(self, w: float, h: float, *, forward: bool = True) -> None:
        self.size = (w, h)
        assert forward is False

    def savefig(
        self,
        fname: Path,
        *,
        format: str,
        dpi: int,
        metadata: dict[str, str | None],
        facecolor: str,
    ) -> None:
        assert self.size is not None
        assert facecolor == "white"
        assert dpi in (180, 300)
        if format == "pdf":
            assert metadata["CreationDate"] is None
            assert metadata["ModDate"] is None
        fname.write_bytes(format.encode())


@pytest.fixture
def fake_style(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(viz, "_style", lambda profile: nullcontext())


def test_profiles() -> None:
    medium, book = viz.publication_profiles()
    assert medium.width_inches * medium.dpi == 1440
    assert book.width_inches * 25.4 == pytest.approx(117)
    assert (medium.font_points, book.font_points) == (10, 7)
    assert medium.show_title and not book.show_title


@pytest.mark.parametrize("ratio", [True, float("nan"), float("inf"), 0.1, 3.0, 10**400])
def test_invalid_ratio(ratio: float) -> None:
    with pytest.raises(ValueError, match="Height ratio"):
        viz.publication_profiles(ratio)


def test_invalid_metadata() -> None:
    with pytest.raises(ValueError, match="identifier"):
        viz.FigureMetadata("../example", "Title", "Caption", "Alt", "Source", "synthetic")
    with pytest.raises(ValueError, match="alt_text"):
        viz.FigureMetadata("example", "Title", "Caption", " ", "Source", "synthetic")


def test_pair_and_metadata(tmp_path: Path, fake_style: None) -> None:
    profiles: list[viz.FigureProfile] = []

    def draw(profile: viz.FigureProfile) -> FakeFigure:
        profiles.append(profile)
        return FakeFigure()

    destination = viz.export_pair(tmp_path, META, draw)
    assert profiles == list(viz.publication_profiles())
    assert sorted(p.name for p in destination.iterdir()) == [
        "figure.json", "medium.png", "print.pdf"
    ]
    document = json.loads((destination / "figure.json").read_text())
    assert document["data_kind"] == "synthetic"
    assert document["alt_text"] == META.alt_text
    assert [a["path"] for a in document["artifacts"]] == ["medium.png", "print.pdf"]
    with pytest.raises(FileExistsError):
        viz.export_pair(tmp_path, META, draw)
    assert len(profiles) == 2


def test_failed_render_leaves_no_bundle(tmp_path: Path, fake_style: None) -> None:
    def draw(profile: viz.FigureProfile) -> FakeFigure:
        if profile.format == "pdf":
            raise ValueError("render failed")
        return FakeFigure()

    with pytest.raises(ValueError, match="render failed"):
        viz.export_pair(tmp_path, META, draw)
    assert not list(tmp_path.iterdir())


def test_reuse_is_refused(tmp_path: Path, fake_style: None) -> None:
    figure = FakeFigure()
    with pytest.raises(ValueError, match="fresh figure"):
        viz.export_pair(tmp_path, META, lambda profile: figure)
    assert not list(tmp_path.iterdir())


def test_real_exports(tmp_path: Path) -> None:
    # The normal CI environment excludes the optional figures extra.
    module = pytest.importorskip("matplotlib.figure")

    def draw(profile: viz.FigureProfile) -> viz.ExportableFigure:
        figure: viz.ExportableFigure = module.Figure(
            figsize=(profile.width_inches, profile.height_inches), layout="constrained"
        )
        axes = figure.add_subplot(111)  # type: ignore[attr-defined]
        axes.plot([1, 2, 3], [2, 4, 6], marker="o")
        axes.set(xlabel="Input (units)", ylabel="Output (units)")
        if profile.show_title:
            axes.set_title(META.title)
        return figure

    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    a = viz.export_pair(first, META, draw)
    b = viz.export_pair(second, META, draw)
    png = (a / "medium.png").read_bytes()
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert struct.unpack(">II", png[16:24]) == (1440, 864)
    assert (a / "print.pdf").read_bytes().startswith(b"%PDF-")
    for name in ("medium.png", "print.pdf", "figure.json"):
        assert (a / name).read_bytes() == (b / name).read_bytes()
