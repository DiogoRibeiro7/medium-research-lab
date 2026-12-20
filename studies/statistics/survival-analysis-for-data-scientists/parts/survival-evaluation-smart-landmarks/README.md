# Part 10: evaluating survival predictions, on the Part 9 models and Backblaze's hard drives

## Question

When the survival models of Part 9 are asked for a whole survival curve per
hard drive rather than a ranking, how good are those curves a year and a
half ahead? Do concordance (Harrell's and Uno's), the time-dependent AUC, the
Brier score and its integral, calibration and net benefit agree on which model
is best, on held-out drives of the year the models were fitted on and on the
fleet a year later?

## Data

The two registry datasets of Part 9, pinned in [inputs.json](inputs.json) at
the same registry commit:

- `backblaze-smart-landmarks-2026-12-17`: every drive on 1 January 2024 and
  1 January 2025 with its model, capacity, data centre and 27 raw SMART
  attributes.
- `backblaze-drive-stats-lifetimes-2026-12-14`: one row per drive with its
  first day with `failure` = 1 and the last day it was seen. The files run to
  30 June 2026, which is day 545 after 1 January 2025.

No new data.

## Design

- **Cohorts.** Part 9's landmark cohorts, followed for 545 days instead of
  365 (the `horizon` argument added to Part 9's `build_cohort`, whose default
  leaves Part 9 unchanged). Every drive is followed to day 545 unless it
  fails or leaves, so the outcome at day 540 is known for every drive still
  running. Evaluation stops at day 540.
- **Models.** The Part 9 code, imported from
  [../survival-ml-smart-landmarks/analysis.py](../survival-ml-smart-landmarks/analysis.py),
  with the same features, the same split of the 2024 cohort (four fifths to
  fit, one fifth held out) and the same settings, refitted on the longer
  follow-up. Each model now predicts a survival curve on days 0 to 540:
  - Kaplan-Meier with no features (the reference for the Brier score).
  - Kaplan-Meier by warning count: one Kaplan-Meier curve for each number
    (0 to 5) of the attributes SMART 5, 187, 188, 197 and 198 above zero,
    fitted on the training drives. It is Backblaze's rule of thumb turned
    into a survival curve.
  - Cox models on age and model, on age, model and the five, and on all 52
    features, and the gradient-boosted Cox trees and the neural Cox model of
    Part 9: their risk scores times a Breslow baseline cumulative hazard
    fitted on the training drives.
  - Random survival forest: Part 9's forest (same random draws) keeping the
    training drives of each leaf. A drive's curve is the average of the
    Nelson-Aalen cumulative hazards of the leaves it falls in.
- **Metrics,** on the held-out 2024 drives and on the 2025 cohort, with the
  censoring distribution estimated by the reverse Kaplan-Meier of each
  evaluation set:
  - Harrell's concordance, and Uno's concordance to days 365 and 540
    (inverse probability of censoring weights).
  - Cumulative/dynamic time-dependent AUC at days 90, 180, 365 and 540 and
    on a 15-day grid.
  - Brier score at those days with inverse probability of censoring weights
    (Graf et al. 1999), the integrated Brier score to day 540 on the grid,
    and the index of prediction accuracy (IPA): 1 minus the Brier score over
    that of the Kaplan-Meier curve with no features.
  - Calibration at day 365: predicted against Kaplan-Meier observed risk in
    tenths of predicted risk, observed over expected failures, and a
    calibration slope (Cox regression, truncated at 365, on the complementary
    log-log of the predicted risk).
  - Net benefit at day 365 (Vickers et al. 2008) of replacing every drive
    whose predicted risk is at least a threshold, from 0.5% to 30%, with
    Kaplan-Meier risks among the replaced drives, against replacing every
    drive.
  - A paired bootstrap of the 2025 drives (200 resamples) for the IPA and
    its difference from the Cox model on all features. The censoring
    distribution and the reference curve are kept fixed across resamples.
  - A diagnostic rescaling: each model's cumulative hazards on the 2025
    drives multiplied by the factor that makes the mean predicted risk at
    day 365 equal the observed one. It uses the 2025 outcome and is not a
    usable model.

## Results

`publication/results/results.json` holds every number, from the datasets at
registry commit `f5b24ad`. Two runs give byte-identical results.

- Cohorts over 545 days: 270,178 drives, 6,090 failures and 24,505 censored
  before day 545 (2024), 300,782, 6,231 and 9,434 (2025). Fit, held-out and
  test sets: 216,421 drives (4,885 failures), 53,757 (1,205) and 300,782
  (6,231). The boosted trees kept 218 rounds of 258 and the network epoch 168
  of 208.
