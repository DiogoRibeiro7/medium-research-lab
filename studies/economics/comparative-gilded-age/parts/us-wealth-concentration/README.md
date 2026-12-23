# US wealth concentration since 1913: source and comparability audit

The [private comparison](historical-benchmark-review.md#annual-comparison-results)
completed on 17 December 2026. The 2022 DINA workbook and Realtime Inequality
have 44 common years with observed shares, from 1976 through 2019. DINA
lists 2020 but the selected column has no stored share for that year.

DINA reproduces the two historical chart annotations at the displayed
precision. Realtime Inequality reproduces the two modern annotations.
The chart's exact historical vintage remains unknown, and the modern
population checks failed. Keep the estimates separate.

## Research question and boundary

How does the distribution of US net wealth compare across the early
twentieth century, the postwar period and the contemporary period?
Begin with a limited reconstruction of the published top 0.01% wealth-share
chart, then consider other publisher-defined groups when their definitions
and coverage are verified. Distinguish exact chart reproduction from a
descriptive comparison of independently published estimates.

This is a follow-up to the
[released first Gilded Age comparison](https://github.com/DiogoRibeiro7/medium-research-lab/releases/tag/comparative-gilded-age-growth-wealth-v1).
The first part studies GDP per capita and top-decile wealth shares
in several countries during 1870–1910. This part studies US wealth
stocks and a much narrower upper-tail group. It does not infer a
top 0.01% share from the first part's top-decile data, estimate a causal
effect of tax policy, attribute a breakpoint to a president or establish
a universal Gilded Age cycle.

## Pinned inputs and data ownership

Source identity, provenance, licensing and preservation remain in the
central [data registry](https://github.com/DiogoRibeiro7/data/blob/0c031cc2187ab8fabf7a99f80481d8bef3949d63/private-backups/README.md#us-wealth-research-snapshots),
at reviewed commit `0c031cc2187ab8fabf7a99f80481d8bef3949d63` (merged acquisition closeout PR #438).
The existing registry acquisition contracts are the authoritative file
inventories and hashes; do not copy them into a second data catalogue.

| Source | Immutable acquisition contract | Disposition |
| --- | --- | --- |
| Saez–Zucman 2016, main aggregate workbook | [Contract](https://github.com/DiogoRibeiro7/data/blob/0c031cc2187ab8fabf7a99f80481d8bef3949d63/acquisitions/contracts/saez-zucman-us-wealth-2016.json) | Private R2; original publication vintage, historical series 1913–2012 |
| Piketty–Saez–Zucman DINA, February 2022 distributional workbook | [Contract](https://github.com/DiogoRibeiro7/data/blob/0c031cc2187ab8fabf7a99f80481d8bef3949d63/acquisitions/contracts/piketty-saez-zucman-us-dina-2022.json) | Private R2. The wealth-ranked series for equal-split adults has observations for 1913–2019. |
| Realtime Inequality, 25 November 2026 historical release | [Contract](https://github.com/DiogoRibeiro7/data/blob/0c031cc2187ab8fabf7a99f80481d8bef3949d63/acquisitions/contracts/realtime-inequality-us-wealth.json) | Private R2; 609 months, January 1976–September 2026; 16 groups and three unit definitions |
| WID historical wealth shares | [External source record](https://github.com/DiogoRibeiro7/data/blob/0c031cc2187ab8fabf7a99f80481d8bef3949d63/external/world-inequality-database-wealth-shares/README.md) | Distinct external reference; exact vintage for chart not established, no canonical bulk mirror |

Five files, 18,430,945 bytes, were stored and verified by the registry
backup workflows [48950223571](https://github.com/DiogoRibeiro7/data/actions/runs/48950223571)
and [48969873326](https://github.com/DiogoRibeiro7/data/actions/runs/48969873326).
The modern snapshot includes the main aggregate distributional database,
population/deflator and release metadata. It excludes the separate labour
and live projection feeds. The annual extraction reproduced all six
previously inspected observations in each historical workbook.

Restore the private files with the existing
[registry restoration instructions](https://github.com/DiogoRibeiro7/data/blob/0c031cc2187ab8fabf7a99f80481d8bef3949d63/private-backups/README.md#us-wealth-research-snapshots)
from the pinned registry checkout. The registry restore checks stored
object SHA-256 against its manifest; also compare every restored file
against its immutable acquisition contract before analysis. Use a private
directory outside this public repository, no upstream refresh and no new
data downloader. The current public article-data-v1 adapter accepts
canonical catalogue/Parquet pins; these restricted raw files are not
such inputs. Do not invent catalogue pins or bypass the SDK by pretending
a canonical contract exists. Private execution must use the existing
restoration mechanism and a separately reviewed analysis entry point.

## What has already been checked

The exact [structural receipt](https://github.com/DiogoRibeiro7/data/blob/0c031cc2187ab8fabf7a99f80481d8bef3949d63/external/realtime-inequality-us-wealth/capture-2026-12-12/structural-receipt.json)
and [accounting receipt](https://github.com/DiogoRibeiro7/data/blob/0c031cc2187ab8fabf7a99f80481d8bef3949d63/external/realtime-inequality-us-wealth/capture-2026-12-12/wealth-population-diagnostics-receipt.json)
are the results of registry runs 48970193762 and 49001195273, not a
new research-lab run. They report 29,232 unique rows on the expected grid,
no invalid dates or missing/nonnumeric wealth, and 12,789 of 12,789
aggregate wealth identities satisfied. The mean-wealth interpretation
satisfied none of those identities. The strict combined accounting and
population flags remain false: 19,269 fraction mismatches and 538
population partition mismatches.

For the adult equal-split unit, the arithmetic mean of monthly ratios
of publisher-labelled group aggregate wealth to contemporaneous total
wealth rounds to 2.5% in 1978 and 12.1% in 2025, matching both modern
annotations. This is conditional aggregate-share arithmetic, not
independent verification of percentile membership. A ratio of annual
sums also rounds to those figures. December 2025 rounds to 12.5%;
therefore the rounded benchmarks cannot uniquely establish the chart's
exact annual convention. No per-person wealth estimate is approved.

## Fixed audit sequence

1. **Historical source mapping.** Inspect the restored workbooks'
   actual relevant sheet titles, table notes, header rows, percentile
   columns, dates and units. Candidate workbook sheets from the capture
   inventory are not a validated extraction schema. Record the exact
   sheet and cell ranges with the source hash. Determine whether each
   series is for tax units, households or equal-split adults and how
   wealth is defined and estimated. Retain the original 2016 and 2022
   vintages separately. Verify whether the chart's cited WID historical
   series can be identified without a new acquisition. Do not force
   the 2016 workbook to stand in for an unknown WID vintage.
2. **Benchmark audit.** Evaluate the chart's reported 1916 (11.8%),
   1929 (10.4%), 1978 (2.5%) and 2025 (12.1%) separately. Keep full
   precision internally; compare the rounded results with the stated
   one-decimal annotations. Missing groups, years and incompatible
   population definitions are explicit results, not zeros. The modern
   receipt establishes only the conditional modern comparison above.
3. **Overlap and boundary.** On truly comparable group, population
   and wealth definitions, calculate annual differences in percentage
   points over observed overlapping years between the historical
   and modern vintages. Report coverage, median absolute difference,
   root mean squared difference and maximum absolute difference, with
   signed discrepancies at common dates near the 1975/1976 boundary.
   The last historical year and first modern year are not an overlap
   pair. If comparable definitions cannot be established, show source
   segments separately, without a splice or calibration.
4. **Descriptive research.** Only after the preceding review, compute
   within-source changes and uncertainty/sensitivity across available
   vintages. Use the adult equal-split mean of monthly shares as the
   primary modern convention because the chart identifies adults and
   annual averages. Other populations and annual conventions are
   sensitivity checks, not candidate fits to select retrospectively.
   Retain complete calendar years only for annual estimates; September
   2026 is not the end of a complete year. Negative bottom net wealth
   is possible and is not silently discarded.

For complete calendar year y with twelve monthly group totals W(g,t)
and positive contemporaneous national wealth W(total,t), the primary
modern share in percent is

    S(g,y) = (100 / 12) * sum_t[W(g,t) / W(total,t)].

For a separate sensitivity calculation use 100 times the sum of group
wealth divided by the sum of national wealth. These are different
weighting conventions. Do not apply group population multipliers to
already aggregated wealth, or sum overlapping cumulative top groups.

## Exit criteria and publication boundary

The private run used all five pinned files. The [historical review](historical-benchmark-review.md#annual-comparison-results)
records coverage, missing observations and the independent checks on the
overlap calculations. The [descriptive review](#within-vintage-descriptive-review)
measures changes within each source. The [2012–2019 comparison](#exploring-the-gap-from-2012-to-2019)
examines how the two changes differ. For Realtime Inequality, describe
only the ratio of the publisher's
labelled group wealth to national wealth. The population diagnostics leave
membership of the top 0.01% unverified. Do not join the series or use
agreement at selected dates to calibrate one source to another.

No raw restored files, derived private series, workbook cell excerpts
or private execution artifacts may be committed, uploaded to public
CI or published through the public release workflow. The public
repository may record permissible metadata, methodology, source
references and the already documented benchmark summaries. Public
redistribution permission is unresolved for all three stored source
families. Any new publication figures or data outputs require a
separate file-specific rights review and owner approval.

Review the terms for each proposed use before preparing an article or
releasing figures. The comparison supports descriptive analysis only.

## Within-vintage descriptive review

The first descriptive analysis measures changes within each of the
three retained vintages. [descriptive_review.py](descriptive_review.py)
consumes the exact previously verified comparison JSON from private run
[50076592145](https://github.com/DiogoRibeiro7/data-platform/actions/runs/50076592145).
It requires the reviewed SHA-256, preserves the missing 2020 DINA share,
checks the 100, 107 and 50 observed annual shares respectively, and refuses
a mismatched source or publication/comparability status. It does not restore
or refresh the original data.

The review fixes its descriptive windows before examining the full annual
paths:

| Vintage | Endpoint comparisons |
| --- | --- |
| Saez–Zucman 2016, family tax units | 1916–1929, 1929–1978, 1978–2012 |
| DINA 2022, equal-split adults | Same historical windows, plus 2012–2019 |
| Realtime Inequality, labelled adult equal-split group wealth / total wealth | 1978–2012, 2012–2019, 2019–2025, 1978–2025 |

The years are chart anchors and shared observation endpoints, not estimated
breakpoints or causal treatment dates. For two observed shares S(a) and S(b),
in percent, the change in percentage points is S(b) minus S(a), and the
share ratio is S(b) divided by S(a) when S(a) is positive. Both endpoints
must exist; a missing value is not replaced. Each source also reports
the observed minimum and maximum, including tied years. These are sample
extrema, not confidence bounds or change-point estimates.

For the modern source the mean of monthly shares remains primary. Repeat
each endpoint calculation with the ratio of annual sums and December share;
report their range, spread and whether their direction agrees. The spread
is convention sensitivity, not a statistical confidence interval. There
is no annual observation for incomplete 2026 and no cross-source change,
calibration or splice. In particular, the failed modern population checks
remain binding, irrespective of how similar the labelled shares appear.

### Reproducibility

Extract the comparison JSON from the existing private artifact (or
reproduce it using the documented private workflow and exact pins). Keep
the input and output outside all Git checkouts. Run:

```sh
python studies/economics/comparative-gilded-age/parts/us-wealth-concentration/descriptive_review.py \
  --comparison-report ../private-research-data/annual-wealth-comparison.json \
  --output ../private-research-data/descriptive-review.json
```

The consumer uses the Python standard library, refuses to overwrite a
report and creates the output with user-only permissions on POSIX. It
prints no values to stdout. On 18 December 2026 the input report and its
artifact archive were hash-verified against the prior record. Two local
executions produced byte-identical private JSON
(SHA-256 `09d6d3410d51368d4dedc0c314dfae5a5e66e4f819b1ae4dea426285f59ed1d6`).
An independent direct calculation reproduced 19 pairs of endpoint
differences and ratios and all four modern convention ranges. The
11 synthetic tests, Ruff (repository lint rules) and strict mypy passed
locally. The output records the analysis script and comparison report
hashes. Only methodology and verification metadata are committed; the
private report itself is not a public research artifact.

### Interpretation and publication gate

Published methodology provides a separate reason not to treat agreements
as independent corroboration: in [Real-Time Inequality, appendix B,
p. 51 of the working-paper version](https://eml.berkeley.edu/~saez/BSZ2022-rev1.pdf#page=52),
the authors describe using the February 2022 DINA microfiles as a
starting point for quarterly wealth estimates, revaluing asset and debt
components, and adjusting the extreme upper tail. This documents shared
methodological lineage, not proof of the exact implementation in the
November 2026 JSON release. An overlap check remains valuable as a
diagnostic across vintages, not an independent replication of the
underlying wealth distribution.

The [2016 data page](https://gabriel-zucman.eu/uswealth/),
[2022 DINA release page](https://gabriel-zucman.eu/usdina/) and
[Realtime Inequality methodology](https://www.realtimeinequality.org/methodology/)
were revisited for publication planning. They identify openly accessible
research data and methods, but the reviewed pages did not establish
file-specific permissions for redistributing the exact archived inputs
or releasing new derived series and figures. This review does not
determine that publication is prohibited; it leaves the existing
rights gate unresolved. The original source reports and newly computed
private descriptive statistics must stay private pending the separate
file-specific rights and owner review. No figures have been released,
no article has been declared Medium-ready, and no new data is required
for the descriptive analysis.

## Exploring the gap from 2012 to 2019

Which annual movements account for the difference between the two
2012–2019 changes in the reported US top 0.01% wealth share? This
exploratory question arose after the descriptive review. The analysis
uses the 2022 DINA workbook and the labelled adult equal-split group
in the November 2026 Realtime Inequality snapshot. The family tax unit
series ends in 2012. The missing DINA value in 2020 ends the observed
overlap in 2019.

For each common year, subtract DINA from Realtime Inequality in percentage
points. A positive contribution means this signed gap increased. The gap
can cross zero, so its absolute size can fall even as the signed gap rises.
[divergence_review.py](divergence_review.py) checks all 44 differences
against the original comparison and reconciles the seven annual changes
with the change in the gap between 2012 and 2019. It repeats the checks
using the mean of monthly shares (primary), ratio of annual sums and
December share.

- **Endpoint sensitivity.** For each series, compare all nine pairs of
  starting years in 2012–2014 and ending years in 2017–2019. Also compare
  the two three-year means.
- **Trend sensitivity.** Fit a line with an intercept against calendar year
  for all eight observations and again omitting each year in turn. Keep the
  original time intervals. Slopes are in percentage points per year.
- **Historical context.** Compare all 37 seven-year changes from 1976–1983
  through 2012–2019. Record strictly opposite directions separately from
  a flat endpoint change in either source. Use unrounded changes and
  retain ties for the largest absolute change in the signed gap.
  Windows overlap, so the counts describe these series only.

These calculations locate differences in time. The [comparison of wealth
methods](wealth-methods.md) traces how each source treats the Forbes 400,
asset values and ranking. It tests how far blending adjacent annual
shares can move the endpoint change. The [valuation and ranking
analysis](valuation-and-ranking.md) derives a conditional bound on
relative price changes and shows why the published shares cannot
separate asset revaluation from changes in group membership.
Shared inputs and unresolved population checks still limit interpretation.

### Private reproduction

Use the same verified comparison JSON as the descriptive review. Both
paths must be outside Git checkouts. Choose a new output file for each run.

```sh
python studies/economics/comparative-gilded-age/parts/us-wealth-concentration/divergence_review.py \
  --comparison-report ../private-research-data/annual-wealth-comparison.json \
  --output ../private-research-data/divergence-review.json
```

On 21 December 2026 the archive and comparison hashes matched the original
record. The earlier descriptive report reproduced its recorded digest.
Two Python 3.12.16 runs produced identical private diagnostic reports
(SHA-256 `661aba13ab259577c1bd948b8833c5d0f2a24dd8dd0455cb30d2c1665fb6f095`).
Separate NumPy and SciPy calculations reproduced 21 annual changes,
111 rolling comparisons, 36 endpoint pairs, four contrasts of three-year
means and 36 slopes within an absolute tolerance of 1e-12.

The [registry's file review](https://github.com/DiogoRibeiro7/data/blob/072e04534f27db0d0f77d610dfde702670e4fa38/private-backups/README.md#us-wealth-file-review)
leaves redistribution unresolved. The acquisition pin is unchanged.
Keep the results private pending a review of the proposed use and owner
approval. No series splice or release of figures is approved.
