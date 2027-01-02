# Simple and flexible models inside and outside the training range

Status: active. Design recorded on 2 January 2027, before any model was fitted
and before any score was computed. Seen before this design: the ranges of the
inputs (years, ages and states covered), not any relationship between inputs
and targets in this study's samples.

## Starting point

A LinkedIn post (not the author's) listing lessons of 2026, one of them that
"simpler" machine learning models can work surprisingly well. The author chose
the thesis (2 January 2027): a simpler model wins under specific conditions,
and the study should map those conditions and measure where complexity starts
to pay. Examples from shift and extrapolation. Repository first, article after.

## Questions

1. Inside the training range, how much do gradient boosting, a random forest
   and a ReLU network gain over a linear or structural model?
2. Beyond the range, where the simpler model's structure holds, how fast does
   its advantage grow with the distance?
3. Where the relationship bends beyond the range, or the training range cannot
   identify the slope the extrapolation needs, does the simpler model lose?
4. Does re-expressing the target so that test cases fall inside the range
   remove the handicap of the tree ensembles?
5. Do boosting on the residuals of a structural model, and a leverage gate,
   keep the best of both?

## Models (the same family in every part)

- **Simple.** Ordinary least squares or a Poisson GLM, with the structure the
  part states (linear, degree days, Gompertz, autoregression).
- **Gradient boosting.** scikit-learn `HistGradientBoostingRegressor`, 500
  iterations, learning rate 0.05, 31 leaves, at least 20 cases per leaf, no
  early stopping (squared error, Poisson loss for mortality).
- **Random forest.** 300 trees, at least 5 cases per leaf, all features at each
  split (squared error, Poisson criterion for mortality).
- **ReLU network.** Two hidden layers of 64 units, Adam, standardised inputs and
  target, early stopping on 10 per cent of the training cases. Not used for
  mortality: scikit-learn's network has no Poisson loss.
- **Hybrid.** The simple model, then gradient boosting (same settings) on its
  residuals (on the ratio of observed to expected deaths for mortality, with the
  expected deaths as weights, which is a Poisson model with the simple model as
  offset).
- **Gate.** For each test case, the leverage h = x′(X′X)⁻¹x of its row in the
  simple model's design matrix. Gradient boosting if h is at most the largest
  training leverage, the simple model otherwise.

Hyperparameters are fixed in advance and not tuned on any test set. One seed,
20270102, for every random choice; the simulation repeats 100 times.

## Part A: simulation

- **A1 crossover map.** x uniform on [0, 1], 400 training cases,
  y = x + a sin(2πx) + e, e normal with standard deviation 0.1,
  a in {0, 0.05, 0.1, 0.2, 0.3, 0.4}. Test sets of 500 cases: inside, uniform on
  [0, 1], and outside, uniform on [1 + d, 1.1 + d] for d in {0, 0.1, 0.2, 0.3,
  0.4}. Score: root mean squared error against the noise-free function.
- **A2 bend.** Inside the range the slope is 1. Beyond it the function continues
  with slope s in {1, 0.5, 0, −0.5, −1}. Same training, test band [1, 1.5].
- **A3 hidden extrapolation.** Two inputs, standard normal with correlation
  0.9, y = x₁ + x₂ + e. Test cases at (1.5, −1.5) and (−1.5, 1.5) with noise
  0.05: inside both marginal ranges, far from the joint cloud. Share flagged by a
  per-feature range check and by leverage, and the error of each model.

## Part B: electricity demand and temperature

France, Spain, Italy and Germany, 2016 to 2025, one row per local day: mean load
(Energy-Charts) and population-weighted mean 2 m temperature (ERA5 cells served
by Open-Meteo, weights from GeoNames places of 15,000 people or more assigned to
the nearest cell of the country). Built in the data registry from the stored
snapshots, not downloaded by this study.

Features: temperature of the day and of the day before, day of week, national
public holiday, the Christmas week, August, year, and the first two harmonics of
the day of the year.

- **Simple (degree days).** OLS on heating and cooling degree days of the day
  and the day before, with breakpoints chosen on the training data by grid
  search (0.5 °C steps, heating breakpoint not above the cooling one), plus the
  calendar features. A second simple model, linear in temperature, is reported
  to show what the structure contributes.
- **B1 inside.** Whole weeks assigned at random, 80 per cent for training.
- **B2 tails.** Training days between the 5th and 95th percentiles of the
  country's daily temperature. Test days in the hot and cold tails, scored by
  the distance in degrees beyond the training range (0 to 1, 1 to 2, 2 to 3, more
  than 3).
- **B3 one branch.** Training days at or below 14 °C. Test days at or above
  22 °C, where cooling demand appears and heating demand is gone.
- **B4 time.** Training 2016 to 2021, test 2022 to 2025, overall and on the test
  days hotter or colder than any training day.

Score: mean absolute error in GW and as a share of the mean load of the test days.

## Part C: mortality and age

US NHANES 1999 to 2018 adults linked to deaths through 2019, the registry's
aggregate person-year cells. Attained age is the midpoint of the five-year age
band at the interview plus the follow-up year plus one half. The open 80+ band is
left out because its midpoint is unknown. Features: attained age, sex, smoking
status, race and Hispanic origin, education, income to poverty ratio and prior
disease. Unweighted deaths and person-months.

- **Simple (Gompertz).** Poisson GLM, log of the death rate linear in attained
  age, main effects of the covariates, log person-time as offset.
- **C1 inside.** Baseline cells assigned at random, 80 per cent for training.
- **C2 upward.** Training ages below 65, test ages 65 and over in five-year bins.
- **C3 training window.** Training ages below U, for U from 35 to 70 in steps of
  five, test ages from U to U + 10.

Scores: Poisson deviance per test death, and predicted over observed deaths.

## Part D: house prices, level or growth

FHFA all-transactions house price index, quarterly, 50 states and the District
of Columbia. Target four quarters ahead. Level models: log index now and four and
eight quarters before, quarter and state. Growth models: four-quarter log growth
now and four quarters before, quarter and state, target the growth over the next
four quarters. Simple model: OLS on the same features. Training targets up to
2019 Q4, test origins from 2020 Q1 (targets 2021 Q1 to 2024 Q4 where published).
Score: mean absolute error of the log level in points (100 times the log).
Also the share of test targets above the largest training value of their state.

## Expectations recorded in advance

1. Inside the range, boosting is at least as accurate as the simple model when
   the function is nonlinear (A1 with a of 0.1 or more, B1, C1).
2. Beyond the range, where the structure holds, the simple model wins and the
   gap grows with the distance (A1 at small a, B2, C2).
3. Where the slope changes beyond the range or is not identified, the simple
   model's advantage shrinks or reverses (A2 with s of 0.5 or less, B3 for the
   model linear in temperature, C3 at small U).
