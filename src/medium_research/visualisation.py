"""Export paired publication figures from one scientific drawing function."""

import json
import re
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import asdict, dataclass
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal, Protocol, cast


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


def _style(profile: FigureProfile) -> AbstractContextManager[None]:
    """Load the optional plotting library only when rendering a figure."""
    try:
        mpl = import_module("matplotlib")
    except ModuleNotFoundError as exc:
        if exc.name != "matplotlib":
            raise
        raise RuntimeError("Install the figures extra: poetry install --extras figures") from exc
    context = cast(Callable[..., AbstractContextManager[None]], mpl.rc_context)
    settings = {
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
    return context(rc=settings)


def export_pair(
    directory: Path,
    metadata: FigureMetadata,
    draw: Callable[[FigureProfile], ExportableFigure],
    *,
    height_ratio: float = 0.6,
) -> Path:
    """Render two fresh figures and metadata into a new publication directory.

    The callback receives each profile before drawing, so it can adapt label
    placement, legends and titles while preserving the underlying data and axes.
    Use a headless Figure rather than pyplot global state. This is for trusted,
    single-writer runs in a stable environment, not concurrent publication.
    """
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
            with _style(profile):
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
