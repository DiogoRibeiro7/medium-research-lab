# Display equations for new Medium programmes

Medium does not typeset LaTeX display maths. The lab renders reviewed equation
fragments as PNG assets while preserving their TeX source for later native
typesetting in books. Existing Medium-Blog programmes continue using their
established equation renderer, converter, asset paths and release conventions.
Do not migrate their equations or rewrite historical links.

The renderer follows the existing full-LaTeX approach: 12 pt display maths,
300 dpi rasterisation, a 1600-pixel white canvas and dark ink. Matrices, AMS
math, multiline alignment and simple explicit tags are supported. An equation
that is too wide must be split into lines; it is not silently shrunk.

## Article-local manifest

Store the reviewed fragments with the analysis that produces the equations.
Use stable names, explicit alternative text, and TeX bodies without outer
display delimiters. For example:

```json
{
  "schema_version": 1,
  "equations": [
    {
      "name": "sample-mean",
      "tex": "\\bar{x}=\\frac{1}{n}\\sum_{i=1}^{n}x_i",
      "alt_text": "The sample mean is the sum of the observations divided by n."
    }
  ]
}
```

Review the alternative text for mathematical meaning. A manuscript does not
belong in this manifest. The existing private editorial inline-maths workflow
remains separate; this module does not automatically rewrite manuscripts or
generate remote image links.

## Local rendering

Use the locked figures environment (which includes Pillow) and local
`pdflatex` and `pdftoppm`. TeX must include standalone, amsmath, amssymb,
mathtools, bm and xcolor. No new Python dependency or TeX installation is
required by ordinary CI.

```bash
poetry sync --extras figures
poetry run python -m medium_research.equations --manifest equations-input.json --destination ../equation-assets
poetry run pytest -q tests/test_equations.py
```

The destination must be new. It receives one PNG per named equation and
`equations.json` containing source TeX, alternative text, manifest SHA-256,
image dimensions policy and image fingerprints. Compilation intermediates
are temporary; a failed batch never replaces existing assets. Use a consistent
TeX, Poppler, Pillow and font environment for byte-level replay. Record external
tool versions for published equation assets.

## Evidence and publication

For a standalone equation analysis or an article part, use the reviewed
equation manifest as the run's configuration, with `data_mode: none` and
`seed: null`. The entrypoint should call
`render_equations(config, output_dir / "equations")` and declare every
PNG and the generated `equations/equations.json` in its run specification.
Use the normal runner and replay before staging the images through
[publication handoff](publication-handoff.md). Allow sufficient bounded
execution time for the optional external renderer.

For Medium, upload the reviewed PNGs in the editor and retain the recorded
alt text and immutable evidence links. For LaTeX books, use the reviewed
native equation source and book equation numbering rather than the PNGs.
No publication is performed automatically.

The renderer compiles trusted author-reviewed TeX only. Shell escape is
disabled and path restrictions are requested, but TeX execution is not a
sandbox. Use a clean environment with no secrets and no access to private
inputs. Do not execute arbitrary third-party TeX on a persistent runner.

Real rendering tests run when the local tools and Pillow are available;
otherwise they skip. Before releasing equation-producing research, explicitly
run the real rendering tests and inspect the resulting images. Standard PR
checks remain bounded and do not install a TeX distribution.
