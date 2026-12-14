# Part 1 — Is Europe really falling behind?

Status: design recorded and nine curated input identities pinned on
10 December 2026. See [data readiness](data-readiness.md) and
[article-data.json](article-data.json). The subsequent authorised run and
offline replay were reported as successful in the editorial evidence review,
and all six figures were reviewed for publication. The author has not yet
published the article. The execution archive is not publicly available;
independent public replay from that archive is not claimed.

## Questions

Distinguish absolute real GDP per capita growth from changes in relative
economic standing, and both from productivity and household welfare.
Does the EU lose ground against the United States? Does China converge
towards the EU? Do output, household resources and well-being move in the
same direction? The analysis is descriptive; accounting identities do not
identify causal effects of taxation, regulation, innovation or migration.

## Population and periods

- Primary geography: fixed EU-27 (2020 membership), United States and China.
  Show Portugal separately. UK and Japan are contextual comparisons where
  the definitions are compatible. Distinguish the EU from geographic Europe.
- Annual observations from 1995, with reference years 2000, 2007 and 2019
  and the latest shared complete observation year for each indicator.
  Report historical Maddison and modern WDI results as separate vintages.
- Report endpoints, coverage, flags and missing cells. No extrapolation,
  zero-filling or silent interpolation. Keep membership fixed between
  comparison endpoints. Reconcile published EU aggregates with constructed
  aggregates where definitions agree; do not double count members.
- Show a member-country distribution rather than interpreting an EU mean
  as a typical country. Portugal does not stand for Europe.

## Measures and estimands

| Dimension | Measure | Interpretation |
| --- | --- | --- |
| Historical output | Maddison real GDP per capita in common purchasing-power units | Within-vintage levels and growth |
| Modern output | Constant-PPP real GDP per capita, or consistently measured total real GDP divided by population | Real levels and growth |
| Relative performance | GDP per capita relative to US, absolute and relative log changes | Relative decline need not be absolute decline |
| Productivity | Real GDP per employed person; GDP per hour if comparable | Per-worker and per-hour measures differ |
| Labour utilisation | Employment/population | Distinguish employment from participation and hours |
| Household resources | Actual individual consumption and median equivalised disposable income in comparable purchasing-power units | Output is not typical household income |
| Distribution | Harmonised disposable-income inequality, quantile ratios or poverty where available | Do not mix market and disposable income |
| Well-being | Life expectancy; further outcomes only with defensible coverage | No arbitrary composite score |

For common real output Y, population N and employed persons E,
Y/N = (Y/E) * (E/N). Changes in log GDP per resident can be decomposed
into changes in log GDP per worker and log employment per resident only
with compatible concepts, vintages, geography and periods. If they do
not match, report separate measures and do not force the identity.

Calculate the EU per-capita aggregate as sum(Y_i)/sum(N_i) in common
purchasing-power units, not an unweighted country average. Productivity
aggregation uses employment weights. Never sum country-specific
constant-local-currency GDP levels across currencies, average national
Ginis to infer an EU Gini, or average medians to infer an EU median.
Current-PPP levels permit same-year comparisons, not real intertemporal
growth; current-dollar GDP is a separate exchange-rate-sensitive lens.
Report compound annual growth, levels, relative gaps and log-change
contributions. Use common endpoints and compatible samples.

## Canonical registry discovery

