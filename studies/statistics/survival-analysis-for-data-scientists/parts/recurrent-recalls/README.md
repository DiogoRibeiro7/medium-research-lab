# Part 6: recurrent events, on repeated recalls of the same vehicles

## Question

After a light vehicle's first safety recall in the United States, how many
further recalls follow, and how soon? What do the standard recurrent-event
methods say about it, and can they tell whether a recall makes the next one
more likely?

## Data

The NHTSA recalls flat file (US public domain), snapshot of 14 December 2026,
pinned in [inputs.json](inputs.json) as the registry dataset
`nhtsa-recalls-flat-file-2026-12-14`: two zip archives (campaigns before and
from 2010) and the data dictionary. One record per campaign, affected make,
model and model year and recalled component.

- Unit: a make, model and model year as NHTSA records it, for 44 makes of
  light vehicles and model years 2000 to 2019 (`MERCEDES BENZ` read as
  `MERCEDES-BENZ`). Only vehicle reports (`RCLTYPECD` `V`).
- Only units with at least one recall are in the file, so the clock starts at
  a unit's first recall report (`RCDATE`). Events are its later recall
  reports, counted once per report date however many campaigns were filed that
  day. Follow-up ends on 30 November 2026.
- Covariates: model-year group (2000-2006, 2007-2013, 2014-2019), age at the
  first recall from 1 July before the model year (under 1, 1-3, 3-6, 6 or more
  years), and whether the first recall concerned air bags.

## Design

- **Mean cumulative function.** Nelson-Aalen estimator of the mean number of
  further recalls by years since the first, overall and by model-year group,
  with 95% intervals from 200 bootstrap samples of units (seed 2026). Against
  it, the naive summaries: mean further recalls per unit and further recalls
  per unit-year.
- **Gap times.** Kaplan-Meier time from one recall to the next, for the second,
  third, fourth and later recalls.
- **Models.** Cox models for counting processes, Breslow ties, with naive and
  robust (clustered by unit) variances: Andersen-Gill on time since the first
  recall, Prentice-Williams-Peterson gap time stratified by recall number
  (second, third, fourth, fifth and later), the time to the second recall only,
  and Andersen-Gill with the number of earlier further recalls as a
  time-varying covariate.
- **Simulation.** 20 sets of 8,000 units whose recalls follow a Poisson process
  at 0.35 a year times a gamma frailty with variance 2, so earlier recalls
  change nothing, followed for 4 to 20 years. The same prior-count model and
  gap times as for the data.
- **Common shocks.** Later recalls driven by a campaign that reached at least
  100 units, and by air-bag campaigns. Sensitivity: the mean cumulative
  function without units whose first recall concerned air bags.

## Results

`publication/results/results.json` holds every number, from the dataset at
registry commit `851aee7` (main, merge of data pull request #454). Two runs give byte-identical
results.

- 331,034 records, 65,520 kept. 8,424 units from 44 makes, 17,884 further
  recall reports, 2,889 units with none. 5,169 campaigns, 4 of them reaching
  at least 100 units (the largest 164), behind 425 further recalls. Air bags in
  4,610 further recalls.
- Mean further recalls 5 years after the first: 1.49 overall, 1.11 (model years
  2000-2006), 1.42 (2007-2013), 1.95 (2014-2019). Naive means per unit: 1.78,
  2.19, 2.37, with mean follow-up of 20.3, 13.6 and 8.7 years. Further recalls
  per unit-year: 0.087, 0.161, 0.272.
- Median time to the next recall: 1,024 days for the second, 799 for the
  third, 756 for the fourth, 510 for the fifth and later.
- Andersen-Gill hazard ratios: model years 2007-2013 1.43, 2014-2019 1.45,
  first recall at 1-3 years 0.59, 3-6 years 0.41, 6 or more 0.33, air bags
  1.10. Robust standard errors 1.38 to 1.76 times the naive ones.
- With the number of earlier further recalls: 1.93 for one, 2.60 for two,
  4.51 for three or more. In the simulation, with a true ratio of 1: 2.94, 4.79
  and 12.72 on average.

## Files

- `analysis.py`: reads the pinned archives, writes `results.json`.
- `figures.py`: four figures from `results.json`, each for Medium (PNG) and
  print (PDF, 117 mm): mean cumulative recalls by model-year group, gap times
  by recall number, hazard ratios by method, the prior-count hazard ratios
  against the simulation.
- Tests: `tests/test_survival_recurrent_recalls.py`, synthetic data only.

## Limitations

- Units with no recall are not in the file, so nothing here describes vehicles
  that were never recalled, and the clock cannot start at sale.
- NHTSA's model names differ in detail between makes and over time (BMW lists
  many trims, older Mercedes-Benz records use class names), so a unit is not
  the same size for every make, and the same vehicles can appear under two
  names.
- Recall reports count campaigns, not defects or vehicles repaired.
