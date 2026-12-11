# Part 1: right censoring, Kaplan-Meier and churn labels

## Question

In a business without contracts, nobody announces that they have left. "Churn"
is a label an analyst builds from a window of inactivity. How far do such
labels, and a classifier trained on them, misstate the time to a customer's
next purchase, compared with the Kaplan-Meier estimator, which treats the
customers not yet seen again as censored?

## Data

Online Retail II (UCI dataset 502, CC BY 4.0): every invoice line of a UK
online retailer of gifts and homeware from 1 December 2009 to 9 December
2011, read from the registry copy pinned in [inputs.json](inputs.json). The
workbook's second sheet repeats the 1,088 invoices of 1 to 9 December 2010
from the first, so the second sheet is read from 10 December 2010.

## Design

- **Unit.** A purchase day: a customer's product spend on one day, with
  cancellations, adjustments, postage, fees and lines without a customer
  removed.
- **New customers.** A customer is new if the first purchase day falls on or
  after 1 December 2010. The year of burn-in keeps out most existing customers
  whose first day in the data is not their first purchase. It cannot keep out
  all of them: 10% of the gaps between purchase days run past a year. That is
  left truncation, the subject of Part 2, and is reported, not corrected.
- **Time to event.** Days from the first purchase day to the second.
  Customers not seen again by 9 December 2011 are censored there.
- **Estimators.** Repeat within 30 and 90 days by month of the first
  purchase, three ways: naive (a customer not yet seen again counts as a
  non-repeater), complete cases (only customers followed for the whole
  window) and Kaplan-Meier with Greenwood log-log intervals. Kaplan-Meier is
  reported only at horizons that some customer in the group reached.
  Kaplan-Meier over all customers, its median and restricted means at 180
  and 365 days, and log-rank tests for the December 2010 cohort, UK
  customers and first spend above the median.
- **Labels.** At 9 December 2010, every customer with a purchase before that
  day is labelled churned if the last purchase was more than *w* days
  earlier, for *w* from 30 to 365. The data run exactly 365 days past that
  date, so whether each customer bought again within a year is observed for
  everyone. Returns by days since the last purchase and by number of past
  purchase days.
- **Models.** Logistic regression of "second purchase within 90 days" on
  log first spend, UK and months since 1 December 2010, with and without
  December and autumn indicators, fitted on the naive label for everyone and
  on complete cases, and a Cox model (Breslow ties) with the same covariates
  on everyone.

The design was fixed after a first pass over the data's structure (dates,
the repeated sheet, gaps between purchase days) and before the code that
produces the reported numbers. That first pass carried a Kaplan-Meier value
past the longest follow-up of the October and November 2011 cohorts, and the
final code refuses to do that.

## Results

`publication/results/results.json` holds every number, from the workbook at
registry commit `9fd5349`. `publication/figures` holds five figures, each
drawn for Medium (PNG) and for print (PDF, 117 mm). Two runs give
byte-identical results.

- 1,067,371 rows, 788,192 product lines kept, 5,852 customers and 32,881
  purchase days. 1,613 new customers, of whom 839 bought again by
  9 December 2011.
- Second purchase within 90 days: naive 39.1%, complete cases 40.4% (1,017
  customers), Kaplan-Meier 44.5% (95% interval 41.9% to 47.2%), and 42.7%
  for the size-weighted average of the cohort curves. The pooled curve sits
  above the cohort average because autumn customers repeat faster and are
  censored sooner, so censoring is independent of the time to repeat only
  within a cohort.
- Median time to a second purchase 114 days. Restricted means 108.9 days
  (180) and 172.6 days (365).
- November 2011 cohort, 90 days: naive 25.7%, and no valid estimate from the
  other two, because nobody in it was followed 90 days. At 30 days: naive
  22.5%, complete cases 28.4%, Kaplan-Meier 29.2%.
- Inactivity labels at 9 December 2010 (4,282 customers): with *w* = 90,
  33.2% are labelled churned and 40.4% of them bought again within a year.
  With *w* = 365, 1.2% are labelled churned and 20.8% of them came back.
- One past purchase day: 38.0% bought again within a year. Ten or more:
  94.6%.
- The naive classifier's coefficient on months since the start is 0.013
  (s.e. 0.014), against 0.140 (0.026) on complete cases and a Cox log hazard
  ratio of 0.096 (0.012). Its December coefficient is -1.69 (0.32), against
  -0.88 (0.36) on complete cases and -0.37 (0.20) in the Cox model.
- Log-rank: December 2010 customers repeat less (42 repeats against 79.9
  expected, p = 1.7e-6), first spend above the median more (463 against
  391.8, p = 7.3e-7), UK customers no differently (p = 0.97).

## Reproducing

    python studies/statistics/survival-analysis-for-data-scientists/parts/censoring-churn/analysis.py \
      --registry /path/to/data --output /tmp/part1
    PYTHONPATH=src python studies/statistics/survival-analysis-for-data-scientists/parts/censoring-churn/figures.py \
      --results /tmp/part1/results.json --output /tmp/part1-figures

The tests in `tests/test_survival_censoring_churn.py` use synthetic data only.
