# Geometric Brownian motion against the UN projections of European population

Status: active. Design recorded on 16 December 2026, before the old revisions
were downloaded and before any score was computed. Seen before this design: a
published map of the UN 2024 medium variant for Europe (change from 2025 to
2100 by country, one number each, no interval), and the 2002 Revision's printed
figures for six countries, Portugal among them (10,016 thousand in 2000, 9,834
in 2025, 9,027 in 2050). No error, ranking or coverage had been computed.

## Starting point

The author's conjecture, 16 December 2026: nobody can forecast 75 years of
population. A Brownian simulation has many paths and at every step the
trajectory can turn. Population at a date reflects the economic situation of
that date, and the economy can shift, as it did after the Second World War.
Portugal is the worked example.

## Questions

1. From the origin of each UN revision, using only the history printed in that
   revision, do simple time series models beat the UN medium variant, and how
   does the error grow with the horizon?
2. Do the 80 per cent intervals cover what happened 80 per cent of the time?
3. Over 75 years, would a Brownian model fitted up to 1938 or 1947 have covered
   the population observed 75 years later?
4. For Portugal: how wide is the set of paths to 2100, and how closely has net
   migration followed the country's relative economic position?

## Data

- UN World Population Prospects revisions 1992, 1994, 1996, 1998, 2000, 2002
  (archive files), 2010, 2012, 2015, 2017, 2019 (R package tables), 2024. The
  2004, 2006 and 2008 archives are above the registry's review size and are left
  out for that reason only.
- Maddison Project Database 2023, population and GDP per head.
- Eurostat population of Portugal, for the most recent years.

## Countries

UN region Europe, sovereign, at least 100 thousand inhabitants, with the same
borders from 1992 to 2024: 37 countries. Serbia, Montenegro and Kosovo are left
out because their statistical borders changed. A revision contributes the
countries it lists separately. A balanced panel (countries in all eleven
revisions) is a sensitivity check.

## Backtest design

**Origin.** The largest multiple of five not later than the revision year: 1990
(1992, 1994), 1995 (1996, 1998), 2000 (2000, 2002), 2010 (2010, 2012), 2015
(2015, 2017, 2019). Targets are the multiples of five after the origin up to
2020, so horizons run from 5 to 30 years. The UN has up to four years of
information after the origin; that favours the UN and is stated.

**Information.** Each model sees the five-yearly population from 1950 to the
origin as printed in the same revision, not as known today. Five-yearly because
the annual figures of the old revisions are interpolated, which would make
growth look smoother than it was.

**Models**, on the log of population, *g* the growth over five years:

