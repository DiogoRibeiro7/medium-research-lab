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

## Optional dependency

Install the plotting extra only for studies that render figures:

    poetry install --extras figures

Default validation does not install Matplotlib. The small contract tests
run without it. The optional rendering test checks real PNG/PDF output
and byte-for-byte repeatability in the same environment. Run it explicitly
with the extra installed before releasing figure-producing research.

## Example

```python
from pathlib import Path

from matplotlib.figure import Figure

from medium_research.visualisation import FigureMetadata, FigureProfile, export_pair

metadata = FigureMetadata(
    figure_id="known-answer",
    title="Illustrative linear relationship",
    caption="A synthetic relationship, not an empirical estimate.",
    alt_text="Three points on a straight line with slope two.",
    source="Synthetic values generated in the analysis.",
    data_kind="synthetic",
)

def draw(profile: FigureProfile) -> Figure:
    figure = Figure(
        figsize=(profile.width_inches, profile.height_inches),
        layout="constrained",
    )
    axes = figure.add_subplot(111)
    axes.plot([1, 2, 3], [2, 4, 6], marker="o")
    axes.set(xlabel="Input (units)", ylabel="Output (units)")
    if profile.show_title:
        axes.set_title(metadata.title)
    return figure

output = Path("figures")
output.mkdir(exist_ok=True)
export_pair(output, metadata, draw)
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
Python, Matplotlib, font and operating-system environment, and deterministic
study code. The utility does not verify the scientific equivalence of the
two layouts or enforce concurrent-writer safety.

## Release gates

Visually inspect both formats for legibility, clipping, axis labels, units,
uncertainty and accessibility. Confirm that the displayed values match the
verified result tables. Use an immutable release or commit and the runner's
artifact hashes when citing figures from articles or books.

The committed lock and full synthetic reference replay passed [integration CI](https://github.com/DiogoRibeiro7/medium-research-lab/actions/runs/48098294155). Use the [publication handoff](publication-handoff.md) to stage the two formats and metadata alongside reviewed results. No additional workflow is required.
