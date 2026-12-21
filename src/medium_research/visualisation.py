"""Export paired publication figures from one scientific drawing function.

New figures are drawn with UltraPlot, a wrapper around Matplotlib, in the house style below:
``export_pair(..., backend="ultraplot")`` with :func:`house_figure`, :func:`house_axes` and
:func:`house_title`. The default ``backend="matplotlib"`` keeps the plain Matplotlib settings that
existing studies were drawn with, so their figures reproduce unchanged.
"""

import json
import re
from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import asdict, dataclass
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal, Protocol, cast

#: Categorical colours in fixed order, never cycled past the sixth.
HOUSE_PALETTE = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17")
#: Single-hue sequential steps, light to dark.
HOUSE_SEQUENTIAL = ("#84b9f3", "#338ced", "#1b64be", "#0e3d7e")
HOUSE_TEXT = "#191919"
HOUSE_TEXT_SECONDARY = "#666666"
HOUSE_GRID = "#e6e6e6"

Backend = Literal["matplotlib", "ultraplot"]


@dataclass(frozen=True, slots=True)
class FigureProfile:
    """Physical dimensions and typography for one publication medium."""

    format: Literal["png", "pdf"]
    width_inches: float
    height_inches: float
    dpi: int
    font_points: int
    show_title: bool