Registry metadata was inspected at observed revision
`8503770677ac9e44e68f8f5f5c0a78d590c1b14a` of the shared
[data registry](https://github.com/DiogoRibeiro7/data). This inventory is
discovery evidence, not a binding data contract. Verify exact source
files, sizes, SHA-256, observation coverage, units, licensing and
curated lineage before use. A subsequent lookup of the observed revision
returned an error, so re-confirm accessibility before recording pins.

| Existing registry dataset | Metadata scope | Use and limits |
| --- | --- | --- |
| [Maddison Project Database 2023](https://github.com/DiogoRibeiro7/data/tree/main/datasets/maddison-project-database-2023) | Historical GDP per capita and population, original workbook | Historical panel; confirm actual country/year coverage and units |
| [WDI GDP resilience](https://github.com/DiogoRibeiro7/data/tree/main/datasets/world-bank-wdi-gdp-resilience-2026-11-26) | 33 economies, 1995–2025; constant USD, current USD and current PPP total GDP, population and sector shares | Within-country real growth and cross-sectional PPP output; modern constant-PPP total output is not established by this snapshot |
| [WDI deflators, CPI and productivity](https://github.com/DiogoRibeiro7/data/tree/main/datasets/world-bank-wdi-deflators-cpi-productivity-2026-12-07) | 1990–2025 all WDI economies and aggregates; output per worker in constant 2021 PPP dollars, household consumption in local currency and deflators | Output per worker; check employment concepts and gaps; local-currency consumption is not cross-country PPP income |
| [Eurostat quality of life](https://github.com/DiogoRibeiro7/data/tree/main/datasets/eurostat-europe-quality-of-life-2026-12-01) | EU-27 and selected European economies; AIC and GDP PPS indices, median equivalised income, health and well-being | European within-year comparisons; does not by itself cover US/China |
| [Eurostat income, consumption and wealth](https://github.com/DiogoRibeiro7/data/tree/main/datasets/eurostat-income-consumption-wealth-2026-12-01) | Experimental resource shares, 2010/2015/2020 | Supplementary European distributional lens; not a harmonised annual international series |

These records identify existing snapshots, not a request to acquire them
again. Discover compatible curated catalogues and consumer records first.
Reuse exact verified vintages through data-platform-access. If an existing
snapshot has not been curated, curate it in the shared platform; do not
introduce a study-specific downloader or raw-registry fallback.

### Gaps to resolve

1. Modern real GDP in constant PPP units for all target economies (candidate
   WDI series NY.GDP.MKTP.PP.KD), population and compatible employment
   totals. Reuse an existing snapshot if discovery finds one.
2. Harmonised output per hour and hours worked. If coverage is insufficient,
   keep the per-worker measure and state the limit.
3. International household consumption per person in common purchasing-
   power units and comparable median disposable income, inequality and
   life expectancy. OECD, World Bank and national surveys are candidates,
   not confirmed coverage. Where definitions cannot be harmonised across
   the regions, report separate panels with explicit gaps.
4. Verified registry-to-archive lineage and an article-data-v1 contract.
   Do not create placeholder catalogue hashes, artifact hashes or run
   specifications implying available evidence.

## Robustness and evidence

Compare fixed EU-27 with broader-Europe definitions separately.
Compare historical and modern series on overlapping years without splicing
levels. Compare subperiods before and after the global financial crisis
and pandemic, without treating breakpoints as causal interventions.
Discuss PPP revisions, hours, demographic composition and multinational-
related GDP distortions. Report exclusion of Ireland and Luxembourg as
sensitivity analyses, not a change to the primary definition.

Planned outputs: coverage and source/unit tables, real output per capita
and relative-to-US trajectories, compatible growth accounting, member-
country distributions, household and well-being comparisons. Report
descriptive uncertainty, revisions and sensitivity rather than inventing
sampling confidence intervals for national accounts.

Complete curated-input discovery and resolve genuine gaps upstream.
Validate an exact contract offline. Implement typed and tested analysis
with aggregation, identity, missingness and unit mismatch checks.
Add the common run specification only with verified inputs and declared
outputs. Run and replay from a clean commit, then stage reviewed Medium
and print assets. No empirical conclusion is established by this design.

## Execute and reproduce

With the nine exact catalogue and Parquet identities prepared in the shared
verified cache, use the normal platform-mode runner from a clean checkout:

```bash
poetry sync --extras platform --extras figures
poetry run medium-research run --spec studies/economics/european-paradox/parts/comparative-performance/run.json --destination ../european-paradox-run --timeout 120
poetry run medium-research reproduce --spec studies/economics/european-paradox/parts/comparative-performance/run.json --destination ../european-paradox-replay --expected ../european-paradox-run/manifest.json --timeout 120
```

The analysis reads only the runner's verified Parquet report. Outputs are
`results/panel.csv` (long-form annual grid with source flags),
`results/coverage.csv` (observed, null, absent and flagged counts), and
`results/summary.json` (common-year growth, member distributions, EU total
reconciliation, accounting residuals and dated welfare comparisons). For
derived series, null means missing or invalid required inputs; the coverage
grid includes years and geographies outside some source scopes. All six
figures have separate Medium PNG, print PDF and metadata assets. The
current-PPP and current-PPS levels are not used to calculate real growth.
The ratio of PPP-valued household consumption to PPP-valued output is a
volume comparison, not a nominal national-accounts expenditure share.
The original implementation preceded the subsequent empirical run and
editorial review. The instructions above describe the runner; they do not
by themselves establish public access to the exact archived inputs.
