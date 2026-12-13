# US wealth concentration since 1913: source and comparability audit

Status: acquisition and private preservation complete; conditional modern
benchmark arithmetic reproduced in the data registry; historical series
comparability and research execution pending. The published 2016 appendix
benchmark comparison is recorded in [the historical review](historical-benchmark-review.md).
No new workbook-based empirical run,
consumer registration, publication approval or data release is claimed
by this handoff.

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
| Piketty–Saez–Zucman DINA, February 2022 distributional workbook | [Contract](https://github.com/DiogoRibeiro7/data/blob/0c031cc2187ab8fabf7a99f80481d8bef3949d63/acquisitions/contracts/piketty-saez-zucman-us-dina-2022.json) | Private R2; separate comparison vintage, verify relevant wealth table coverage |
| Realtime Inequality, 25 November 2026 historical release | [Contract](https://github.com/DiogoRibeiro7/data/blob/0c031cc2187ab8fabf7a99f80481d8bef3949d63/acquisitions/contracts/realtime-inequality-us-wealth.json) | Private R2; 609 months, January 1976–September 2026; 16 groups and three unit definitions |
| WID historical wealth shares | [External source record](https://github.com/DiogoRibeiro7/data/blob/0c031cc2187ab8fabf7a99f80481d8bef3949d63/external/world-inequality-database-wealth-shares/README.md) | Distinct external reference; exact vintage for chart not established, no canonical bulk mirror |

Five files, 18,430,945 bytes, were stored and verified by the registry
backup workflows [48950223571](https://github.com/DiogoRibeiro7/data/actions/runs/48950223571)
and [48969873326](https://github.com/DiogoRibeiro7/data/actions/runs/48969873326).
The modern snapshot includes the main aggregate distributional database,
population/deflator and release metadata. It excludes the separate labour
and live projection feeds. The historical workbooks are byte-pinned, not
yet verified at the relevant observation/column level.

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

The next research task is the historical source mapping and benchmark
audit, not more data acquisition. Produce a reviewed private report
with verified source hashes, sheet/column mapping, benchmark comparisons,
missing coverage and the population/wealth comparability decision.
Resolve or explicitly limit the unresolved population semantics before
describing the modern estimates as independently validated percentiles.
Do not declare an active downstream consumer until a verified execution
actually uses the pinned inputs.

No raw restored files, derived private series, workbook cell excerpts
or private execution artifacts may be committed, uploaded to public
CI or published through the public release workflow. The public
repository may record permissible metadata, methodology, source
references and the already documented benchmark summaries. Public
redistribution permission is unresolved for all three stored source
families. Any new publication figures or data outputs require a
separate file-specific rights review and owner approval.

This handoff intentionally adds no new runner, connector, dependency,
workflow or manuscript. Once the source mapping is verified, implement
only the necessary private analysis and tests against the confirmed
schema. Stop if the data cannot support a comparable historical series;
do not expand into causal modelling or a new article before this
bounded audit is reviewed.
