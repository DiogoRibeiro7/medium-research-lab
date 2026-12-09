# Lagged correlation matrices for fiscal policy and macroeconomic outcomes

Status: active. Design recorded before the EU data were acquired. One
methods article, no thesis: each method is applied to the same panel and
the conclusion is drawn from what the methods show. The analysis runs under
the experiment runner on curated platform inputs, see
[the part README](parts/matrix-audit/README.md).

Note added after acquisition: `une_rt_a` now starts in 2009 for most member
states, so unemployment comes from the Labour Force Survey table `lfsa_urgan`
(1995 onward, with Eurostat's break flags). Two checks were added after the
first run and are labelled as such in the outputs: a leave-one-country-out run
of the local projections, debt against past and future three-year growth, and
a conditional version of the one-year leads from
fiscal ratios to unemployment that controls for GDP growth.

## Starting point

Dashboards often show a Pearson correlation matrix of national indicators
with a lag selector (no lag, one, two or three years). Each cell is read as
"the column, *k* years earlier, moves with the row". The study asks what that
object measures when the indicators are annual, persistent, expressed as
ratios to GDP, exposed to common European shocks and linked to each other by
policy reaction as well as by policy effect.

## Question

In an annual EU-27 panel of fiscal policy and macroeconomic indicators, what
does the lagged correlation matrix measure, and which of its cells survive:

1. a change of transformation (levels, linear detrending, changes);
2. prewhitening and the cross-correlation function;
3. inference that accounts for persistence and for the number of cells;
4. removal of common shocks and of single influential years;
5. Granger tests run in both directions;
6. local projections with fixed effects and lagged controls?

The study is descriptive and methodological. No cell, test or projection
is interpreted as a causal policy effect, because nothing in the design
isolates policy variation that is independent of the economy.

## Data

Panel: the 27 current EU member states, annual, 1995 to 2025, unbalanced
where a series starts later.

- Eurostat `gov_10a_main`, general government (S13), percent of GDP:
  total expenditure (TE), total revenue (TR), net lending or borrowing (B9),
  gross fixed capital formation (P51G), social benefits other than social
  transfers in kind (D62PAY).
- Eurostat `nama_10_gdp`: real GDP growth (CLV_PCH_PRE) and nominal GDP
  (CP_MEUR), used for real expenditure growth.
- Eurostat `prc_hicp_aind`: HICP all items, annual average rate of change.
- Eurostat `lfsa_urgan` (planned as `une_rt_a`, see the note above):
  unemployment rate, ages 15 to 74, percent of the labour force.
- Eurostat `gov_10dd_edpt1`: general government gross debt, percent of GDP.

The first three reuse verified registry snapshots
(`eurostat-government-spending-gdp-2026-11-28` and
`eurostat-debt-adjustment-incidence-2026-12-01`). Unemployment and debt are
a new registry snapshot. The data platform curates the five files, as
published, into the `eu-fiscal-cycle` Silver tables (registry commit
`0feb04e`), and the analysis reads them through its pinned
`article-data.json`, by catalogue and Parquet SHA-256.

### Ten variables

Policy side: expenditure ratio, revenue ratio, budget balance, public
investment ratio, social benefits ratio, debt ratio, and real expenditure
growth. Real expenditure growth is derived as the change in the log
expenditure ratio plus log real GDP growth, so it removes the GDP
denominator from the expenditure ratio.

Outcome side: real GDP growth, unemployment rate, HICP inflation.

The split is a label for reading the matrix, not a claim of exogeneity.
Every fiscal ratio responds to the economy.

## Conventions

A matrix cell at lag *k* correlates the row at year *t* with the column at
year *t* − *k* over the years where both exist (the dashboard convention).
A pair cross-correlation at horizon *h* correlates the policy variable at *t*
with the outcome at *t* + *h*. Positive *h* means policy leads.

## Methods, in the order the article uses them

1. **Naive matrix.** Pearson correlations in levels, lags −3 to 3,
   pairwise-complete years, per country. Summaries: median absolute
   correlation by lag, share of cells with |*r*| ≥ 0.7, and the correlation
   between the lag-0 matrix and the lag-*k* matrix across cells (how much the
   lag changes the picture). Portugal is shown as the worked example.
2. **Persistence.** Lag-1 autocorrelation of every series in every country.
   Bartlett's large-sample variance of a cross-correlation between two
   independent AR(1) series, (1 + *a* *b*) / (*n* (1 − *a* *b*)), gives a
   persistence-aware standard error for each cell.
3. **Transformations.** Levels; linear detrending; changes (first
   differences of ratios, stocks and the unemployment rate; growth and
   inflation rates kept as they are). Over-differencing is shown
   analytically: differencing two stationary series with contemporaneous
   correlation *c* and no serial correlation creates a cross-correlation of
   −*c*/2 at lags ±1.
4. **Prewhitening.** Box–Jenkins: fit an AR(*p*) to the policy series by AIC
   (*p* ≤ 3), filter both series with it, and compute the cross-correlation
   function at horizons −5 to 5. Haugh's double prewhitening (each series by
   its own AR) gives the portmanteau test of independence over |*h*| ≤ 3.
   Five focal pairs: debt ratio and growth, budget balance and growth,
   social benefits and unemployment, public investment and growth, and the
   expenditure ratio against real expenditure growth versus GDP growth.