4. Boosting on growth is close to OLS on growth, and boosting on levels is worse
   than both in D.
5. The hybrid is close to the better of the two pure models in every design,
   except where expectation 3 applies.

## Limitations recorded in advance

- Fixed hyperparameters: a tuned model could do better inside the range, not
  beyond it, since trees predict a constant there whatever their settings.
- Four countries, one weather cell set, daily means, no humidity.
- NHANES participants were well enough to be interviewed; attained age is
  approximate within a band; the oldest test ages have few deaths.
- The FHFA index measures change within a state, not levels across states.
- The leverage gate uses the simple model's design; other distance measures
  exist and are not compared.

## Added after the first run

The first run answered the design as written. These checks were added after its
results were seen, and are named `added_after_design_*` in `results.json`:

- B3 without the day-of-year harmonics and the trend, to see whether the seasonal
  terms caused the structural model's failure in summer (they did not).
- B3 lagged cooling term: the training days whose previous day was above the
  cooling breakpoint, the fitted coefficient and the mean of the term on the test
  days, which locate the failure.
- C: the Gompertz model fitted on all ages, predicted over observed deaths by age
  in sample, to separate a shallow slope from a structure that bends at old ages.
- D: the share of test targets above the pooled training maximum (not only the
  state's own), and the test leverage relative to the training maximum, which
  explain why the forest on levels and the gate behave as they do.

## Reproduce

    pip install -e ".[figures,science]" scikit-learn pandas
    python analysis.py --registry /path/to/data-checkout --output /tmp/run
    python figures.py --results /tmp/run --output /tmp/figures
    python -m pytest test_models.py

The registry checkout must contain the commit pinned in `inputs.json`. The run
takes about 25 minutes on two cores, most of it in the 100 repetitions of Part A.
`publication/results/` holds `results.json` and the case tables of the run
behind the article; `publication/figures/` holds the Medium PNG, print PDF and
metadata of each figure.
