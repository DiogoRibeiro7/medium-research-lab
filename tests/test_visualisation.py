"""Fast export-contract tests plus optional real rendering checks."""

import json
import re
import struct
from contextlib import nullcontext
from pathlib import Path
from typing import cast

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
    monkeypatch.setattr(viz, "_style", lambda profile, backend="matplotlib": nullcontext())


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


def test_invalid_backend(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="backend"):
        viz.export_pair(tmp_path, META, lambda profile: FakeFigure(), backend="plotly")  # type: ignore[arg-type]
    assert not list(tmp_path.iterdir())


def _house_draw(profile: viz.FigureProfile) -> viz.ExportableFigure:
    figure, (left, right) = viz.house_figure(profile, 1, 2, sharey=True, spanx=True)
    for axes, offset in ((left, 0.0), (right, 0.1)):
        axes.plot([1, 2, 3], [0.9 - offset, 0.6 - offset, 0.4 - offset], marker="o", label="a")
        axes.bar([1, 2, 3], [0.2, 0.3, 0.1], width=0.5, absolute_width=True, alpha=0.4)
        viz.house_axes(axes, "y")
    left.set_yticks([0.0, 0.5, 1.0], ["0%", "50%", "100%"])
    left.legend(loc="upper right", ncols=1, frameon=False)
    left.set_xlabel("Input (units)")
    return cast(viz.ExportableFigure, viz.house_title(figure, profile, META.title))


def test_ultraplot_exports_are_reproducible_and_isolated(tmp_path: Path) -> None:
    # The normal CI environment excludes the optional figures extra.
    pytest.importorskip("ultraplot")
    mpl = pytest.importorskip("matplotlib")
    before = dict(mpl.rcParams)
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    a = viz.export_pair(first, META, _house_draw, backend="ultraplot")
    b = viz.export_pair(second, META, _house_draw, backend="ultraplot")
    png = (a / "medium.png").read_bytes()
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert struct.unpack(">II", png[16:24]) == (1440, 864)
    pdf = (a / "print.pdf").read_bytes()
    assert pdf.startswith(b"%PDF-")
    box = re.search(rb"/MediaBox \[ *0 0 ([0-9.]+) ([0-9.]+) *\]", pdf)
    assert box is not None
    assert float(box.group(1)) / 72 * 25.4 == pytest.approx(117, abs=0.01)
    for name in ("medium.png", "print.pdf", "figure.json"):
        assert (a / name).read_bytes() == (b / name).read_bytes()
    after = dict(mpl.rcParams)
    assert {k for k in before if before[k] != after[k]} == set()


def test_house_figure_shares_and_keeps_margins() -> None:
    pytest.importorskip("ultraplot")
    _, book = viz.publication_profiles()
    with viz._style(book, "ultraplot"):
        figure, (left, right) = viz.house_figure(book, 1, 2, sharey=True)
        assert figure.get_size_inches() == pytest.approx((book.width_inches, book.height_inches))
        left.plot([1.0, 2.0, 3.0], [0.0, 1.0, 2.0], marker="o")
        right.plot([1.0, 2.0], [0.0, 2.0], marker="o")
        viz.house_axes(right, "x")
        right.set_xlim(0, None)
        left.set_yticks([0, 1, 2], ["x", "y", "z"])
        bars, single = viz.house_figure(book)
        single.bar([1, 2, 3], [1.0, 2.0, 3.0])
        figure.canvas.draw()
        bars.canvas.draw()
        assert left.get_shared_y_axes().joined(left, right)
        assert right.yaxis.get_tick_params()["labelleft"] is False
        assert [t.get_text() for t in right.get_yticklabels() if t.get_visible()] == []
        assert right.get_xlim()[1] > 2.0  # the last marker is not cut at the axes edge
        assert single.get_ylim()[0] == 0.0  # bars keep their zero baseline
        assert any(line.get_visible() for line in right.get_xgridlines())
        assert not any(line.get_visible() for line in right.get_ygridlines())


def test_export_print(tmp_path: Path) -> None:
    pytest.importorskip("ultraplot")
    path = viz.export_print(tmp_path / "figure.pdf", _house_draw)
    pdf = path.read_bytes()
    assert pdf.startswith(b"%PDF-")
    assert b"CreationDate" not in pdf
    box = re.search(rb"/MediaBox \[ *0 0 ([0-9.]+) ([0-9.]+) *\]", pdf)
    assert box is not None
    assert float(box.group(1)) / 72 * 25.4 == pytest.approx(117, abs=0.01)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["figure.pdf"]
    with pytest.raises(FileExistsError):
        viz.export_print(path, _house_draw)
    with pytest.raises(ValueError, match="PDF"):
        viz.export_print(tmp_path / "figure.png", _house_draw)
