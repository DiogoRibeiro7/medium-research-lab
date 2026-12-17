# Part 7: multi-state models, on moves between work, unemployment and inactivity

## Question

How do US adults move between employment, unemployment and being out of the
labour force from one month to the next? How well does a three-state Markov
chain fitted to those monthly moves predict where people are three months
later? What do a mover-stayer model, a mixture of Markov chains and the
duration of unemployment add? How do three-month US transitions compare with
the quarterly flows Eurostat publishes for the EU?

## Data

Two registry datasets, pinned in [inputs.json](inputs.json):

- `cps-linked-labour-flows-2026-12-16`: aggregate counts built in GitHub
  Actions from the Census Bureau's basic monthly Current Population Survey
  public-use files (US public domain), January 2024 to September 2026. October
  2025 was not collected. Adult civilians are linked across months by
  household identifiers and line number, and a link counts when sex matches
  and age moves by -1 to +2 years. The tables hold one-month links, three-month
  links (month in sample 1 to 4 and 5 to 8), complete four-month paths, stocks
  and linkage rates by month, month in sample, sex and age band. No row per
  person is stored.
- `eurostat-lfsi-long-q-2026-12-16`: Eurostat's labour market transitions,
  quarterly data (`lfsi_long_q`), dataset updated 10 December 2026: the nine
  quarter-on-quarter flows between the three states, ages 15 to 74.

States: employed (E), unemployed (U) and not in the labour force (N). Ages 16
to 74 for the CPS, so that the comparison with the EU's 15 to 74 is close.

## Design

- **Stocks.** Weighted shares by month (composite weight `PWCMPWGT`), and a
  check of selection by linkage: the unemployment rate of linked persons
  against all persons in the months in sample that can be linked.
- **Monthly Markov chain.** The 3 x 3 transition matrix pooled over all
  one-month links, weighted with the composite weight of the origin month,
  with the longitudinal weight and unweighted as checks, and Wilson intervals
  from the unweighted counts. Its stationary distribution and implied
  unemployment rate. The continuous-time generator as the matrix logarithm of
  the monthly matrix, with a check that it is a valid generator, and expected
  sojourn times.
- **Duration of unemployment.** Monthly transitions out of unemployment by
  the reported duration (under 5, 5-14, 15-26, 27-52 and 53 or more weeks).
- **Four-month paths.** For persons linked through all four months of a
  rotation block (unweighted): the observed three-month transitions against
  the monthly matrix of the same people cubed (Chapman-Kolmogorov); a
  likelihood ratio test of a first-order against a second-order chain; and
  three models fitted by maximum likelihood to the 81 possible paths: a
  Markov chain, a mover-stayer model (Blumen, Kogan and McCarthy; Goodman),
  and mixtures of two and of three Markov chains by the EM algorithm,
  compared by log-likelihood, AIC, BIC, their fit to the 81 cells and their
  three-month and second-order predictions.
- **United States against the EU.** CPS three-month links (origin months
  January 2024 to June 2026, weighted) against Eurostat's seasonally adjusted
  flows in thousands of persons summed over the quarter pairs ending 2024-Q2
  to 2026-Q3, for the EU-27, Germany, France, Italy, Spain, Poland, the
  Netherlands and Sweden. Transition shares, the unemployment rate implied by
  each quarterly matrix and the expected length of unemployment under a Markov
  chain. The US monthly matrix cubed is shown beside the three-month links.

## Results

`publication/results/results.json` holds every number, from the datasets at
registry commit `e7e9247` (main, merge of data pull request #460). Two runs give byte-identical
results.

- 32 files, 3,970,781 records. Ages 16 to 74: 65.1% employed, 2.9%
  unemployed, 32.0% out of the labour force; unemployment rate 4.21% pooled,
  3.54% to 4.75% by month (not seasonally adjusted). Linked persons have an
  unemployment rate of 4.17%, against 4.25% for all persons who could be
  linked.
- One-month links: 1,399,088 at ages 16 to 74. Monthly matrix (weighted):
  E stays 96.1%, to N 3.0%, to U 0.9%; U to E 25.3%, to N 24.3%, stays 50.4%;
  N to E 5.1%, to U 2.2%, stays 92.7%. The longitudinal weight changes no
  share by more than 0.2 points. Stationary unemployment rate 4.15%. The
  generator is valid. Expected monthly exit rate from unemployment 0.69,
  sojourn 1.4 months in continuous time and 2.0 months in discrete time.
- Unemployed less than 5 weeks: 35.7% employed a month later, 24.4% out of
  the labour force. 53 weeks or more: 10.4% and 29.3%.
- Four-month paths: 336,916 persons, all 81 paths present, 88.7% never
  moved. Of those unemployed at the start, 32.9% (31.9 to 33.9) are
  unemployed three months later; the monthly matrix cubed predicts 14.7%.
  Out of the labour force to employed: 6.5% observed, 12.7% predicted.
- Second order: unemployed this month, employed next month: 46.8% if
  employed last month, 19.6% if unemployed and 19.0% if out. Out this month
  and unemployed last month: 23.3% unemployed next month, against 1.1% for
  those already out. First-order against second-order chain: G2 = 31,759 on
  12 degrees of freedom.
- Models (log-likelihood, BIC): Markov chain -476,489 and 953,081;
  mover-stayer -460,854 and 921,849 (82.4% stayers); two chains -460,583 and
  921,382; three chains -458,913 and 918,158. Predicted share still
  unemployed after three months: 14.7%, 28.0%, 23.4% and 31.3%. No model
  reproduces the 81 cells (G2 from 37,361 to 2,208).
- Three months, unemployed to employed: United States 38.6% (monthly matrix
  cubed 45.3%), EU-27 23.3%, from 9.8% in Italy to 37.2% in the Netherlands.
  Employed to unemployed: 1.4% and 1.2%. Implied unemployment rates 4.00%
  (observed 4.14%) and 5.91% (6.00%). Expected unemployment under a Markov
  chain: 4.5 months and 6.3 months.

## Limitations

- Raw linked flows overstate movement between unemployment and being out of
  the labour force, because a person misclassified in one month appears to
  move. The reversals in the paths are partly that. The Bureau of Labor
  Statistics publishes flows adjusted to the stocks, and Eurostat calibrates
  its flows; the CPS counts here are not adjusted.
- Linking loses about 9% of persons over one month and 15% over three, and
  those lost are not a random subset.
- The path models use unweighted counts and assume persons are independent;
  persons in the same household are not.
- The EU and US figures differ in survey design, age range (15 against 16),
  seasonal adjustment and calibration. France and Spain carry Eurostat's flag
  for a differing definition.