- No change: the last value, forever.
- Geometric Brownian motion (GBM): constant drift, the mean of *g* from 1950 to
  the origin, independent normal shocks. Predictive variance at *h* steps with
  *n* growth rates: *s*² (*h* + *h*²/*n*), Student t with *n* − 1 degrees.
- Last growth: the last *g* repeated (a random walk in growth). Variance
  *q*² *h*(*h*+1)(2*h*+1)/6 with *q*² the mean squared change of *g*, Student t
  with *n* − 1 degrees.
- Damped growth: *g* shrinks by a factor each step, the factor estimated by
  pooled least squares of *g* on its previous value over all countries up to the
  origin.

**Truth.** WPP 2024 estimates.

**Primary score.** Absolute error in the log change since the origin, forecast
minus observed, which removes later revisions of the starting population.
Secondary: absolute error of the level; signed error; share of countries whose
direction of change was right. Summaries: mean and median by horizon, ratio of
mean absolute error to the UN's and to no change on the same cases, share of
cases in which a model beats the UN. Intervals for the ratios come from a
bootstrap over countries, which ignores shocks common to all countries, so they
are a lower bound on the uncertainty.

**Coverage.** Share of cases inside the central 80 per cent interval, on the
change since the origin, by horizon. The UN intervals exist from the 2012
Revision, so only 5 and 10 years can be checked.

## The 75-year test

Maddison population, annual where it is annual. Origins 1938 and 1947, targets
2013 and 2022. GBM on annual log growth from the first year of continuous annual
data (1870 at the earliest) to the origin. Scores: error of the level at 75
years, coverage of the 80 and 95 per cent intervals, direction.

## Portugal to 2100

From 2023, annual WPP 2024 estimates 1950 to 2023: GBM; a block bootstrap of the
observed growth rates (five-year blocks, which keeps the persistence the GBM
throws away); a random walk in growth. 100,000 paths each, fixed seed. Compared
with the UN medium variant and its 80 and 95 per cent intervals.

Net migration per thousand inhabitants against GDP per head relative to the mean
of twelve Western European countries, 1950 to 2022, for Portugal; and a panel
over five-year periods with country and period effects. Descriptive, not causal:
migration and income affect each other and both respond to policy.

## Limitations recorded in advance

- Eleven revisions share five origins, and all countries share the same decades.
  The effective number of independent tests is small.
- The 2020 target includes the first year of the pandemic.
- WPP 2024 estimates for 1990 to 2020 are themselves estimates.
- Seventy-five years can be tested only twice, on overlapping periods, with
  countries whose borders are adjusted to today's by the Maddison authors.

## Added after the first run

The first run answered the design as written. These checks were added after its
results were seen, and are named `added_after_design_*` in `results.json`:

- The 75-year test with five-year steps and with a random walk in growth, and
  every origin from 1870 to 1947 fitted from 1820.
- UN interval coverage on levels and at 95 per cent, with interval widths.
- The main scores without Moldova and Bosnia and Herzegovina.
- Portugal from 2020 to 2100 with the two models as backtested (five-year steps).
- Portugal's official series (Eurostat, 1 January): the years in which growth
  changed sign and the net migration it implies.
- The UN's 2025 to 2100 changes against Eurostat's April 2026 projection,
  transcribed from Euronews in `eurostat-2026-projections.json`.
- Net migration to the EU in the UN medium variant, 26 member states without Cyprus,
  2025 to 2099: 37.5 million. Eurostat's Statistics Explained page gives 103.7 million
  for the 27 members from 2025 to 2100 in its baseline.

A precision on the first paragraph of this file: the R package tables of the 2010
to 2019 Revisions were already on disk when the design was written. Only their
layout (file names, headers, first rows) had been looked at. The archive files of
the 1992 to 2002 Revisions were requested before and opened after the design was
committed. No score of any kind existed at that point.

## Results

`publication/results/results.json` and `publication/figures`, from the registry
files pinned in `inputs.json`. Errors are 100 times log points, on the change
since the origin.

- 1,309 cases, 37 countries. Mean absolute error: UN 5.98, damped growth 6.79,
  last growth 6.97, no change 7.88, GBM 10.05. Median: UN 3.44, last growth 3.05.
  The last growth rate beats the UN in 50 per cent of cases, GBM in 32.
- Ratio of the last-growth error to the UN error: 1.16 over all cases, 95 per cent
  bootstrap interval 0.97 to 1.39. Separable from 1 at 5, 10 and 30 years, not at
  15, 20 and 25.
- Coverage of 80 per cent intervals: last growth 75, no change 66, damped 65,
  GBM 47, UN 24 (148 cases, 5 and 10 years).
- 75 years: GBM on annual growth covers 2 of 16 countries from 1938 and 2 of 16
  from 1947. A random walk in growth covers 15 and 16, with a median ratio of
  upper to lower limit of 16 and 71.
- Portugal in 2100, 80 per cent interval: GBM 12.1 to 14.2 million, random walk in
  growth (five-year steps) 2.1 to 50.1 million, UN 6.8 to 11.0 million.
- The UN's 80 per cent interval for the change from 2025 to 2100 contains both
  signs for 24 of 40 countries.
- Net migration on relative income, five-year panel with country and period
  effects: within R-squared 0.19 (16 Western countries, 1955 to 2019) and 0.06 (37
  countries, 1990 to 2019).

## Notes on the data

- WPP 2024 spreads Portugal's 1974 to 1976 return migration over the whole 1970s, so its
  annual migration series is not used for the account of Portugal. The migration
  implied by the official population is used instead.
- Statistics Portugal moved to an administrative count in June 2026 and revised 2021
  to 2024 with it. The step from 1 January 2021 to 1 January 2022 is not like for like.
- Moldova has the largest error for the UN. Its 2020 population is 4.03 million in the
  2019 Revision and 3.07 million in the 2024 Revision, so most of that error is a
  later revision of the past, not a wrong view of the future.
- Maddison population before 1938 is interpolated between censuses in several
  countries, which makes annual growth smoother than it was and the annual GBM
  interval narrower.
- Germany's 1938 population refers to the territory of that date.

## Files

- `models.py`: the four time series models and the Student t distribution.
- `analysis.py`: the backtest, the 75-year test, Portugal and the panel.
- `figures.py`: the publication figures, from `results.json` only.
- `inputs.json`: registry commit, paths and digests.
- `eurostat-2026-projections.json`: the transcription, with its source.

## Running

```bash
poetry install --extras figures
poetry run python studies/statistics/population-forecast-backtest/analysis.py --registry /path/to/data --output /path/to/new-results
poetry run python studies/statistics/population-forecast-backtest/figures.py --results /path/to/new-results/results.json --output /path/to/new-figures
poetry run pytest -q tests/test_population_forecast_backtest.py
```
