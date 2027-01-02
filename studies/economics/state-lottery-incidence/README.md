# The mathematics of desperation: US state lottery finances and incidence

**Status:** fiscal analysis executed and replayed locally on
verified registry inputs; income-incidence evidence from published studies
only. No new household or ZIP-level analysis is claimed. This is a technical
research companion; the Medium manuscript belongs in the private editorial
repository.

## Question and design

The population is the 50 US states plus the separately published US aggregate,
FY2012–2024. The Census panel is the complete 663-row file, including reported
zeros; DC is not present. All 13 national rows reconcile exactly with the 50
state rows for every published account. Do not double count them.

Define sales (Z51), prizes (Z52), administrative expenses (Z53), and published
proceeds (Z54). Gross retention is sales minus prizes; the Census classification
calls that amount net lottery revenue (U95), classifying it as miscellaneous
general revenue rather than a conventional tax. Published proceeds are the
separate reported after-administration figure. Report the residual
sales − prizes − administration − proceeds, never force the accounting
identity. See [Census Classification Manual, ch. 10](https://www2.census.gov/programs-surveys/govs/about/2006_classification_manual.pdf)
and [Census 2026 fiscal summary](https://www.census.gov/library/stories/2026/04/state-lottery-ticket-sales-soar.html).

Use World Bank WDI US annual CPI (FP.CPI.TOTL), in 2024-dollar terms, for
the national fiscal totals. The calendar-year index approximates price
levels for state fiscal-year flows; no exact within-FY price timing is
assumed. For per-resident rates divide by summed July 1 population estimates
of the same 50 states, not the US estimate including DC. Census population
Vintage 2020 covers 2012–2019 and Vintage 2025 covers 2020–2024. Do not
calculate a per-resident growth rate across the Census rebasing boundary.
Use a population-weighted ratio of totals, not a simple average of states.
For sensitivity repeat the per-resident calculation among positive-sales
states each year and among states with positive sales throughout 2020–2024.
A zero-sales state has an undefined sales-based retention rate, not a zero
rate. The data are administrative totals for a fixed population; sampling
p-values and pseudo-confidence intervals are not warranted.

For FY2024, describe all 50 state estimates, and the unweighted empirical
quantiles of gross retention per resident among positive-sales states.
Different game mixes, state reporting conventions, travel and cross-border
purchasing limit comparability; these ratios are not losses of residents,
player-level return rates, income burden or poverty measures. Use them as
descriptive scales. The full extent of game-type accounting differences
has not been audited. Interpret unusually high retention shares accordingly.

## Sources

Exact file paths, merged registry commit, and verified SHA-256 values are
in [inputs.json](inputs.json). The source data stay in the shared registry,
not this repository:

- [Census lottery accounts FY2012–2024](https://github.com/DiogoRibeiro7/data/tree/6143daa9a8f0275870d5b94f1f69078a138e6e0c/datasets/census-state-lottery-finances-2027-01-02), public-domain US federal data.
- [Census Population Estimates Vintage 2020](https://github.com/DiogoRibeiro7/data/tree/6143daa9a8f0275870d5b94f1f69078a138e6e0c/datasets/census-state-population-vintage-2020) and [Vintage 2025](https://github.com/DiogoRibeiro7/data/tree/6143daa9a8f0275870d5b94f1f69078a138e6e0c/datasets/census-state-population-vintage-2025), public-domain US federal data.
- [World Bank WDI FP.CPI.TOTL](https://github.com/DiogoRibeiro7/data/tree/6143daa9a8f0275870d5b94f1f69078a138e6e0c/datasets/world-bank-wdi-deflators-cpi-productivity-2026-12-07), source release 2026-11-11, IMF International Financial Statistics via WDI, CC BY 4.0 subject to original provider terms.

No platform cache or Parquet/catalogue hash is asserted; the offline
entrypoint consumes exact registry files directly, following the existing
wealth-ranking study precedent. There is no provider request, platform
deployment, or data copy in Git.

## Observed results

| Quantity | Value |
|---|---:|
| FY2024 ticket sales | $104.681bn |
| FY2024 prizes | $70.170bn |
| FY2024 gross retention | $34.510bn |
| FY2024 administration | $4.853bn |
| FY2024 published proceeds | $29.657bn |
| Gross retention share (2012 → 2024) | 37.48% → 32.97% |
| FY2024 gross retention per resident, all 50 states | $101.71 |
| FY2024 gross retention per resident, positive-sales states | $106.11 |
| FY2024 published government proceeds per resident, all 50 states | $87.40 |
| Nominal ticket sales growth, 2012–2024 | 76.49% |
| Real ticket sales growth, 2012–2024 | 29.17% |
| Real gross retention growth, 2012–2024 | 13.62% |
| Real published proceeds growth, 2012–2024 | 11.74% |

Gross retention grew 9.15% per resident in real terms during 2012–2019 and
4.46% during 2020–2024. Restricting the latter to the 45 consistently
positive-sales states gives 4.50%. Real 2024 gross retention remains below
its 2021 peak in this panel. In FY2024, 45 states report positive sales; the
five zero-sales states are Alabama, Alaska, Hawaii, Nevada and Utah.
Among positive-sales states, unweighted gross retention per resident has a
median of $93.49, first and third quartiles of $51.17 and $128.76, and spans
$22.09 (North Dakota) to $354.27 (Rhode Island). These measures describe
transactions reported by states, not losses by household or by ZIP.

The FY2024 national residual is $1,000. The FY2021 national residual is
$914.634m, including a $950.618m Massachusetts state residual offset in
part by other states. We preserve these reported discrepancies. The
difference between 2024 gross retention and proceeds is primarily
administration. Never substitute one amount for the other.

## Independent distributional evidence

See [literature-review.md](literature-review.md). The article can present
published evidence of regressivity with appropriate time, outcome and unit
qualifications. The BLS 2024 archive acquisition returned HTTP 403, so
this study has no original household-income estimate or nationally linked
ZIP sales data. The empirical contribution is fiscal scale and variation,
not identification of deliberate government targeting.

## Reproduction and owner review

From the repository root, against a local registry checkout containing
the exact pinned bytes:

```bash
poetry run python studies/economics/state-lottery-incidence/analysis.py \
  --registry /path/to/data --output /path/to/fresh-results
poetry run python studies/economics/state-lottery-incidence/figures.py \
  --results /path/to/fresh-results/summary.json --output /path/to/fresh-figures
poetry run pytest -q tests/test_state_lottery_incidence.py
```

All four input hashes were checked against the merged registry pins. Five
offline tests passed; the analysis and all three figure pairs were rendered
twice in the local environment, yielding byte-identical result and figure
files. The local drawing environment has Matplotlib 3.10.8 but not
UltraPlot; the shared exporter uses its documented Matplotlib backend and
standard house colours. This is not a locked Poetry full-run or a release
tag. No new dependency or CI job was introduced. The technical output
is submitted for owner review in the PR, not published as a release.

- [Result tables and summary](publication/results)
- [Real fiscal scale](publication/figures/real-fiscal-scale)
- [Real retention per resident](publication/figures/real-retention-per-resident)
- [State retention tails](publication/figures/state-retention-2024)

The figures are original analyses of the cited public data; their use in
the author's article is subject to owner approval and source attribution.
For the Medium handoff, take the exact PNG files, associated captions/alt
text and result inventory from the reviewed revision. No separate asset
licence or public release is asserted.
