# Evidence review — growth and wealth concentration

Review date: 11 December 2026.

Status: evidence preview reviewed; formal release requires owner approval.
This is a technical and scientific review record, not a manuscript or a claim
of external peer review.

## Reproducibility and provenance

- [Numerical preview](https://github.com/DiogoRibeiro7/medium-research-lab/actions/runs/48803817904),
  commit `506359f38fb0633029b04438628d22057a34a4ab`.
- [Figure preview](https://github.com/DiogoRibeiro7/medium-research-lab/actions/runs/48823464495),
  commit `97f07c4abb8d3951503c7cb3faaaac5343f62012`, artifact
  `16542789674`, Python 3.11.18.
- The existing workflow completed verified input reconstruction, run, replay,
  handoff and artifact upload. No release was created.
- The run manifest's GDP and wealth catalogue and Parquet hashes match the
  [article-data contract](article-data.json).
- All 15 selected assets and the run manifest match the publication manifest's
  SHA-256 digests and byte lengths.
- The coverage CSV, comparison CSV and summary JSON are byte-for-byte identical
  to the first numerical preview. All three estimands were independently
  recalculated from the coverage endpoints, without using the analysis code.
- The coverage grid contains 196 unique country-year rows. Presence flags agree
  with nonempty values, and retained wealth rows have positive source-row
  identifiers. This is a structural check of source-row identifiers, not a
  separate verification of every original historical source cell.

Preview `publication.json` SHA-256:

`5aa28fd96f4e3035924e02dbb658d0c139823455f680c79f3085b251c2e80b86`

Preview numerical SHA-256:

| File | SHA-256 |
| --- | --- |
| `coverage.csv` | `ca567b6ffebd5067bbbbd18d90df63ce016b3397b907e69406f1fe8f951d9c69` |
| `comparisons.csv` | `799520b71d5778a42121f10515ca5670f4de902e2eb9b1fcaa8e5e0cf61824ab` |
| `summary.json` | `027905505819891666110c93ebb4300791650051215caef9e642a6b70ef93da1` |

The review manifest above identifies the preview, not a future release manifest.
A new source commit will change the provenance record even if the data and
figures remain identical.

## Descriptive results

The only eligible common window is 1870–1910. Every case has 49 retained GDP
values and five wealth benchmarks (1870, 1880, 1890, 1900 and 1910).
Sweden is contextual. No alternative endpoint window is available.

| Case | GDP per capita, 1870 | GDP per capita, 1910 | GDP growth (%) | Annualised growth (%) | Wealth share, 1870 (%) | Wealth share, 1910 (%) | Change (pp) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| United Kingdom | 5829 | 7718 | 32.41 | 0.70 | 83.77 | 91.90 | 8.13 |
| France | 2990 | 4726 | 58.06 | 1.15 | 80.94 | 84.73 | 3.79 |
| United States | 4803.00 | 9636.78 | 100.64 | 1.76 | 65.14 | 78.44 | 13.30 |
| Sweden (context) | 2144 | 4053 | 89.04 | 1.60 | 87.20 | 88.15 | 0.95 |

GDP levels are in 2011 international dollars per person. The wealth measure
is the share of wealth held by the richest tenth. Values in the table are
rounded for readability; the release CSV must retain the full precision.
Differences are calculated before rounding.

Real GDP per capita and the top-decile wealth share rose together in all
four selected cases. The size of the increase in concentration differed
considerably. Sweden's relatively small change is not evidence that it
avoided high wealth inequality: its initial share was already high.
The case comparison does not identify a causal effect, a distribution of
the increment in output, or a universal historical pattern. It cannot
establish the sensitivity of the result to alternative endpoints. The
upstream estimates remain subject to reconstruction and population,
asset-definition and territorial comparability limitations.

## Figure review

All four Medium PNGs are 1440 pixels wide. All four print PDFs are single-page
figures approximately 117 mm wide. Both profiles were visually inspected;
labels and axes are readable, with no material clipping. Titles are omitted
from the print profiles by design and must be provided in book captions.

| Figure | Review |
| --- | --- |
| Indexed GDP | Common baseline 1870; post-1910 context shaded; Sweden distinguished by a dashed line. |
| Wealth benchmarks | Five discrete points per case; no newly interpolated line; percentage scale from zero to 100. UK 1880 and 1890 are especially tentative in the compilation. |
| Aligned changes | Separate percentage and percentage-point panels with zero baselines. Sweden explicitly labelled contextual in both profiles. Hatching is less visible in the reviewed PDF rendering than the PNG; the label is the definitive distinction. |
| Source coverage | Eight rows over 1865–1913; presence is not a measure of direct observation or source quality. |

All figure metadata includes titles, captions, alt text and source identifiers.
The short source identifiers in figure metadata are not the complete
bibliography. Use the following attribution rules when placing any figure
in a publication.

## Attribution and editorial requirements

- GDP figures and data: cite the
  [Maddison Project Database 2023](https://doi.org/10.34894/INZBF2),
  CC BY 4.0, and Bolt and van Zanden (2024),
  [methodology](https://doi.org/10.1111/joes.12618).
  Include the original studies listed in [source-bibliography.md](source-bibliography.md),
  as required for graphical use and small country subsets. Identify the
  visualisation, indexing, filtering and calculations as our adaptations,
  not original source graphics.
- Wealth figures and data: cite Alfani and Schifano (2021),
  [Wealth inequality in the long run](https://www.oecd.org/en/publications/how-was-life-volume-ii_3d96efc5-en/full-report/component-10.html),
  and the [versioned dataset](https://doi.org/10.34894/AYMP5W), v1.2,
  CC0 1.0. Preserve country-source qualifications from the source bibliography.
- Combined figures and coverage: include both sets of attributions.
- The previously unresolved Maddison (1995a) reference is identified as
  *Monitoring the World Economy 1820–1992*, OECD Development Centre, Paris.
  Maddison (2001), [The World Economy: A Millennial Perspective](https://doi.org/10.1787/9789264189980-en),
  pp. 179 and 375, verifies the matching US source and bibliography entry.
- Keep citations and limitations beside the article's figures or in the
  immediately associated source notes. Do not rely on the evidence ZIP alone.

## Release gate

The owner should approve the review, merge the documentation, and dispatch
the [Study release workflow](../../../../../.github/workflows/study-release.yml)
with the exact inputs documented in [README.md](README.md), disabling
`preview_only` to publish the versioned release.
Check the released manifest, source commit, selected asset hashes and numerical
hashes against this record; do not silently substitute changed assets.
Record the final release link before editorial publication. Manuscripts remain
in the separate editorial repository.

## Formal evidence release recorded

The [versioned evidence release](https://github.com/DiogoRibeiro7/medium-research-lab/releases/tag/comparative-gilded-age-growth-wealth-v1)
was published on 11 December 2026 at 16:55 UTC, from source commit
`f37386548decdd9fbdefeaf6b25871c4914e9039`. Its GitHub release metadata
records the same three numerical SHA-256 digests as the reviewed
preview above. The release's publication manifest has SHA-256
`c22fa14470b3b2f10c7c3e68994726baf64ca4afab4de6606da9b932de9f1a`.
The release is neither a draft nor a prerelease. This check compares
published asset metadata; it is not a new download or visual review.
The released assets remain unchanged. Editorial publication is not
verified by this record.
