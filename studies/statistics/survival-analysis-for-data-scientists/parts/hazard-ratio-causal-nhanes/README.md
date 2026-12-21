# Part 11: hazard ratios and causal effects, smoking and mortality in NHANES 1999-2018

## Question

For US adults followed from their NHANES interview to death or the end of 2019,
how do the hazard ratios for current and former smoking (crude, adjusted for
confounders, adjusted for a possible mediator, by period of follow-up) compare
with causal contrasts that a hazard ratio does not give: standardised survival
curves, risks and risk differences at 5, 10 and 15 years, and the restricted
mean survival time to 15 years, estimated by the parametric g-formula and by
inverse probability weighting?

## Data

[inputs.json](inputs.json) pins one registry dataset,
`nhanes-smoking-mortality-cells-2026-12-21`: person-year cells built in GitHub
Actions from the ten NHANES cycles 1999-2000 to 2017-2018 (demographics,
smoking and medical conditions files) and the NCHS 2019 public-use linked
mortality files. Adults aged 20 and over, eligible for mortality follow-up and
with a known smoking status, by smoking status (never, former, current),
five-year age band, sex, race and Hispanic origin, education, income-to-poverty
ratio and prior disease at the interview, and year of follow-up, with counts
and sums of the pooled interview weight. No row per person.

## Design

- **Weights.** Every estimate uses the pooled 1999-2018 interview weight,
  rescaled to sum to the number of persons. The cells keep no survey strata or
  primary sampling units, so the bootstrap intervals ignore the design.
- **Hazard ratios.** Grouped-time proportional hazards models with a baseline
  hazard for each year of follow-up (the Poisson form of the Cox model with
  yearly intervals, the baseline profiled out): crude, age and sex, all
  confounders (age, sex, race and Hispanic origin, education, income), all
  confounders plus prior disease (heart failure, coronary heart disease, heart
  attack, stroke, emphysema or cancer), and all confounders with one hazard
  ratio per period of follow-up (years 0-4, 5-9, 10-20). Also unweighted, and
  within prior disease.
- **Parametric g-formula.** The period model predicts, for each of the 1,727
  confounder combinations, the survival under each smoking status. Averaged
  over the weighted confounder distribution of all adults, these give
  standardised survival curves, risks, risk differences and ratios, restricted
  mean survival times to 15 years, the ratio of the marginal (population)
  hazards year by year, and the make-up of the survivors in each arm.
- **Inverse probability weighting.** A multinomial logistic model of smoking
  status on the confounders (main effects), stabilised weights, weighted life
  tables (constant hazard within each year) and a marginal structural
  proportional hazards model, overall and by period.
- **Uncertainty.** 200 bootstrap samples of persons. The cells are turned into
  35,707 groups of persons with the same cell, year of leaving follow-up and
  status (death or censoring), which reproduce every count and weighted sum,
  and the groups are resampled by a multinomial draw of 54,874 persons. 95%
  percentile intervals.

## Results

`publication/results/results.json` holds every number, from the dataset at
registry commit `9a02d15` (branch `acquire/nhanes-smoking-mortality`). Two runs
give byte-identical results.

- **Cohort.** 54,874 adults: 29,892 never smokers (3,787 deaths), 13,567 former
  (3,552) and 11,415 current (1,827). Weighted shares 53.8%, 24.6% and 21.6%,
  weighted mean age at the interview 45.9, 54.3 and 42.4, weighted share with
  prior disease 12.7%, 26.1% and 15.8%. Deaths from chronic lower respiratory
  disease: 78, 244 and 161.
- **Hazard ratios against never smokers** (bootstrap 95% interval). Crude:
  current 1.38 (1.25 to 1.47), former 2.13 (2.00 to 2.24). Age and sex: 2.69
  (2.48 to 2.89) and 1.30 (1.23 to 1.38). All confounders: 2.29 (2.10 to 2.46)
  and 1.29 (1.22 to 1.36). Plus prior disease: 2.20 (2.02 to 2.35) and 1.22
  (1.15 to 1.28). Unweighted, all confounders: 2.02 and 1.26. Within prior
  disease, current 2.36 (none) and 1.89 (some), former 1.18 and 1.25.
- **By period**, all confounders: current 2.45 (years 0-4), 2.39 (5-9), 2.04
  (10-20), former 1.40, 1.28 and 1.17.
- **G-formula.** Standardised risk of death within 10 years: never 8.7%, former
  10.8%, current 16.3%. Within 15 years: 14.6%, 16.9% and 23.8%. Risk difference
  current minus never 7.6 points at 10 years (6.5 to 8.4) and 9.2 at 15 (8.1 to
  10.1), risk ratio 1.87 and 1.63. Restricted mean survival to 15 years: 14.02,
  13.80 and 13.19 years, a loss of 0.83 years (0.73 to 0.91) for current and
  0.23 (0.17 to 0.27) for former smokers.
- **Marginal hazard ratio**, current against never, year by year: 2.40 in year
  0, 2.02 in year 4, 1.69 in year 9 and 1.42 in years 10 to 14 (the steps at 5
  and 10 come from the period model). Over 15 years the ratio of cumulative
  hazards is 1.72.
- **Survivors.** All arms start with the same make-up (mean age 47.2 at the
  interview, 25.0% aged 60 or over). After 10 years the survivors aged 60 or
  over are 19.9% of the never arm and 15.5% of the current arm, after 15 years
  16.4% and 11.6%.
- **Inverse probability weighting.** Stabilised weights: median 0.88, 99th
  percentile 3.10, maximum 62.7, 0.26% of the population above 5. Risk within
  15 years: never 14.0%, former 16.4%, current 23.2%, difference 9.2 points
  (7.6 to 10.7). Restricted mean loss to 15 years: 0.78 years (0.66 to 0.93)
  for current smokers. Marginal structural hazard ratio 1.79 (1.65 to 1.93)
  for current and 1.22 (1.14 to 1.28) for former smokers. By period, current:
  2.03, 1.87, 1.45.
- **Positivity.** 526 of the 1,727 confounder combinations, holding 4.9% of the
  weighted population, lack at least one smoking status. The models fill them in
  by their main effects.

## Figures

Each figure is drawn for Medium (PNG with title) and for print (PDF, 117 mm
wide, no title) by [figures.py](figures.py) from the results file only:

- `hazard-ratios-by-adjustment`: the hazard ratios of the four models and the
  marginal structural model, with bootstrap intervals.
- `standardised-survival-curves`: g-formula and inverse probability weighted
  survival under each smoking status.
- `hazard-ratio-over-follow-up`: conditional hazard ratios by period, marginal
  hazard ratios by year and the marginal structural model by period.
- `survivors-after-follow-up`: share aged 60 or over among survivors in each
  arm.

## Limitations

Smoking status is measured once, at the interview: former smokers who stopped
because they were ill, current smokers who stopped later and never smokers who
started are not separated, and the contrast is between statuses at one date,
not a well-defined intervention. Confounding is controlled only for age, sex,
race and Hispanic origin, education and income, in bands, with main effects.
Prior disease is self-reported and partly caused by smoking. The public-use
mortality files have perturbed follow-up time or cause of death for some
records. The cells lose the survey strata and primary sampling units, so the
intervals are too narrow by the design effect. Follow-up beyond 10 years comes
only from the earlier cycles.
