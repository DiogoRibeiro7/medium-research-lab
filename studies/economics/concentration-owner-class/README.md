# Market concentration and the owners of their own work

Status: active. Design recorded before the business statistics were acquired.
One article that tests a conjecture of the author's. The conjecture is stated
as a conjecture, and the conclusion is drawn from what the tests show. The
analysis runs under the experiment runner on the published eu-business-size-owners
platform tables, see [the part README](parts/concentration-panel/README.md).

Notes added after acquisition and the first run, labelled as such in the
outputs:

- Eurostat flags a break in series in 2018 for most member states' business
  statistics, mainly the move to the enterprise as statistical unit. The
  large-firm share jumps from 2017 to 2018 where the flag is set. Three checks
  were added: the 2017-to-2018 jump in flagged and unflagged cells, every
  fixed-effects specification on 2008 to 2017, and long differences and the
  instrument on 2008-2009 to 2016-2017.
- A regression with employment in the cell as a control, to show what the
  accounting link between large-firm jobs and owners does to the estimate.
- Retail alone, because the conjecture names it: the retail division (G47)
  for small enterprises and the trade section for owners, with country and
  year effects.
- The banking correlation without Greece and Cyprus, the two points that
  drive it.

## Starting point

The author's conjecture: competition policy that judges mergers by consumer
prices let a few large firms take over industries such as retail and banking,
and that concentration destroyed the middle class that lived from small
businesses. Here the middle class means the people who own the means of their
own work (a shop, a practice, a workshop), as distinct from workers who sell
their labour for a wage and from the rich who live from accumulated capital.

Before this design the author looked at EU totals from the national accounts
and the Labour Force Survey (self-employment outside agriculture, household
mixed income). Those totals motivated the question. They are not inputs to
the tests below and no test result was seen before this design was written.

## Question

Between 2008 and 2019, did the number of people who own their own work fall
more in the EU country-industry cells where firms with 250 or more persons
employed took a larger share of employment?

The policy half of the conjecture (that competition policy caused the
concentration) is not tested. Nothing in these data isolates variation in
concentration that comes from merger decisions. The study tests the half that
data can reach: whether owners declined where large firms gained.

## Estimand

The within-cell slope: the change in owner density (owners per 1,000 people
aged 15 to 64) associated with a one percentage point rise in the large-firm
share of employment, in the same country and industry, net of national shocks
and, in the stricter specifications, of EU-wide industry trends.

## Grain, population and period

- Cells: the 27 current member states × NACE Rev. 2 sections B, C, D, E, F,
  G, H, I, J, L, M and N (the business economy covered by structural business
  statistics by size class; K, finance and insurance, has no size-class
  table).
- Main window: 2008 to 2019. 2008 is the first year of NACE Rev. 2 in the
  Labour Force Survey tables. 2020 is left out (pandemic, and the last year of
  the old business statistics).
- Replication window: 2021 to the latest year, on the statistics compiled
  under the European business statistics regulation, which break with the
  earlier series.
- Robustness grain: NACE 2-digit divisions, for the outcomes the business
  statistics carry at that level.

## Planned data (Eurostat dissemination API and ECB data portal)

- Structural business statistics by employment size class, 2008 to 2020:
  `sbs_sc_ind_r2` (B to E), `sbs_sc_con_r2` (F), `sbs_sc_dt_r2` (G),
  `sbs_sc_1b_se_r2` (H to N and S95). Indicators: enterprises (V11110),
  persons employed (V16110), turnover (V12110). Size classes: total, 0 to 9
  (or 0 to 1 plus 2 to 9), 10 to 19, 20 to 49, 50 to 249, 250 or more.
- Structural business statistics from 2021: `sbs_sc_ovw` with ENT_NR, EMP_NR
  and turnover.
- Labour Force Survey: `lfsa_esgan2` (self-employed with and without
  employees, by section) and `lfsa_egan2` (employment by section), ages 15
  and over, thousands.
- Population aged 15 to 64 on 1 January: `demo_pjanbroad`.
- Banking (descriptive only): ECB structural financial indicators (`SSI`):
  share of the five largest credit institutions in total assets (CR5) and the
  Herfindahl index of total assets, by member state.

Each file is to be kept byte for byte in the data registry with its SHA-256
and read from the pinned snapshot.

## Variables

Concentration, by cell and year:

- `large_share`: persons employed in enterprises with 250 or more persons
  employed, divided by all persons employed in the section (percent).
- `large_turnover_share`: the same for turnover (secondary).

Owners, by cell and year:

- `owners_density`: self-employed (LFS) per 1,000 people aged 15 to 64.
  Primary outcome.
- `employers_density` and `solo_density`: self-employed with and without
  employees, per 1,000.
- `owners_share`: self-employed as a percent of employment in the section.
  Reported to show the denominator problem: when large firms add employees,
  the share of owners falls even if no owner closed.
- `micro_density`: enterprises with 0 to 9 persons employed per 1,000 people
  aged 15 to 64 (business statistics). A count of small owners from a second
  source.

## Design, in order

1. Description: EU totals and the distribution of cell changes, 2008 to 2019.
2. Two-way fixed effects: cell and year effects.
3. Stricter fixed effects: cell, country × year and section × year effects.
   The identifying variation is then a country's deviation from the EU trend
   of the same industry.
4. Long differences: change from 2008–2009 to 2018–2019 averages, with
   country and section effects.
5. Leave-one-out shift-share instrument: the change in `large_share` in the
   same section in the other member states. It isolates EU-wide industry
   forces (retail chains, platforms, scale technology). Its exclusion
   restriction (those forces reach owners only through concentration) is
   doubtful and is discussed as such.
6. Timing: leads of `large_share` as placebos (future concentration should
   not predict past owner changes) and distributed lags.
7. Denominator: the same specifications with `owners_share` and
   `micro_density` as outcomes.
8. Replication on 2021 onward, without splicing across the break.
9. Division-level robustness for `micro_density`.
10. Banking, descriptive: CR5 and Herfindahl index by member state.

## Inference

Standard errors clustered by member state (27 clusters), with wild cluster
bootstrap p-values (Webb weights, 9,999 replications, fixed seed) because the
number of clusters is small. Coefficients are reported with 95% intervals.

## Breaks, gaps and flags

- Large-firm cells are often confidential (`c`) in small member states. They
  stay missing. Coverage is reported per specification.
- LFS cells flagged as of low reliability (`u`) are kept in the main run and
  dropped in a robustness run.
- No series is spliced across the 2021 breaks in the LFS and the business
  statistics.

## Competing explanations

- Technology and platforms that remove small owners directly, whether or not
  large firms grow.
- Ageing of owners without successors.
- Tax and social security rules that push sole traders into incorporation or
  into employment (the LFS still counts incorporated owners as self-employed).
- Reverse direction: when owners exit, their sales and staff pass to the
  remaining firms, so large-firm shares rise because owners left.
- Composition: industries where large firms grow are also the ones where
  employment grows, which lowers owner shares without fewer owners.

## What would count against the conjecture

A slope near zero or positive with a tight interval, leads as large as lags,
or a slope that disappears when the outcome is a count rather than a share.

## Claims and limits

Descriptive and associational. No estimate is read as the effect of
competition policy. The instrument does not identify a causal effect unless
its exclusion restriction holds, which the study argues it probably does not.
