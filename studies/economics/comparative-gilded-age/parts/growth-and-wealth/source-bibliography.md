# Source bibliography and comparability review

Reviewed on 10 December 2026 against the exact registry workbook and the
wealth compilation's methodology. This is a bibliography and provenance
review, not verification of the curated Parquet bytes or computed results.
Updated on 11 December 2026 with the resolved short reference and links to the
separate [empirical evidence review](evidence-review.md).

## Real GDP per capita

Cite the [Maddison Project Database 2023](https://doi.org/10.34894/INZBF2)
and Bolt, J., and J. L. van Zanden (2024),
[MPD methodology paper](https://doi.org/10.1111/joes.12618).
The workbook's Notes sheet (A4–A9) requires the original studies to be
cited for graphical uses or subsets of fewer than twelve countries.
Both conditions apply to this research.

The [exact workbook](https://github.com/DiogoRibeiro7/data/blob/08e51ec633d79577852962ed1989b991617bc931/datasets/maddison-project-database-2023/raw/mpd2023_web.xlsx)
has Git blob SHA `06421732c204db4b65c129c53ab1d3aee41a7764`.
Its Sources sheet lists contributions from MPD2013 onward, while the
Maddison original sources sheet covers legacy inputs. Reviewing only
the first sheet would omit relevant nineteenth-century references.

The following entries overlap the intended 1865–1913 GDP coverage,
including the benchmark tolerance and the 1913 context. Sheet references
identify the original bibliography entries, not individual GDP observations.

| Case | Workbook sheet and cells | Period as listed | Original reference |
| --- | --- | --- | --- |
| GBR | Sources B76:C76 | 1700–1870 | Broadberry et al. (2015) |
| GBR | Maddison original sources B57:C57 | 1870–1950 | Feinstein (1972) |
| FRA | Maddison original sources B53:C53 | 1850–1913 | Toutain (1987) |
| USA | Sources B233:C233 | 1790–1870 | Sutch (2006) |
| USA | Maddison original sources B128:C128 | 1820–1950 | Maddison (1995a), with an adjustment for the indigenous population in the earlier period |
| SWE | Sources B211:C211 | 1560–1950 | Schön and Krantz (2015) |

Original GDP bibliography (as identified in the workbook, with typography
normalised):

- Broadberry, S., Campbell, B., Klein, A., Overton, M., and van Leeuwen, B.
  (2015). *British Economic Growth, 1270–1870*. Cambridge University Press.
- Feinstein, C. H. (1972). *National Income, Expenditure and Output of the
  United Kingdom, 1855–1965*. Cambridge University Press.
- Toutain, J.-C. (1987). *Le produit intérieur de la France de 1789 à 1982*.
  Presses Universitaires de Grenoble.
- Sutch, R. (2006). National income and product. In *Historical Statistics
  of the United States: Earliest Time to the Present*, Cambridge University
  Press, III-23–25 (as listed in the workbook).
- Maddison, A. (1995a). *Monitoring the World Economy 1820–1992*.
  OECD Development Centre, Paris. Resolved using Maddison (2001),
  [The World Economy: A Millennial Perspective](https://doi.org/10.1787/9789264189980-en),
  Appendix A, p. 179 (the matching US GDP source and population adjustment)
  and bibliography, p. 375 (the full 1995a entry). The source label is retained.
- Schön, L., and Krantz, O. (2015). *New Swedish Historical National Accounts
  since the 16th Century in Constant and Current Prices*. Lund Papers in
  Economic History, no. 140.

The GDP series is MPD's harmonised estimate, not a new reconstruction from
these publications. The overlap in the US entries and the UK transition at
1870 do not establish which individual estimate was used or how the series
were spliced. The French MPD update listed in Sources B71:C71 ends in 1800
and is not identified there as the 1865–1913 source. Cite the applicable
bibliography and do not infer cell-level lineage from the source periods.
Historical boundaries and population coverage remain potential differences,
including the treatment of the indigenous population in US estimates.

## Wealth concentration

Use Alfani, G., and Schifano, S. (2021),
[Wealth inequality in the long run](https://www.oecd.org/en/publications/how-was-life-volume-ii_3d96efc5-en/full-report/component-10.html),
in *How Was Life? Volume II*, and the
[versioned dataset](https://doi.org/10.34894/AYMP5W), v1.2.
The platform job uses the
[pinned registry derivative](https://github.com/DiogoRibeiro7/data/blob/ba1050de6b74904e6dcd4b70fc568b71346d64d3/datasets/alfani-schifano-wealth-top10/derived/wealth_top10_observations.csv).

The chapter discusses marketable net wealth, with adaptations where historical
records are incomplete. Its country-specific source discussion identifies
different underlying research and estimation approaches:

| Case | Relevant underlying literature identified by the compilers |
| --- | --- |
| GBR | Lindert (1986) for nineteenth-century estimates; WID from 1900 |
| FRA | Piketty, Postel-Vinay and Rosenthal (2006, 2014); Piketty (2014); WID series |
| USA | Sutch (2016), Roine and Waldenström (2015), Lindert (2000) for historical benchmarks and interpolation context |
| SWE | Bengtsson et al. (2018) for earlier probate-based estimates; Roine and Waldenström (2015) for twentieth-century estimates |

References and links are in the chapter's bibliography (references 30, 34, 5,
6, 41, 7, 15, 12 and 31). The Swedish probate study's
[original article](https://doi.org/10.1111/ehr.12576) reports selected
benchmarks, not annual observations.

The chapter's table 5.2 is aggregate method coverage; table 5.6 marks especially
uncertain estimates. Neither assigns a complete method identifier to each cell
in the downloadable table. Do not label unbracketed cells as directly observed.
Different estate records, population units, geographic coverage and treatment
of assets or liabilities limit comparability. Use the source's compiled shares
as descriptive benchmarks, not as exact estimates of a common microdata
population. Do not infer the distribution of GDP growth from a wealth share.

## Execution and publication checklist

- [x] Inspect the two applicable MPD bibliography sheets at the pinned registry
  commit and record overlapping source periods.
- [x] Review the wealth compilation's definitions, country source notes and
  uncertainty conventions.
- [x] Rebuild and verify both accepted catalogue and Parquet identities.
- [x] Run and replay the numerical analysis and inspect actual coverage,
  source row identifiers, benchmark selection and computed values.
- [x] Resolve the remaining bibliographic short reference, review attribution
  in captions and inspect any publication figures.
- [ ] Approve the reviewed evidence for release separately.

The empirical and attribution review is recorded in [evidence-review.md](evidence-review.md).
No manuscript is included here.
