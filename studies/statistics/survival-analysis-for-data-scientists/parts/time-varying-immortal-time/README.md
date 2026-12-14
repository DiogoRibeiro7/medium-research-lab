# Part 4: a time-varying covariate and immortal-time bias on Cross Validated

## Question

Do Cross Validated answerers whose answers get accepted keep answering for
longer? How much of the apparent answer comes from classifying users once by
something that happens during follow-up, and what do a time-varying covariate
and landmark analyses say instead?

## Data

The Cross Validated site (stats.stackexchange.com) of the Stack Exchange data
dump, from the community re-upload of the 2025-12-31 release on the Internet
Archive (CC BY-SA). The registry dataset
`stackexchange-cross-validated-answerers-2026-12-14`, pinned in
[inputs.json](inputs.json), keeps only aggregate counts. User-level records
are personal data and are not stored. The registry builds the counts in
GitHub Actions from the pinned 632 MB archive (Posts.xml and Votes.xml) and
checks them byte for byte on every change.

- Answerer: a user with at least one answer. Time zero is the day of the
  first answer (day 1). Follow-up ends on 2024-12-31, a year before the dump.
- Stopped answering: the day of the last answer, when it is on or before
  2024-12-31, so that at least a year without an answer follows. Otherwise
  censored on 2024-12-31.
- Accepted: an answer accepted by its asker, when the asker is someone else.

## Design

- **Naive.** Each answerer classified once, by whether any answer was accepted
  by 2024-12-31. Kaplan-Meier by group, Cox with one indicator, pooled and
  stratified by the year of the first answer.
- **Time-varying.** Acceptance counted from the day after the first acceptance.
  Simon-Makuch product-limit curves and the Cox model with a time-varying
  indicator, pooled and stratified.
- **Landmarks.** Answerers still answering at 7, 30, 90 and 365 days,
  classified by acceptance up to the landmark, followed for five years.
- **By cohort.** Naive and time-varying Cox for each year of first answer,
  2010 to 2023.
- **Simulation.** 40 synthetic sites of 20,000 answerers in which acceptance
  has no effect. Two in three answer once. The others answer at a rate of one
  answer every 20 days until they stop at a Weibull time (shape 0.6, scale 300
  days). Each answer is accepted with probability 0.25 after an exponential
  delay with a mean of 4 days, whether or not its author has stopped. Seed 2026.
- **Estimation.** Breslow partial likelihood for one binary covariate, computed
  from the daily risk sets, which are its sufficient statistics.
- **Figures.** Four, each for Medium (PNG) and print (PDF, 117 mm): curves both
  ways, hazard ratios by method, hazard ratios by cohort, the simulation.

## Results

`publication/results/results.json` holds every number, from the dataset at
registry commit `cec17d7` (main, merge of data pull request #447). Two runs give byte-identical
results.

- 28,536 answerers with a first answer from 2009 to 2024, 215,297 answers,
  28,110 stopped by 2024-12-31, 18,440 answered once.
- 7,543 had an answer accepted by 2024-12-31: 4,276 before their last answer
  and 3,267 on or after it. 971,477 of the 5,099,889 days the naive analysis
  counts as accepted (19.0%) came before the first acceptance.
- Naive hazard ratio of stopping, ever against never accepted: 0.50 (0.49 to
  0.51), stratified 0.53. Still answering after a year: 40.4% against 8.5%.
- Time-varying: 0.94 (0.90 to 0.98), stratified 1.00 (0.96 to 1.05).
- Landmarks: 1.02 at 7 days, 0.90 at 30, 0.86 at 90, 0.79 at 365, leaving out
  20,219, 21,174, 22,031 and 23,740 answerers who stopped before them.
- By cohort, immortal days are 8.8% of the naive accepted days in 2010 and 21%
  to 28% from 2016, and the share of accepted answerers first accepted on or
  after their last answer rises from 16% (2010) to about half from 2018.
- By cohort, naive 0.28 to 0.68, time-varying 0.58 (2010) to 1.24 (2019).
- Simulation with no effect: naive 0.338 on average (0.329 to 0.345),
  time-varying 0.997 (0.915 to 1.107).

## Reproducing

    python studies/statistics/survival-analysis-for-data-scientists/parts/time-varying-immortal-time/analysis.py \
      --registry /path/to/data --output /tmp/part4
    PYTHONPATH=src python studies/statistics/survival-analysis-for-data-scientists/parts/time-varying-immortal-time/figures.py \
      --results /tmp/part4/results.json --output /tmp/part4-figures

The tests in `tests/test_survival_immortal_time.py` use synthetic data only.
