# Publication figures

One scientific drawing function produces two separately laid-out outputs.
The default profiles preserve the conventions established in Medium-Blog
without copying its figure infrastructure or introducing a new renderer.

| Profile | Format | Width | Typography |
|---|---|---|---|
| Medium | PNG | 1440 pixels (8 inches, 180 dpi) | 10 pt base, title permitted |
| Book | PDF | 117 mm, 300 dpi for raster artists | 7 pt base, title in book caption |

The height/width ratio is configurable (0.3 to 2.0). Both profiles preserve
the same scientific values, scales, units and uncertainty definitions.
The callback must adapt layout, legends and labels to the profile rather
than merely resize the Medium image. Book PDF artists remain vector where
Matplotlib supports them.

## Plotting library

New figures are drawn with [UltraPlot](https://github.com/Ultraplot/UltraPlot),
a wrapper around Matplotlib, in the lab's house style:
`export_pair(..., backend="ultraplot")` with `house_figure`, `house_axes`
and `house_title` from `medium_research.visualisation`. The default
`backend="matplotlib"` keeps the plain Matplotlib settings that earlier
studies were drawn with, so their figures reproduce unchanged.

The house style is the one the survival-analysis series was first drawn
in: DejaVu Sans at the profile's size, the six-colour categorical palette
`HOUSE_PALETTE` in fixed order, recessive left and bottom axes in grey,
one light grid, no minor ticks, frameless legends and a bold
left-aligned title on the Medium version only. UltraPlot's tight layout
keeps each figure at exactly the profile's width and height.

Where UltraPlot's defaults would change a figure, the house style keeps
Matplotlib's behaviour:

- Lines, bands and `vlines`/`hlines` keep Matplotlib's autoscale margins.
  UltraPlot makes them stick to the axes edges, which cuts end markers in
  half. Bars keep their zero baseline.
- Shared axes behave as in `plt.subplots(sharex=..., sharey=...)`: one set
  of limits and one tick locator and formatter per shared axis, tick
  labels only on the outer panels. With `spanx` or `spany`, the label set
  on the first panel of a row or column is centred across it.
- Colour maps are continuous, date tick labels are not rotated, and y
  limits come from all the data, not only the data inside fixed x limits.

Points to know when writing a drawing function:

- Do not call `format` on the figure, or on a panel that shares an axis,
  after `house_figure`: it resets the shared ticks and grid. Use
  `house_axes` for the grid and Matplotlib's setters for labels and ticks.
- `bar` and `barh` take the bar thickness as `width` in both directions,
  relative to the spacing of the bars unless `absolute_width=True`. Pass
  `absolute_width=True` for Matplotlib's meaning.
- UltraPlot 2.8 ignores `where=` in `step` and always draws `steps-pre`.
  Draw survival curves with `plot(x, y, drawstyle="steps-post")`.
- On shared log axes, set every panel's scale before setting ticks:
  setting the scale resets the shared ticks.
- UltraPlot legends have three columns unless `ncols` says otherwise. Pass
  `ncols=1` for a single column, and `order="F"` with several columns to
  fill them column by column as Matplotlib does.
- A legend outside the axes (`loc="b"` or `"t"`, on a panel or the figure)
  goes into a panel that the layout sizes in floating point, so two renders
  of the same PDF can differ in the sixth decimal of a few coordinates. The
  pages look the same. Legends inside the axes are byte-for-byte
  repeatable.

For an article whose Medium figure already exists and stays as published,
`export_print(path, draw, height_ratio=...)` renders only the 117 mm print
PDF, in the house style by default, for a book. The Medium-Blog folders of
the older survival chapters use it through a pinned install of this package.

## Optional dependency

Install the plotting extra only for studies that render figures:

    poetry install --extras figures

The extra locks Matplotlib and UltraPlot. Default validation does not
install them. The small contract tests run without them. The optional
rendering tests check real PNG/PDF output and byte-for-byte repeatability
in the same environment for both backends. Run them explicitly with the
extra installed before releasing figure-producing research.

## Example

```python
from pathlib import Path
from typing import Any

from medium_research.visualisation import (
    FigureMetadata,
    FigureProfile,
    export_pair,
    house_axes,
    house_figure,
    house_title,
)

metadata = FigureMetadata(
    figure_id="known-answer",
    title="Illustrative linear relationship",
    caption="A synthetic relationship, not an empirical estimate.",
    alt_text="Three points on a straight line with slope two.",
    source="Synthetic values generated in the analysis.",
    data_kind="synthetic",
)

def draw(profile: FigureProfile) -> Any:
    figure, axes = house_figure(profile)
    axes.plot([1, 2, 3], [2, 4, 6], marker="o")
    axes.set_xlabel("Input (units)")
    axes.set_ylabel("Output (units)")
    house_axes(axes, "y")
    return house_title(figure, profile, metadata.title)

output = Path("figures")
output.mkdir(exist_ok=True)
export_pair(output, metadata, draw, backend="ultraplot")
```

The example is illustrative, not evidence from an actual study. It writes
`figures/known-answer/medium.png`, `print.pdf` and `figure.json`.
Declare all three relative paths as outputs in the run specification.
The existing runner fingerprints them in its evidence manifest.

The metadata records the caption, alt text, data source, data kind and
export profiles. Use accurate public attribution, not private file paths
or credentials. Distinguish empirical, synthetic and theoretical figures.

Exports use a temporary directory, reject an existing destination, and
publish both figures and metadata together only after successful rendering.
A failed render does not replace previous evidence. The PDF export removes
creation and modification timestamps; determinism also requires a stable
Python, Matplotlib, UltraPlot, font and operating-system environment, and deterministic
study code. The utility does not verify the scientific equivalence of the
two layouts or enforce concurrent-writer safety.

## Release gates

Visually inspect both formats for legibility, clipping, axis labels, units,
uncertainty and accessibility. Confirm that the displayed values match the
verified result tables. Use an immutable release or commit and the runner's
artifact hashes when citing figures from articles or books.

The committed lock and full synthetic reference replay passed [integration CI](https://github.com/DiogoRibeiro7/medium-research-lab/actions/runs/48098294155). Use the [publication handoff](publication-handoff.md) to stage the two formats and metadata alongside reviewed results. No additional workflow is required.
