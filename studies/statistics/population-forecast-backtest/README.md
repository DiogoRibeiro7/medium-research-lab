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
