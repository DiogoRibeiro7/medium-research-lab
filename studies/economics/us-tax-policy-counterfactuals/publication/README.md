# Research closeout: review evidence (gate 08)

**Status:** scoped research implementation complete, subject to owner review.
This is an evidence handoff, not a released manuscript, an identified
estimate of all Republican tax cuts, or a recommendation about tax policy.
The observed baseline extends from end-FY1980 through FY2025; a complete
FY2026 comparison is not available because of the missing net-interest
observation in the pinned historical vintage.

## What the evidence supports

We ask how much of observed federal debt held by the public could have
been avoided under two explicitly bounded revenue-score reversals, with
alternative fiscal and real-economy feedback rules. The two interventions
are the Treasury OTA ERTA package score for FY1982–85 and the JCT ATRA
10% individual income-tax bracket line for FY2013–22. Reversing these
scores is a gross, finite-window experiment on the observed baseline.
It does not reverse all linked legislation or identify realized receipts.
The assumed exit at the end of each score window is not a statement
about the law's actual expiration.

**Observed FY2025:** USD 30.167 trillion of debt held by the public,
99.49% of GDP (OMB FY2027 historical tables, pinned vintage).

| Restricted reversal | Mechanical | Tax + stabilizers | Debt-rate | Responsive |
| --- | ---: | ---: | ---: | ---: |
| ERTA FY1982–85 | 3.030 | 2.938 | 4.560 | 4.299 |
| ATRA bracket FY2013–22 | 0.531 | 0.519 | 0.561 | 0.621 |
| Joint | 3.561 | 3.457 | 5.106 | 4.896 |
| Joint debt/GDP | 87.74% | 87.65% | 81.93% | 82.58% |

First three rows: avoided debt at FY2025 in nominal USD trillion, not
annual fiscal savings. The fourth row uses each model's counterfactual
GDP denominator. Calculate the joint result recursively; the sum of
separate dynamic estimates is not the joint estimate.

The direct joint receipts increment is USD 0.888 trillion. In the
mechanical result, interest savings of USD 2.673 trillion account for
75.1% of the avoided debt. Interest savings are the largest component
in each closure; the assumed feedback between debt and effective
borrowing rates changes the result substantially. The direct gain is
identical across these four closures.

![Observed and conditional debt paths](figures/debt-trajectories/medium.png)

M1 reconstructs the historical narrative benchmark from rounded public
table values and revised national accounts. Its ten-quarter trough is
−3.237 log percent compared with the reported −3.08. This is not an
exact replication. At eight quarters, the estimated response to a
one-percentage-point-of-GDP tax increase is −2.63 log percent for real
GDP, −9.71 for real investment, −2.42 for real consumption and −1.83
for payroll employment. The latter's 16-quarter-block pointwise
bootstrap interval crosses zero. Causal interpretation depends on the
narrative identification assumptions. The sample ends in 2007; it does
not establish structural invariance for subsequent reforms.

![Historical tax-response estimates with pointwise bootstrap bands](figures/historical-responses/medium.png)

Under the three dynamic closures the joint cumulative real GDP
differences are +319, +2,090 and +1,795 billion chained dollars, and
cumulative real investment differences are +266, +882 and +779 billion
in the investment series' native chained units. These are sums of annual
level differences, not permanent growth-rate changes. In particular,
the forced end of the early ERTA score window causes a very large
modeled rebound, including an implausibly strong investment response.
The positive cumulative differences are heavily influenced by this
assumption and cannot demonstrate a beneficial causal effect of higher
taxes. The mechanical case has zero macro differences by construction.

![Conditional output and investment gaps](figures/macro-feedback/medium.png)

![Avoided debt decomposition by mechanism](figures/debt-decomposition/medium.png)

## Two different kinds of uncertainty

| Joint restricted closure | 16-quarter bootstrap percentile interval | Finite in-support scenario range |
| --- | ---: | ---: |
| Tax + stabilizers | 3.434–3.591 | 2.53–5.79 |
| Debt-rate | 5.040–5.337 | 3.12–9.84 |
| Responsive | 4.875–5.052 | 3.10–9.24 |

All amounts are FY2025 avoided debt in nominal USD trillion. The first
column of intervals varies historical response estimates while holding
score paths and closure parameters fixed. It is not a comprehensive
confidence interval. The second reports extrema of explicitly enumerated,
successful scenarios within individual quarterly shock support. It is
not an interval with a probability attached, nor a bound over all possible
models. Of 762 deterministic cases, 670 completed, 89 hit the domain
restriction and three were excluded for overlap. Six successful cases
were outside individual shock support; 664 were within it. In-support
selection does not eliminate the superposition or model misspecification
problem. All 1,200 joint bootstrap fits and 6,000 propagated simulations
succeeded; all 30 finite-draw convergence checks passed.

