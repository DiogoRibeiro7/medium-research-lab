# Growth and wealth concentration, 1870–1910

Status: analysis specification and exact accepted data pins recorded on
10 December 2026. No empirical result or publication figure is claimed here.

## Question and scope

Can real output per person increase while wealth ownership becomes more
concentrated? Compare the United Kingdom, France and the United States
as selected historical cases, with Sweden as a contextual comparison.
The sample is not representative of the world. The intended paired
interval is 1870–1910, with 1913 retained solely as output context.
This is descriptive, not a causal model or a test of a universal law.

## Inputs

The [article-data contract](article-data.json) uses accepted v2 archive
identities; neither a raw-registry fallback nor a hosted provider is
accessed by the study. Use the existing offline SDK and verified cache.

| Input | Measure | Source |
| --- | --- | --- |
| Maddison | Real GDP per capita in 2011 international dollars | [Maddison Project Database 2023](https://doi.org/10.34894/INZBF2), CC BY 4.0 |
| Wealth | Share of wealth held by the richest 10%, already in percent | [Alfani and Schifano, DataverseNL v1.2](https://doi.org/10.34894/AYMP5W), CC0 1.0 |

The original source country codes are matched through the explicit mapping
in [config.json](config.json), not an implicit ISO conversion of Webmapper
codes. The country name in the wealth source must agree with the mapping.
Map boundary dates are not dates of economic measurement. Historical
territorial and wealth-population definitions may differ across sources;
the matching identifies cases, not a demonstrated harmonisation.

## Estimands and selection

For country i with positive real GDP per capita G and source wealth
percentage W, use common benchmark years a and b:

- Cumulative real GDP per capita growth: 100 × (G_b / G_a − 1).
- Annualised growth: 100 × ((G_b / G_a)^(1/(b−a)) − 1).
- Change in wealth share: W_b − W_a, in percentage points.

Select a single common interval for the three primary countries.
Candidates must have both measures at each exact year in all three
countries. Start and end are within five years of their respective
targets; endpoints must precede 1913, and a < b. Rank candidate
intervals by total absolute deviation from the targets, then start
year and end year ascending. Use the first as primary and report the
others as endpoint sensitivity. Sweden is evaluated on those same
intervals only when both of its endpoints are available. Never shift
its window or omit a primary case to obtain a result. If no common
interval exists, report insufficient coverage with no paired estimates.

Report the entire 1865–1913 country-year coverage grid, actual source
values, presence flags and source row for the wealth cells. Missing
values remain absent; no new interpolation, extrapolation or
zero-filling. GDP in 1913 is context only, never paired with 1910 wealth.

## Source quality and interpretation

The [OECD chapter](https://www.oecd.org/en/publications/how-was-life-volume-ii_3d96efc5-en/full-report/component-10.html),
Alfani and Schifano (2021), *Wealth inequality in the long run*,
describes the mixture of historical sources and estimates. Table 5.2
identifies 81 of 240 top-decile cells as interpolated by the source
authors. Table 5.6 marks especially tentative values, including UK
1880 and 1890; it does not bracket the four selected countries'
1870 and 1910 estimates. This is not a guarantee of comparable
measurement or direct observation. The machine-readable workbook
does not encode the cell-level estimation method. Use benchmark
points rather than a falsely precise annual wealth trajectory.
The absence of a bracket does not certify high quality.

GDP per capita is a national-account average, not median income.
The top-decile share is a distribution of wealth stocks, not the
allocation of the contemporaneous increment to GDP. Neither
measure establishes median wealth, real wages, poverty, political
influence or the mechanism of concentration. No top 1% estimate
is inferred from the top 10%; that is a different dataset.
Do not fit regressions or report sampling p-values from three
selected historical cases. Discuss historical reconstruction,
territorial comparability and source uncertainty before interpretation.

## Execution and publication gate

The numerical analysis reads verified local Parquet paths through
the shared runner, and writes coverage, aligned comparison and summary
files. The [run specification](run.json) declares only these outputs.
Tests use synthetic data, not historical source values.

The [source bibliography review](source-bibliography.md) records the
applicable entries from both MPD source sheets and the wealth compilation's
country-level source notes. Resolve the remaining short citation and review
all attributions before publication. The public study does not contain
private manuscripts or infrastructure credentials.

## Empirical preview

Use the existing [Study release workflow](../../../../../.github/workflows/study-release.yml)
with preview_only enabled, on main after the reviewed changes merge. The
following inputs run and replay the numerical analysis against the pinned
archive identities without creating a release or tag:

| Input | Value |
| --- | --- |
| spec | `studies/economics/comparative-gilded-age/parts/growth-and-wealth/run.json` |
| include | `results/coverage.csv results/comparisons.csv results/summary.json` |
| tag | `comparative-gilded-age-growth-wealth-v1` |
| extras | `platform` |
| timeout | `120` |
| platform_lab_commit | `89cfa42fdf9bcde2b3d3c4acdd0658eb68ccd632` |
| preview_only | `true` |

The platform commit contains the two recipes and their independently pinned
registry commits. The existing rebuild script must resolve the exact accepted
hashes before the runner can execute. Inspect the preview artifact and review
its coverage and comparison results before implementing publication figures
(indexed GDP, wealth benchmarks, aligned changes and coverage). An Actions
artifact in this public repository is not confidential; only the declared
public-source research outputs are selected here. A successful preview is
not a scientific approval or a publication release.
