# Part 8: frailty models, on the survival of young firms in the EU and the US

## Question

How fast do young firms exit, by age, in the EU and in the United States?
How much of the fall in the exit rate with age could come from differences
between firms, which remove the most fragile ones first (gamma frailty),
rather than from ageing itself? What can aggregate cohort data identify about
that? How large are the frailties shared by the firms of one country and
sector, or one US state or sector, and do they act on all ages in the same
proportion?

## Data

Three registry datasets, pinned in [inputs.json](inputs.json):

- `eurostat-bd-9bd-sz-cl-r2-2026-12-17` and `eurostat-bd-9fh-sz-cl-r2-2026-12-17`:
  Eurostat business demography (2004-2020, final vintage) for all enterprises
  and for employer enterprises. Enterprise births by country, NACE section and
  year, and how many of each birth cohort are still active one to five years
  later. Cohorts born 2004 to 2015 with all five survivor counts.
- `census-bds-2023-firm-age-2026-12-17`: the Census Bureau's Business
  Dynamics Statistics, 2023 release, firms and firm deaths by firm age class
  for the nation, the 19 sectors and the 51 states, years 2004 to 2023.

## Design

- **Exit hazards by age.** EU: deaths between survivor counts over the
  survivors at the start of each interval, pooled over cohorts, countries and
  sections. The first interval runs from birth, during the year, to the end of
  that year, about half a year on average, so it is converted to an annual
  rate with length 0.5. US: firm deaths of age class a in year t over firms of
  age a in t plus those deaths, which matches the firms of age a-1 in t-1.
- **Identification.** For a given gamma frailty variance, the individual
  cumulative hazard that reproduces a population survival curve exactly is
  (exp(variance x population cumulative hazard) - 1) / variance. The pooled EU
  curve is inverted for variances 0, 0.25, 0.5, 1 and 2.
- **Models beyond the data.** Four models fitted by maximum likelihood to
  the US hazards at ages 1 to 25 (single years to 5, then five-year classes
  under a constant flow of births): Weibull without frailty, gamma frailty with
  a constant hazard, gamma frailty with a Weibull hazard, and two types of
  firm with constant hazards. Each is then asked for the hazard of firms aged
  26 and over, year by year with the ages present in that year.
- **Shared frailty.** Poisson models for exits with exposure in firm-years
  and multiplicative effects of age and cohort (EU) or age and year (US), with
  a gamma frailty shared by all cohorts and ages of a cluster: country and
  section (EU), country with section effects (EU), state (US) and sector
  (US). The frailties are integrated out (a negative binomial likelihood per
  cluster), the effects fitted by Newton-Raphson and the variance by
  maximising the same likelihood. The same models without frailty give the
  comparison of age profiles.
- **Proportionality.** For each cluster, the log of observed over expected
  exits at young ages (EU ages 1-2, US ages 1-2) and older ages (EU 4-5, US 11
  and over), with expected exits from the fitted age and cohort or year
  effects. A shared frailty acting in proportion on all ages puts the clusters
  on a slope of 1.

## Results

`publication/results/results.json` holds every number, from the datasets at
registry commit `fa4cf9a` (main, merge of data pull request #462). Two runs give byte-identical
results.

- EU all enterprises: 2,932 cohorts in 387 country-section clusters, 33
  countries, 22.8 million births. Exit probability by interval 17.8% (first
  half-year), 18.3%, 16.3%, 13.4%, 11.7%. Annual rates 0.39, 0.20, 0.18, 0.14,
  0.12. Five-year survival 43.0%, by country from 27.2% (Lithuania) to 61.7%
  (Belgium). Employer enterprises: 2,061 cohorts, 341 clusters, 7.2 million
  births, five-year survival 37.5%.
- US employer firms, 2004 to 2023: 94.5 million firm-years at risk, 8.2
  million deaths. Exit probability 18.8% at age 1, 9.4% at 5, 7.8% at 6-10,
  5.2% at 21-25 and 5.1% at 26 and over.
- Identification: the pooled EU survival curve is reproduced exactly by
  individual rates that fall from 0.20 to 0.12 a year between the second and
  fifth year (no frailty), stay near 0.27 (frailty variance 1) or rise from
  0.37 to 0.60 (variance 2).
- US models fitted to ages 1 to 25 (AIC): gamma frailty with Weibull hazard
  49,306,212, Weibull 49,324,758, two types 49,350,948, gamma frailty with
  constant hazard 49,417,335. Predicted exit probability at 26 and over,
  observed 5.13%: 4.17%, 4.98%, 5.89% and 3.11%. At age 45: 3.4%, 4.4%, 5.9%
  and 2.3%.
- Shared frailty variance: EU country-section 0.097 (standard deviation
  0.31), EU country given section 0.056, EU employer country-section 0.153, US
  sectors 0.025, US states 0.0034. Ratio of the last to the first age effect,
  EU country-section: 0.335 with frailty, 0.319 without. US states: 0.249 and
  0.246.
- Proportionality: slope of the late on the early log ratio 0.38 for EU
  country-section clusters (correlation 0.49), 0.22 for EU employer clusters,
  0.58 for US states (0.71) and 0.64 for US sectors (0.36). Sampling noise
  explains at most 1.2% of the spread of the early ratios.

## Limitations

- The data are aggregates. Firm-level frailty within a cluster is not
  identified without a parametric assumption, and the identification
  analysis shows how much that assumption decides.
- EU and US definitions differ: enterprises in business registers against
  employer firms in the Longitudinal Business Database, survival when active
  at any time in a year against firm death between two March counts. The
  employer table is the closer EU comparison, and levels should still be
  compared with care.
- The US age classes above 5 years mix ages. The model predictions for them
  assume a constant flow of births, which the US did not have.
- Cluster frailties absorb everything shared within a cluster, including
  differences in registration practice between countries.