![Conditional sampling variation versus finite scenario sensitivity](figures/uncertainty-ranges/medium.png)

## What remains unidentified

- The gross ERTA score cannot stand for a net Reagan-era package:
  subsequent offsets, indexing effects and associated reforms are not
  jointly reversed. The ATRA line cannot stand for the 2001/2003 Bush
  cuts or all of their extensions and permanences.
- The complete TCJA and 2025 tax provisions and their interactions lack
  a comparable nonoverlapping, tax-only scored path here. No quantitative
  claim is made for those reforms, the complete S1–S5 policy paths or
  the revenue-neutral S6 experiment.
- The calibrated fiscal, effective-rate and capital rules are not jointly
  structurally identified. Expectations, policy adaptation, distribution,
  productivity, and regime changes are not comprehensively modeled.
- The pinned data and finite historical response sample justify
  conditional comparisons, not a unique debt, GDP or investment history
  in an alternative world.

The central conclusion is therefore a quantitative demonstration of
compounding fiscal effects and sensitivity to macroeconomic closure
under **two restricted score windows**. It is not a causal estimate
of the debt created by a political party. A publishable narrative must
retain these limitations alongside the numbers.

## Reproduce and inspect the evidence

Read [data readiness](../data-readiness.md), [legislative evidence](../legislative-evidence.md),
[M0](../m0.md), [M1 benchmark](../m1-benchmark.md),
[M1 responses](../m1-responses.md), [M2](../m2.md) and [M3](../m3.md)
for source links, exact specifications, diagnostics, legal scope and
data-access instructions. From the repository root, use the existing
environment with the figures extra; set WORKSPACE to the parent of the
verified registry materialization. Use new output directories.

```sh
poetry install --extras figures
STUDY=studies/economics/us-tax-policy-counterfactuals
poetry run python "$STUDY/publication.py" build --workspace "$WORKSPACE" --destination /tmp/us-publication-a
poetry run python "$STUDY/publication.py" build --workspace "$WORKSPACE" --destination /tmp/us-publication-b
poetry run python "$STUDY/publication.py" verify --bundle /tmp/us-publication-a
poetry run python "$STUDY/publication.py" handoff --bundle /tmp/us-publication-a --replay /tmp/us-publication-b --destination /tmp/us-publication-review
```

The build verifies all 19 raw input pins, re-executes M0 through M3
without changing their code, checks 13 previously recorded result
hashes and the nested receipts, and selects results without rounding.
The resulting [evidence manifest](evidence-manifest.json) records
the model commit, data commit, Python and Matplotlib versions, the
source/config/lock/renderer hashes, all intermediate-result hashes
and the figure/table inventory. The [review manifest](review-manifest.json)
pins the selected deliverables to that evidence. Compare both manifests
to the regenerated review output. Exact image-byte reproducibility is
environment-dependent (fonts, rendering and compression libraries);
the same local environment was used for both runs. The local execution
used Python 3.12.16 and Matplotlib 3.11.2, not a separately verified
fresh Poetry installation. All 56 focused tests passed, with Ruff and
strict typing on the new modules and tests. Full independent local
builds took 44.040 and 43.056 seconds and produced identical inventories.
The original figure pairs were examined at screen and print sizes.

| Review artifact | Content |
| --- | --- |
| [Annual joint paths](tables/annual-joint.csv) | 184 rows; four closures across FY1980–2025 with observed and conditional fiscal/macro series |
| [Terminal results](tables/terminal.csv) | 12 rows; separate and jointly simulated score windows under four closures |
| [M1 responses](tables/m1-responses.csv) | 52 rows; baseline estimates and 16-quarter-block pointwise intervals |
| [Joint uncertainty](tables/joint-uncertainty.csv) | Three dynamic closures' reference, conditional percentiles and in-support extrema |
| [Sensitivity envelopes](tables/sensitivity-envelopes.csv) | All compact metric and family summaries, including failures and extremal case IDs |
| [Bootstrap simulation intervals](tables/bootstrap-simulation-intervals.csv) | All block lengths and simulated targets |
| [Convergence diagnostics](tables/convergence.csv) | Nested 200/400-draw comparison |

Every figure directory contains a 1440-pixel Medium PNG, 117 mm
vector print PDF and JSON caption/alt text/source metadata generated
from the same tables. Complete simulations, bootstrap draws, full data
and intermediate outputs remain outside Git; their exact bytes are
fingerprinted and reproducible from the pinned contract.

## Stop and owner decision

This completes the scoped ten-PR implementation plan. Review the
evidence and limitations before deciding whether to publish a
Medium article or a longer manuscript in the separate editorial
repository. No release, manuscript or extension of model scope is
authorized by this handoff. Any additional work to identify the missing
legislation requires explicit owner approval.
