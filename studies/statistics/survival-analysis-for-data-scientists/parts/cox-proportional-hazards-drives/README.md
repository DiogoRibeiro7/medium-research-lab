# Part 3: the Cox model and checking proportional hazards on 12 TB drives

## Question

Among six 12 TB hard-drive models in Backblaze's data centres, how does the
failure hazard depend on the model and on the drive's age, what does the
single hazard ratio of a Cox proportional hazards model say about that, and
where does the proportional hazards assumption fail?

## Data

Backblaze Drive Stats (free to use with attribution to Backblaze, the data
may not be sold), read from the registry dataset
`backblaze-drive-stats-lifetimes-2026-12-14` pinned in [inputs.json](inputs.json):
one row per drive from 744.5 million daily rows, April 2013 to June 2026. The
registry builds it in GitHub Actions from the 45 Backblaze zips (about 35 GB),
pinned by SHA-256, and checks it byte for byte on every change. This part
reads the 14 per-drive files and keeps the six 12 TB models with the most
drives: HGST HUH721212ALN604, HUH721212ALE604 and HUH721212ALE600, and
Seagate ST12000NM0007, ST12000NM0008 and ST12000NM001G.

## Design

- **Clock.** Power-on age: SMART 9 hours at the first and last observation
  that reported them, moved to the first day seen and to the exit day at one
  day per day. A drive switched off for a while ages less than the calendar
  (1,719 drives, kept). Drives whose power-on hours grow faster than the
  calendar by more than 30 days are dropped (4), as are drives without power-on
  hours (12) and drives whose exit does not come after entry (52).
- **Entry.** Delayed entry at the power-on age on the first day seen
  (Part 2): at risk at age *t* when entry < *t* ≤ exit.
- **Event.** The first day with `failure` = 1. Drives that leave without it
  (retired or migrated) and drives still running on 30 June 2026 are censored.
- **Estimators.** Kaplan-Meier with delayed entry by model. Cox proportional
  hazards with one indicator per model against the HGST HUH721212ALN604, the
  model observed over the whole age range, fitted by Newton-Raphson on the
  Breslow partial likelihood. Same model stratified by the year first seen.
- **Checks of proportional hazards.** Log-minus-log survival curves. Scaled
  Schoenfeld residuals: the classic Grambsch-Therneau test against log age,
  and their mean by age band. A Cox model whose log hazard ratios change
  linearly with log age (likelihood-ratio test against proportional hazards,
  5 degrees of freedom). Cox models fitted within age bands (0-1, ..., 5-6,
  6 and over), keeping in each band the models with at least 5 failures there.
  The proportional hazards model with follow-up stopped at 1 to 7 years.
- **Summary without the assumption.** Restricted mean failure-free time up to
  five years from the Kaplan-Meier curves, with Klein-Moeschberger variances.
- **Figures.** Five, each for Medium (PNG) and print (PDF, 117 mm): survival
  by model, failures per 1,000 drive-years by age band, log-minus-log curves,
  hazard ratios by age band, hazard ratios by follow-up length.

## Results

`publication/results/results.json` holds every number, from the dataset at
registry commit `1fa6c84` (main, merge of data pull request #445). Two runs give byte-identical
results.

- 102,175 drives, 8,765 failures, 459,854 drive-years, 2,455 failure days.
- Drives and failures by model: HGST ALN604 11,435 and 1,854; ALE604 14,341
  and 1,218; ALE600 2,691 and 104; Seagate NM0007 38,818 and 2,281 (35,581
  retired without a failure, in 2020 and 2021); NM0008 21,024 and 2,598;
  NM001G 13,866 and 710.
- Cox proportional hazards, hazard ratio against the HGST ALN604 (95%):
  ALE604 0.93 (0.86 to 1.00), ALE600 0.25 (0.21 to 0.31), NM0007 1.81 (1.69
  to 1.95), NM0008 0.98 (0.92 to 1.04), NM001G 0.49 (0.45 to 0.54).
  Stratified by year first seen: 1.07, 0.25, 2.43, 1.06, 0.56.
- Grambsch-Therneau test against log age: global chi-squared 105.3 on 5
  degrees of freedom (p = 4e-21); by term 6.3, 0.2, 2.2, 48.1, 28.6.
  Log-age interaction model: likelihood-ratio chi-squared 184.6 on 5 degrees
  of freedom (p = 6e-38).
- Hazard ratio within age bands, NM0008: 1.59, 2.45, 4.31, 1.98, 0.62, 0.48,
  0.74. NM001G: 0.92, 1.47, 1.96, 0.87, 0.28, 0.23, 0.32. ALE604: 1.26,
  1.00, 2.06, 2.49, 0.71, 0.48 (no failures past 6).
- Follow-up stopped at 3 years: NM0008 2.75, NM001G 1.43, ALE604 1.43; with
  all follow-up 0.98, 0.49, 0.93.
- Worked failure age (1,003 days, 2.75 years): 77,713 drives at risk and 6
  failures; under the fitted model a failure comes from the NM0007 with
  probability 39.4%, against its 23.0% share of the risk set.
- Survival implied by proportional hazards (reference curve to the power of
  the hazard ratio) against Kaplan-Meier: NM0008 98.2% against 95.3% at 3
  years, 96.9% against 92.6% at 4, 88.0% against 87.8% at 6. NM001G 99.1%
  against 97.6% at 3, 98.4% against 96.4% at 4, 93.8% against 94.0% at 6.
- Restricted mean failure-free years up to 5: ALN604 4.896, NM001G 4.898
  (difference 0.002, -0.020 to 0.024), NM0008 4.792, ALE604 4.832, NM0007
  4.677, ALE600 4.959.

## Reproducing

    python studies/statistics/survival-analysis-for-data-scientists/parts/cox-proportional-hazards-drives/analysis.py \
      --registry /path/to/data --output /tmp/part3
    PYTHONPATH=src python studies/statistics/survival-analysis-for-data-scientists/parts/cox-proportional-hazards-drives/figures.py \
      --results /tmp/part3/results.json --output /tmp/part3-figures

The tests in `tests/test_survival_cox_drives.py` use synthetic data only.
