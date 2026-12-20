# Part 9: survival machine learning, on the SMART readings of Backblaze's hard drives

## Question

From what a hard drive's SMART counters, age and model say on a given day,
how well do survival models rank the drives that will fail within the next
year? Do random survival forests, gradient-boosted Cox trees and a neural Cox
model rank them better than Cox models and Backblaze's own rule of thumb, and
does an advantage measured on held-out drives of the same year survive a test
on the fleet a year later?

## Data

Two registry datasets, pinned in [inputs.json](inputs.json):

- `backblaze-smart-landmarks-2026-12-17`: every drive in Backblaze's data
  centres on 1 January 2024 and on 1 January 2025, with its model, capacity,
  data centre and the raw values of 27 SMART attributes, extracted in GitHub
  Actions from the two pinned Drive Stats zips that hold those days.
- `backblaze-drive-stats-lifetimes-2026-12-14`: one row per drive with its
  first day with `failure` = 1 and the last day it was seen (files for drives
  first seen 2013 to 2025).

## Design

- **Landmark cohorts.** Each landmark day starts a cohort of the hard drives
  running that day: capacity of at least 2 TB (smaller rows are solid-state
  boot drives), power-on hours reported, no failure flag on or before the
  landmark. Each drive is followed for 365 days. Failure is the event. A drive
  that leaves without the failure flag (retired or migrated) is censored at its
  last day, and a drive still running is censored at 365.
- **Training and testing.** All models are fitted on four fifths of the 2024
  cohort, drawn at random. The other fifth is held out for early stopping and
  as the within-year validation. The 2025 cohort is the test, untouched until
  every setting was fixed on the 2024 data.
- **Features.** Age (SMART 9 in years), capacity, temperature (SMART 194), the
  logarithm of 1 plus 20 SMART counters (blank counted as 0), indicators for
  the 23 drive models with at least 1,000 drives in the training cohort (the
  largest model is the reference and the rest are pooled as "other"), and
  data centre indicators. 52 features.
- **Models, all written with numpy and scipy.**
  - Backblaze's rule: any of SMART 5, 187, 188, 197 or 198 above zero, and
    the count of those five that are above zero.
  - Cox models (Breslow ties, light ridge penalty, L-BFGS) on age and model,
    on age, model and the five attributes, and on all features.
  - Gradient-boosted Cox trees: Newton steps on the partial likelihood with
    histogram regression trees of depth 3 (64 bins), learning rate 0.1,
    stopped on the held-out partial likelihood. Also fitted on age, model and
    the five attributes only.
  - Random survival forest: 100 trees, each on 60,000 drives drawn without
    replacement, 7 candidate features per split, splits chosen by observed
    minus expected failures (the log-rank numerator, computed as the sum of
    Nelson-Aalen martingale residuals in a child node) standardised by the
    expected failures, depth up to 14, at least 3 failures per child. The
    risk score is the forest's cumulative hazard at the horizon.
  - Neural Cox model: a network with layers of 32 and 16 rectified units on
    the standardised features, trained on the full-batch partial likelihood
    with Adam, weight decay 1e-4 and early stopping. Two more seeds are
    reported.
- **Evaluation.** Harrell's concordance on the held-out 2024 drives and on the
  2025 cohort (pairs where one drive fails strictly before the other's time),
  also split into 2025 drives that were in the 2024 cohort and new ones. A
  paired bootstrap of the 2025 drives (100 resamples) for the spread of each
  concordance and of its difference from the Cox model on all features. The
  share of 2025 failures among the drives each model ranks riskiest.
  Permutation importance on the 2025 drives for the boosted trees and the
  neural model. Failures with none of the five attributes above zero
  ("silent") and how many of them reach the top 5% of each ranking.
- The settings (boosting depth 3 against 4, forest depth 14 against 10, the
  network's learning rate 0.003 against 0.001) were chosen on the held-out
  2024 partial likelihood or concordance.

## Results

`publication/results/results.json` holds every number, from the datasets at
registry commit `f5b24ad` (main, merge of data pull request #465). Two runs give byte-identical
results.

- Cohorts: 270,178 drives and 4,203 failures within a year (2024), 300,782
  and 3,991 (2025). 81.5% of the 2025 drives were in the 2024 cohort.
- Backblaze's rule flags 6.6% (2024) and 7.1% (2025) of drives. Their failure
  rate within a year is 10.4% and 9.3%, against 0.93% and 0.72% for the
  others. The flagged drives hold 44.0% and 49.8% of the failures, so about
  half of the failures are silent on the landmark day.
- Concordance, held-out 2024 then 2025: rule 0.702 and 0.716, count of the
  five 0.707 and 0.723, Cox on age and model 0.709 and 0.685, Cox on age,
  model and the five 0.773 and 0.770, Cox on all features 0.783 and 0.768,
  boosted trees 0.801 and 0.751, random survival forest 0.800 and 0.758,
  neural Cox model 0.804 and 0.794, boosted trees on age, model and the five
  0.790 and 0.697. Bootstrap standard deviations about 0.004 to 0.005.
- The neural model's two other seeds: 0.808 and 0.800 on the held-out 2024
  drives, 0.800 and 0.785 in 2025.
- Share of 2025 failures among the riskiest 1% of drives: neural 24.3%, Cox
  on all features 22.6%, count of the five 19.8%, boosted trees 19.8%, forest
  20.3%, Cox on age and model 2.8%. Among the riskiest 5%: 47.0%, 36.7%,
  42.9%, 39.2%, 40.3% and 14.7%.
- Silent failures in 2025: 2,004 of 3,991. Among the riskiest 5% of drives,
  each model holds 79 (Cox, all features) to 149 (boosted trees) of them.
- Permutation importance (fall in 2025 concordance): neural model, SMART 5
  0.033, age 0.029, drive model 0.028, SMART 197 0.022. Boosted trees, SMART 5
  0.061, drive model 0.025, SMART 4 0.021, age 0.020.

## Limitations

The outcome is Backblaze's failure flag. Backblaze counts a drive removed
because SMART statistics or file system checks signalled trouble (a
proactive failure) as a failure, so part of the outcome is defined by the
same counters the models use. Drives retired or migrated within the
year are censored, and retirement is not independent of age and model. Raw
SMART values are vendor-specific. Boot drives are not marked in the files,
and the capacity filter removes the solid-state ones but may keep a few hard
disk boot drives. Each model was fitted once on one split with
one seed, apart from the network's two extra seeds. The test is one year
ahead, on one fleet. Concordance measures ranking only: calibration and the
choice of metric are the subject of Part 10.
