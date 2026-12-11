# How measurement choices reorder country rankings of wealth

Status: active. Design recorded on 11 December 2026, before the conversion
inputs were acquired and before the full UBS tables were transcribed. Before
this design the author saw a LinkedIn post (not his) and the UBS press release:
the United States is 2nd by mean and 28th by median wealth per adult, and the
first three markets of each list. No other result was seen.

## Starting point

A post built on the UBS Global Wealth Report 2026 says the United States is the
second richest country in the world and also the 28th, depending on whether the
mean or the median is used. The author's thesis, chosen on 11 December 2026:
every ranking is a choice. Mean or median is one choice among several, each
defensible, and each reorders countries. The study measures how far.

## Question

Among the European markets and the United States that appear in both UBS 2026
top-30 tables (average and median wealth per adult), how far does each
country's rank move across five choices, which choice moves ranks most with the
others held fixed, and how much of the US move from 2nd to 28th survives inside
a fixed comparison set?

## Inputs

1. **UBS Global Wealth Report 2026** (30 June 2026), Table 1 "Wealth per adult in
   USD: the top 30" (average and median, page 14) and the debt share of gross
   wealth (page 18), transcribed into [ubs-gwr-2026-tables.json](ubs-gwr-2026-tables.json)
   from the author's copy of the PDF, pinned by its SHA-256. The PDF is not
   redistributed. UBS values are in US dollars at end-2025 exchange rates and
   exclude entitlements to state pensions unless fully funded.
2. **OECD Wealth Distribution Database**, registry dataset
   `oecd-household-distribution-sector-debt-2026-12-01`, file
   `raw/wealth_distribution.csv` (SHA-256 `68cc5def…`): survey-based net wealth
   in national currency, mean and median per household and mean per person,
   latest survey year per country.
3. **World Bank WDI**, registry dataset
   `world-bank-wdi-wealth-ranking-conversions-2026-12-11`: PPP conversion factors
   for GDP and for private consumption, the period-average official exchange
   rate, and population by sex and age, 2009–2025.
4. **ECB euro reference rates**, registry dataset
   `ecb-euro-reference-rates-2025-year-end-2026-12-11`: the last reference rates
   of 2025, to bring UBS dollar values back to national currency on the same
   year-end basis UBS used.

Exact registry commits and file digests are in [inputs.json](inputs.json). The
analysis checks every digest before reading a file and never downloads anything.

## Design

**Comparison sets.** S is every market that is European or the United States
and appears in both UBS top-30 tables. S\* is the members of S that the OECD
database also covers. Two multiverses are run, each ranking one fixed set
under every specification it supports: the UBS specifications on S (which keeps
Switzerland and Sweden, absent from the OECD database), and all specifications
on S\*. Ranks are 1 for the highest value.

**Specifications.** Five choices, combined where the published data allow:

- Source: UBS (national balance sheets and modelled distributions, 2025) or
  OECD (household surveys, latest year, 2017 to 2023 depending on the country).
- Statistic: mean or median.
- Population unit: UBS per adult (20 and over) or per person (mean only, mean
  per adult times the adult share of the population); OECD per household (mean
  and median) or per person (mean only). A median per person or per household
  cannot be derived from a median per adult, so those cells stay empty.
- Currency basis: market exchange rate (UBS: end-2025, as published; OECD:
  period-average rate of the survey year), PPP for GDP, PPP for private
  consumption. UBS dollars are first returned to national currency with the
  ECB year-end cross rate against the dollar, then divided by the 2025 PPP.
- Net or gross: UBS mean per adult divided by one minus the debt share of gross
  wealth, where page 18 covers every member of S\*; otherwise reported only for
  the covered subset.

That gives 9 UBS specifications on S (12 with gross wealth) and 18 on S\*
(21 with gross wealth).

**Outputs.**

- The rank of every country in S\* under every specification.
- For each country the best, worst and median rank and the range.
- Kendall's tau-b between every pair of specifications.
- One-factor sensitivity: for each choice, the mean absolute rank change across
  all pairs of specifications that differ in that choice alone.
- The US rank under every specification in S\*, next to the published world
  ranks (2nd and 28th of the markets UBS covers).

No statistical test is run: the ranks describe a fixed set of published
estimates, not a sample. Uncertainty in the estimates themselves (UBS models,
survey sampling) is discussed, not quantified.

## Limitations recorded in advance

- UBS publishes only the top 30 of each list, so S is a selected set.
- OECD survey years differ by country; values are not moved to a common year.
- PPP factors for 2025 are extrapolations from the 2021 ICP round.
- Pension entitlements are excluded by both sources in different ways, which
  is one more choice the published data cannot vary.

## Files

- `ubs-gwr-2026-tables.json`: transcription of the UBS tables, with page numbers
  and the PDF digest.
- `inputs.json`: registry commits, paths and digests of every other input.
- `analysis.py`: the rankings, ranges, correlations and sensitivities.
- `figures.py`: the publication figures, from the analysis output only.

## Running

From the repository root, with a checkout of the data registry at the commit in
`inputs.json`:

```bash
poetry run python studies/economics/wealth-ranking-choices/analysis.py --registry /path/to/data --output /path/to/new-results
poetry run python studies/economics/wealth-ranking-choices/figures.py --results /path/to/new-results/results.json --output /path/to/new-figures
poetry run pytest -q tests/test_wealth_ranking_choices.py
```

## Notes added after the first run

- The UBS debt table (page 18) covers 9 of the 19 members of S, so gross wealth
  is reported on those 9 only (`gross_on_covered`), as the design allowed.
- S has 19 members and S\* 16 (the OECD database has no Switzerland, Sweden or
  Malta).
- Denmark ranks 3rd on every UBS specification and 12th to 16th on every OECD
  one. Statistics Denmark notes that accrued pension wealth is a large part of
  Danish net wealth and that many international reports exclude it; the OECD
  Danish definition was not checked here, so this is a likely explanation, not a
  verified one.

## Results

`publication/results` and `publication/figures` hold the run on the registry
inputs pinned in `inputs.json`. The first run read the acquisition branch commit
`d88265c8dd15011d4bba234732017719a1bf9737`. After data pull request 422 merged,
`inputs.json` was repinned to the main merge commit
`603d01addfa950022dbfe0439c239a457197ae0f` and the analysis rerun: all eleven
input files have the same SHA-256 at both commits, and `results.json` and the
three rank tables are byte-identical to the first run. The figures are drawn
from `results.json`, so they are unchanged.