@dataclass(frozen=True, slots=True)
class FigureMetadata:
    """Editorial and scientific metadata accompanying both figure versions."""

    figure_id: str
    title: str
    caption: str
    alt_text: str
    source: str
    data_kind: Literal["empirical", "synthetic", "theoretical"]

    def __post_init__(self) -> None:
        if not isinstance(self.figure_id, str) or not re.fullmatch(
            r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", self.figure_id
        ):
            raise ValueError("Invalid figure identifier")
        for name in ("title", "caption", "alt_text", "source"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Figure {name} must not be blank")
        if self.data_kind not in ("empirical", "synthetic", "theoretical"):
            raise ValueError("Invalid figure data kind")


class ExportableFigure(Protocol):
    """The small part of Matplotlib's Figure interface used for export."""

    def set_size_inches(self, w: float, h: float, *, forward: bool = True) -> None:
        """Set the physical canvas size."""
        ...

    def savefig(
        self,
        fname: Path,
        *,
        format: str,
        dpi: int,
        metadata: dict[str, str | None],
        facecolor: str,
    ) -> None:
        """Save the figure in the requested format."""
        ...


def publication_profiles(height_ratio: float = 0.6) -> tuple[FigureProfile, FigureProfile]:
    """Return Medium PNG and 117 mm print PDF profiles for a height/width ratio."""
    if (
        isinstance(height_ratio, bool)
        or not isinstance(height_ratio, int | float)
        or not 0.3 <= height_ratio <= 2.0
    ):
        raise ValueError("Height ratio must be between 0.3 and 2.0")
    print_width = 117 / 25.4
    return (
        FigureProfile("png", 8.0, 8.0 * height_ratio, 180, 10, True),
        FigureProfile("pdf", print_width, print_width * height_ratio, 300, 7, False),
    )


def _matplotlib_settings(profile: FigureProfile) -> dict[str, object]:
    """Plain Matplotlib settings shared by both backends."""
    return {
        "font.family": "DejaVu Sans",
        "font.size": profile.font_points,
        "axes.labelsize": profile.font_points,
        "axes.titlesize": profile.font_points + 1,
        "legend.fontsize": profile.font_points,
        "xtick.labelsize": profile.font_points,
        "ytick.labelsize": profile.font_points,
        "figure.titlesize": profile.font_points + 2,
        "pdf.fonttype": 42,
        "text.usetex": False,
        "axes.formatter.use_locale": False,
        "savefig.bbox": None,
        "savefig.transparent": False,
    }


def _house_settings(profile: FigureProfile) -> dict[str, object]:
    """UltraPlot settings for the house style: recessive axes, one light grid, no minor ticks."""
    points = profile.font_points
    return {
        "font.name": "DejaVu Sans",
        "font.size": points,
        "font.smallsize": points,
        "font.largesize": points + 1,
        "label.size": points,
        "tick.labelsize": points,
        "title.size": points + 1,
        "suptitle.size": points + 2,
        "suptitle.weight": "bold",
        "suptitle.color": HOUSE_TEXT,
        "title.color": HOUSE_TEXT,
        "meta.color": HOUSE_TEXT_SECONDARY,
        "label.color": HOUSE_TEXT,
        "tick.labelcolor": HOUSE_TEXT_SECONDARY,
        "grid": False,
        "gridminor": False,
        "grid.color": HOUSE_GRID,
        "grid.linewidth": 0.6,
        "grid.alpha": 1.0,
        "grid.below": True,
        "tick.minor": False,
        "cycle": list(HOUSE_PALETTE),
        "cmap.discrete": False,
        "axes.inbounds": False,
        "formatter.timerotation": 0,
        "edgefix": False,
        "legend.frameon": False,
        "legend.fontsize": points,
        "subplots.share": False,
        "formatter.use_locale": False,
    }


def _ultraplot() -> Any:
    """Import UltraPlot and reset it to its built-in defaults, ignoring user and local rc files."""
    try:
        uplt = import_module("ultraplot")
    except ModuleNotFoundError as exc:
        if exc.name != "ultraplot":
            raise
        raise RuntimeError("Install the figures extra: poetry install --extras figures") from exc
    uplt.setup(eager=False)
    uplt.rc.reset(local=False, user=False, default=True)
    return uplt


@contextmanager
def _style(profile: FigureProfile, backend: Backend = "matplotlib") -> Iterator[None]:
    """Load the optional plotting library only when rendering a figure.

    Matplotlib's global settings are restored on exit, so UltraPlot's defaults never leak into
    figures drawn afterwards with plain Matplotlib, and every UltraPlot figure starts from the
    same defaults whatever was drawn before it in the process.
    """
    try:
        mpl = import_module("matplotlib")
    except ModuleNotFoundError as exc:
        if exc.name != "matplotlib":
            raise
        raise RuntimeError("Install the figures extra: poetry install --extras figures") from exc
    context = cast(Callable[..., AbstractContextManager[None]], mpl.rc_context)
    with context():
        if backend == "ultraplot":
            uplt = _ultraplot()
            house = uplt.rc.context(_house_settings(profile))
            with house, context(rc=_matplotlib_settings(profile)):
                yield
        else:
            with context(rc=_matplotlib_settings(profile)):
                yield


def house_figure(
    profile: FigureProfile,
    nrows: int = 1,
    ncols: int = 1,
    *,
    sharex: bool = False,
    sharey: bool = False,
    spanx: bool = False,
    spany: bool = False,
    wratios: Sequence[float] | None = None,
    hratios: Sequence[float] | None = None,
) -> tuple[Any, Any]:
    """An UltraPlot figure at the profile's size and its axes, in the house style.

    Call inside ``export_pair(..., backend="ultraplot")``. Returns the figure and a single axes
    for one panel, otherwise UltraPlot's subplot grid, which indexes and unpacks like an array.
    The tight layout keeps the figure at exactly the profile's width and height. Shared axes
    behave as in Matplotlib's ``subplots``. With ``spanx`` or ``spany``, the label set on the
    first panel of a row or column is centred across it. Do not call ``format`` on the figure or
    on shared panels afterwards: it resets their ticks.
    """
    uplt = import_module("ultraplot")
    figure = uplt.figure(
        figwidth=profile.width_inches,
        figheight=profile.height_inches,
        dpi=profile.dpi,
        share=False,
        spanx=spanx,
        spany=spany,
    )
    grid = figure.subplots(nrows=nrows, ncols=ncols, wratios=wratios, hratios=hratios)
    # Axis sharing as Matplotlib's plt.subplots(sharex=..., sharey=...) does it: one set of limits
    # and one tick locator and formatter per shared axis, tick labels only on the outer panels.
    # UltraPlot's sharing levels are switched off, and its sharex/sharey share limits but not
    # ticks, so the tickers are shared here as Matplotlib shares them.
    first = grid[0]
    for axes in grid:
        _keep_line_margins(axes)
        axes.format(xspineloc="bottom", yspineloc="left")
        house_axes(axes)
        spec = axes.get_subplotspec()
        for name, shared, outer, label in (
            ("x", sharex, spec.is_last_row(), "labelbottom"),
            ("y", sharey, spec.is_first_col(), "labelleft"),
        ):
            if not shared:
                continue
            if axes is not first:
                getattr(axes, f"share{name}")(first)
                axis, source = getattr(axes, f"{name}axis"), getattr(first, f"{name}axis")
                axis.major = source.major
                axis.minor = source.minor
            if not outer:
                getattr(axes, f"{name}axis").set_tick_params(which="both", **{label: False})
    return figure, (grid[0] if nrows * ncols == 1 else grid)


def house_axes(axes: Any, grid: Literal["x", "y", "both", "none"] = "y") -> None:
    """A light grid on one axis, or on both or neither. :func:`house_figure` sets the spines.

    Uses Matplotlib's grid switches rather than UltraPlot's ``format``, which would reset the
    ticks of an axis shared with another panel.
    """
    axes.xaxis.grid(grid in ("x", "both"))
    axes.yaxis.grid(grid in ("y", "both"))


def _keep_line_margins(axes: Any) -> None:
    """Give lines and filled bands Matplotlib's autoscale margins.

    UltraPlot makes lines, ``fill_between`` bands and ``vlines``/``hlines`` stick to the axes
    edges, as bars do, which removes the margins and cuts the markers at the ends of a line in
    half. The house style keeps Matplotlib's behaviour, so that step is switched off for this
    axes; Matplotlib's own sticky edges, the zero baseline of bars and the edges of colour meshes,
    are unchanged. The step is a private UltraPlot method, so its absence is an error rather than
    a silent change of style.
    """
    if not callable(getattr(axes, "_fix_sticky_edges", None)):
        raise RuntimeError("UltraPlot no longer has _fix_sticky_edges: review house_figure")
    axes._fix_sticky_edges = lambda *args, **kwargs: None


def house_title(figure: Any, profile: FigureProfile, title: str) -> Any:
    """The figure title, left-aligned and bold, on the Medium version only."""
    if profile.show_title:
        # UltraPlot reserves room above the panels for the figure's suptitle, but aligns it with
        # the left edge of the panels, where a long title runs off the right edge. The suptitle
        # is kept, invisible, to reserve that room, and the visible title is placed on the same
        # line from the figure's left edge, as in the house style. (UltraPlot's
        # figure.format(suptitle=...) would also format every panel and reset shared ticks.)
        anchor = figure.suptitle(title, ha="left", alpha=0.0)
        text = import_module("matplotlib.text")
        visible = text.Annotation(
            title,
            xy=(0.01, 0.0),
            xycoords=("figure fraction", anchor),
            ha="left",
            va="bottom",
            fontproperties=anchor.get_fontproperties(),
            color=HOUSE_TEXT,
            annotation_clip=False,
        )
        # Only the invisible suptitle takes part in the layout: the visible copy follows it.
        visible.set_in_layout(False)
        figure.add_artist(visible)
    return figure


def export_pair(
    directory: Path,
    metadata: FigureMetadata,
    draw: Callable[[FigureProfile], ExportableFigure],
    *,
    height_ratio: float = 0.6,
    backend: Backend = "matplotlib",
) -> Path:
    """Render two fresh figures and metadata into a new publication directory.

    The callback receives each profile before drawing, so it can adapt label
    placement, legends and titles while preserving the underlying data and axes.
    Use a headless Figure rather than pyplot global state. With ``backend="ultraplot"`` the
    callback draws with :func:`house_figure` in the house style. This is for trusted,
    single-writer runs in a stable environment, not concurrent publication.
    """
    if backend not in ("matplotlib", "ultraplot"):
        raise ValueError("Figure backend must be 'matplotlib' or 'ultraplot'")
    profiles = publication_profiles(height_ratio)
    if not directory.is_dir():
        raise ValueError("Figure output parent must exist")
    destination = directory / metadata.figure_id
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)

    with TemporaryDirectory(prefix="figure-", dir=directory) as temp:
        stage = Path(temp) / "bundle"
        stage.mkdir()
        artifacts: list[dict[str, object]] = []
        previous: ExportableFigure | None = None
        for profile in profiles:
            filename = "medium.png" if profile.format == "png" else "print.pdf"
            # Suppress PDF wall-clock metadata; PNG has no timestamps by default.
            file_metadata: dict[str, str | None] = {"Software": "Medium Research Lab"}
            if profile.format == "pdf":
                file_metadata = {
                    "Creator": "Medium Research Lab",
                    "CreationDate": None,
                    "ModDate": None,
                }
            with _style(profile, backend):
                figure = draw(profile)
                if figure is previous:
                    raise ValueError("Draw a fresh figure for each publication medium")
                figure.set_size_inches(profile.width_inches, profile.height_inches, forward=False)
                figure.savefig(
                    stage / filename,
                    format=profile.format,
                    dpi=profile.dpi,
                    metadata=file_metadata,
                    facecolor="white",
                )
                previous = figure
            if not (stage / filename).is_file() or (stage / filename).stat().st_size == 0:
                raise ValueError(f"Missing or empty figure: {filename}")
            artifacts.append({"path": filename, **asdict(profile)})

        document = {"schema_version": 1, **asdict(metadata), "artifacts": artifacts}
        (stage / "figure.json").write_text(
            json.dumps(document, sort_keys=True, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(destination)
        stage.rename(destination)
    return destination


def export_print(
    path: Path,
    draw: Callable[[FigureProfile], ExportableFigure],
    *,
    height_ratio: float = 0.6,
    backend: Backend = "ultraplot",
) -> Path:
    """Render only the 117 mm print PDF of a figure, in the house style by default.

    For figures whose Medium version already exists and stays as published, such as the print
    versions that a book needs for articles drawn elsewhere. The PDF has no creation or
    modification timestamps. The destination must not exist yet.
    """
    if backend not in ("matplotlib", "ultraplot"):
        raise ValueError("Figure backend must be 'matplotlib' or 'ultraplot'")
    if path.suffix != ".pdf":
        raise ValueError("Print figures are PDF files")
    if not path.parent.is_dir():
        raise ValueError("Figure output parent must exist")
    if path.exists() or path.is_symlink():
        raise FileExistsError(path)
    _, profile = publication_profiles(height_ratio)
    with TemporaryDirectory(prefix="figure-", dir=path.parent) as temp:
        stage = Path(temp) / path.name
        with _style(profile, backend):
            figure = draw(profile)
            figure.set_size_inches(profile.width_inches, profile.height_inches, forward=False)
            figure.savefig(
                stage,
                format="pdf",
                dpi=profile.dpi,
                metadata={"Creator": "Medium Research Lab", "CreationDate": None, "ModDate": None},
                facecolor="white",
            )
        if not stage.is_file() or stage.stat().st_size == 0:
            raise ValueError(f"Missing or empty figure: {path.name}")
        if path.exists() or path.is_symlink():
            raise FileExistsError(path)
        stage.rename(path)
    return path