- Observed risk of failure (Kaplan-Meier) at days 90, 180, 365 and 540:
  0.34%, 0.77%, 1.60% and 2.35% on the held-out 2024 drives, 0.35%, 0.68%,
  1.34% and 2.09% on the 2025 drives. Probability of remaining uncensored at
  day 540: 0.91 (held-out 2024) and 0.97 (2025).
- Held-out 2024: the neural Cox model is best on every concordance, AUC and
  IPA (Uno's concordance to day 540 0.795, AUC at 365 0.806, integrated IPA
  0.118).
  Observed over expected failures at 365 lie between 0.93 and 0.98 for every
  model.
- 2025, Uno's concordance to day 540 and integrated IPA: warning-count
  Kaplan-Meier 0.702 and 0.075, Cox on age and model 0.686 and -0.001, Cox on
  age, model and the five 0.757 and 0.061, Cox on all features 0.766 and
  0.053, boosted trees 0.748 and 0.059, forest 0.750 and 0.067, neural 0.795
  and 0.060. Harrell's and Uno's concordance differ by less than 0.0002 for
  every model in 2025, and by up to 0.0023 on the held-out 2024 drives.
- 2025 AUC at day 365: neural 0.812, Cox on all features 0.776, Cox on age,
  model and the five 0.775, boosted trees 0.760, forest 0.756, warning count
  0.723. The AUC of every model falls with the horizon (neural 0.862 at 90
  days, 0.797 at 540).
- 2025 calibration at day 365, observed over expected failures and slope:
  no features 0.82, warning count 0.76 and 1.03, Cox on age and model 0.66
  and 0.85, Cox on age, model and the five 0.63 and 0.93, Cox on all
  features 0.57 and 0.92, boosted trees 0.70 and 0.98, forest 0.67 and 1.20,
  neural 0.58 and 0.93.
- Bootstrap, 2025 integrated IPA minus that of the Cox model on all features
  (95% interval): warning count +0.014 to +0.030, forest +0.005 to +0.024,
  Cox on age, model and the five +0.006 to +0.009, neural -0.0004 to +0.017,
  boosted trees -0.002 to +0.015.
- Rescaled to the 2025 failure rate, integrated IPA (hazard factor): neural
  0.105 (0.53), Cox on all features 0.078 (0.54), warning count 0.077 (0.75),
  Cox on age, model and the five 0.077 (0.60), boosted trees 0.068 (0.68),
  forest 0.063 (0.67), Cox on age and model 0.007 (0.65), no features 0.000
  (0.82).
- 2025 net benefit at day 365 per 1,000 drives, thresholds 1%, 2%, 5% and
  10%: neural 6.7, 4.7, 3.3 and 2.8, warning count 6.0, 5.3, 3.2 and 2.6, Cox
  on all features 5.6, 3.3, 1.6 and 2.1, boosted trees 5.5, 3.5, 3.1 and 2.2,
  forest 5.1, 2.7, 3.3 and 2.2. Replacing every drive: 3.4 at 1% and
  negative from 1.5%. At 5% the warning-count curves replace the 7.1% of
  drives with at least one warning.

## Figures

Each figure is drawn for Medium (PNG with title) and for print (PDF, 117 mm
wide, no title) by [figures.py](figures.py) from the results file only:

- `ranking-against-accuracy`: Uno's concordance against IPA, held-out 2024
  and 2025.
- `time-dependent-auc`: AUC on the 15-day grid, 2025.
- `calibration-at-365-days`: calibration in tenths, held-out 2024 and 2025.
- `accuracy-before-and-after-rescaling`: 2025 IPA as predicted and rescaled.
- `net-benefit-at-365-days`: net benefit curves, 2025.

## Limitations

Everything in the Part 9 limitations applies: the outcome is Backblaze's
failure flag, which includes drives removed proactively on SMART evidence,
retirement is not independent of age and model, raw SMART values are
vendor-specific, and each model was fitted once on one split with one seed.
The inverse probability of censoring weights use a censoring distribution
without covariates, so they are right only if retirement does not depend on
the features, which it does to some degree. The 2025 test is one year
ahead, on one fleet, and the fall in the failure rate between the two years
is one shift. Its cause is not identified here. The net benefit
calculation treats the threshold as the exchange rate between a missed
failure and a needless replacement, and says nothing about the actual cost of
either at Backblaze. The rescaling uses the outcome it is scored on.