5. **Inference across the matrix.** Per country and for each
   transformation, the share of cells flagged by: the naive 5 % rule
   1.96 / √*n*; the Bartlett AR(1) rule; pointwise p-values from AR-sieve
   surrogates (each series refitted as an AR by AIC and regenerated from
   resampled residuals, independently across series, 499 surrogates);
   Benjamini–Hochberg at 5 % on those p-values; and the family-wise
   max-|*r*| threshold from the same surrogates.
6. **Panel issues.** Pooled, within-country, two-way demeaned and
   mean-group correlations for the debt and growth pair. Cross-sectional
   dependence of each changed series (average pairwise correlation across
   countries and Pesaran's CD statistic). Mean-group cross-correlations
   before and after removing year means. Leave-one-year-out influence on the
   mean-group lag-0 and lag-1 correlations.
7. **Granger in both directions.** Dumitrescu–Hurlin panel test with two
   lags on changes, for each focal pair in both directions, with and without
   year means removed.
8. **Local projections.** For horizons 0 to 4, the cumulative change in the
   outcome from *t* − 1 to *t* + *h* on the policy change at *t*, two lags of
   the policy change and of the outcome change, country and year fixed
   effects, standard errors clustered by country. Reverse projections
   (policy response to the outcome) and a sensitivity run without year
   effects and without lagged outcomes.
9. **What survives.** A final matrix of changes, year means removed, each
   series prewhitened by its own AR, averaged across countries, with
   panel z statistics and Benjamini–Hochberg control across all cells.

## Competing explanations for any surviving cell

- **Policy reaction.** Fiscal ratios respond to growth and unemployment
  through automatic stabilisers and discretionary decisions, so a cell can
  reflect the outcome driving the policy.
- **Denominator.** Every ratio to GDP moves when GDP moves, even with fixed
  spending or revenue.
- **Common shocks.** The 2009 recession, the euro-area debt crisis and the
  2020 pandemic hit all member states at once.
- **Measurement timing.** National accounts revisions, calendar-year
  aggregation and the recording of one-off operations.
- **Heterogeneity.** Countries differ in fiscal rules, size of stabilisers
  and exposure to shocks, so a mean-group average can hide opposite signs.

## Limitations

Thirty-one annual observations per country at most. No identified policy
shocks, so the local projections are conditional associations. Fixed
current EU membership regardless of accession dates. The euro-area
monetary policy is common and not modelled.
