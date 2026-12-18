# M1 conditional response estimates

## Evidence recovered on 18 December 2026

Romer and Romer, [A Narrative Analysis of Postwar Tax Changes](https://eml.berkeley.edu/~dromer/papers/nadraft609.pdf),
Table 1 (printed pages 12–17), contains the quarterly dollar amounts
needed for a reconstruction. The original replication archive and the
February 2008 GDP vintage are still unverified. This is a separate
current-vintage exercise, with no claim of exact replication.

The study's small [source audit ledger](narrative-tax-table1.csv)
transcribes the four nonretroactive current-liability columns, using
the authors' spending, cyclical, inherited-deficit and long-run
classifications. It preserves all 244 quarters from 1947Q1 to 2007Q4,
including explicit reported zeros. All four values in every row were
independently compared against the table text in
[this second copy](https://citeseerx.ist.psu.edu/document?doi=f18188f6e3aef1d81c90949992566f5b3f259b7a&repid=rep1)
and matched. The ledger contains numeric evidence from the published
table with attribution, not the original workbook or a new platform
dataset; no licence to redistribute that package is asserted.

Define the tax shock as 100 times (deficit-driven plus long-run
liability change) divided by nominal GDP in that quarter. Numerator
and denominator are nominal billions of dollars at annual rates,
so there is no factor of four. See the [published article](https://doi.org/10.1257/aer.100.3.763)
for the normalization and dating convention. Positive shocks mean
higher taxes. The source measures changes in liabilities, not the
level of foregone receipts. The 45 nonzero quarterly net shocks range
from −1.834 to +0.682 percentage points of GDP. The historical scores
used in M0 are distinct and never enter this regression.

The five FRED inputs are reused from the [canonical baseline](baseline-inputs.json)
at its recorded commit. GDP is nominal seasonally adjusted annual-rate
GDP. GDPC1, GPDIC1 and PCECC96 are real GDP, real gross private domestic
investment and real consumption in chained dollars. PAYEMS is monthly
seasonally adjusted nonfarm employment; use a mean of all three months
in each calendar quarter. All five files passed the pinned byte and
digest checks. No external API or new data provider is needed.

## Reconstructed distributed-lag benchmark

Use the equation (6) specification and sample in
[M1 benchmark](m1-benchmark.md). The reconstructed trough at ten
quarters is −3.237 log percent (conventional OLS SE 0.887, t −3.651,
n = 232). The printed comparator is −3.08 at the same horizon.
The difference can reflect revisions, table rounding and coding.
This comparison is informative but cannot validate every coefficient
or isolate the cause of the discrepancy.

## Local projections

For outcome Y, horizon h and origin t, the dependent variable is
100 log(Y[t+h]/Y[t−1]). Regress it on the contemporaneous tax
shock, an intercept, four quarterly lags of the shock, and four
lags of 100 times log growth in the outcome itself. Outcomes are
estimated separately. There is no IV first stage: identification
rests on the authors' narrative classification and conditional
exogeneity. Current nominal GDP in the normalization may itself
respond to the policy. There are no instruments for the post-2007
period or separate tax types here.

The main origin sample is 1950Q1–2004Q4 for all horizons 0 to 12,
so every outcome is observed by 2007Q4. There are 220 origins and
43 nonzero shocks. OLS point estimates use residualization on the
controls. Bartlett HAC covariance uses max(4, h+1) quarterly lags
and the n/(n−k) finite-sample multiplier. Intervals below are
pointwise normal approximations, not simultaneous confidence bands.
Sensitivity runs that remove quarters retain the actual distances
in the HAC kernel.

### Eight-quarter response

For a tax increase of one percentage point of GDP, log-percent
change in the outcome relative to the pre-shock quarter:

| Outcome | Estimate | Lower 95% | Upper 95% |
| --- | ---: | ---: | ---: |
| Real GDP | −2.63 | −4.46 | −0.80 |
| Real private investment | −9.71 | −14.86 | −4.56 |
| Real consumption | −2.42 | −3.77 | −1.06 |
| Nonfarm employment | −1.83 | −3.66 | −0.005 |

GDP estimates at horizons 0, 4 and 12 are −0.14, −1.34 and −1.59,
respectively. Their pointwise 95% intervals include zero. Eight
quarters is a fixed comparison horizon. Employment is especially uncertain,
with its upper bound near zero and an interval including zero when crisis
origins are removed.

### GDP sensitivity at eight quarters

| Specification | Origins | Nonzero | Estimate | Lower 95% | Upper 95% |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline | 220 | 43 | −2.63 | −4.46 | −0.80 |
| Eight lags instead of four | 220 | 43 | −2.53 | −4.35 | −0.72 |
| Add contemporaneous spending/cyclical tax changes | 220 | 43 | −2.65 | −4.51 | −0.79 |
| Omit largest absolute shock (1982Q1) | 219 | 42 | −3.12 | −5.54 | −0.70 |
| Omit origins in 1973–75, 1981–82 and 2001 | 196 | 40 | −2.66 | −4.98 | −0.35 |
| 1950–1980 outcome window | 112 | 19 | −3.26 | −6.80 | 0.28 |
| 1981–2007 outcome window | 96 | 20 | −2.19 | −3.48 | −0.90 |

The second subsample uses origins from 1981Q1 through 2004Q4;
the first ends its origins in 1977Q4 to avoid outcomes extending
beyond 1980. The sample split is a sensitivity, not a formal break
test. Crisis-origin exclusion is a stress check, not an alternative
identification strategy. Lag-one residual correlation for the
eight-quarter GDP baseline is 0.892, consistent with heavily
overlapping outcomes. One residualized shock accounts for 18.3%
of shock sum of squares in the baseline and 47.5% in the early
subsample. These concentrations limit the reliability of asymptotic
inference and motivate broad conditional ranges.

### Pre-shock diagnostic and limitations

For h = −4 through −1 the placebo outcome compares the log level
at t+h to t−5. Condition on four lagged tax shocks and four growth
rates at t−5 or earlier; these growth controls do not mechanically
include the tested preperiod outcome. All 16 pointwise placebo
intervals include zero. GDP at h = −1 is −0.005 with interval
[−1.757, 1.747]. This is a low-power diagnostic; the liability
series is dated at implementation and does not resolve advance
announcements or fiscal foresight.

The estimates are historical conditional responses to marginal
narrative tax shocks, with aggregate investment and employment
responses. They cannot establish symmetric responses to cuts
and increases, cross-provision substitution, nonlinear effects,
labor supply versus labor demand, productivity versus utilization,
or post-2007 structural stability. There is no basis to assign a
particular coefficient to ERTA, EGTRRA, TCJA or a permanent tax
regime. The estimates do not identify feedback from interest savings
to investment or from output to receipts separately. In M2, treat
them as evidence about scale and sign of plausible transitory
responses, with distinct assumptions for fiscal closures and long-run
effects. Do not feed both the distributed-lag and LP estimates into
the same output equation.

## Reproduction and verification

Follow the [baseline materialisation instructions](data-readiness.md).
Only the five pinned series named above are needed for this script.
From the study directory run

```sh
python m1_responses.py --workspace "$WORKSPACE" --destination /tmp/m1-results.json
```

The output contains the 13 reconstructed benchmark responses and all
380 LP estimates and diagnostics, including all horizons and sensitivity
specifications. Repeated executions on Python 3.12 produced identical
bytes. Recorded SHA-256:

```
aaad7480c8ac4076787a2b803c39e8c5ae719c85e6dc6322edfb1f9c8a97e38c  m1-results.json
```

The JSON embeds the data commit and source and code digests.
Offline tests cover table identity, anchors, timing of placebo
and forward outcomes, rank, duplicate dates and HAC with a
missing origin. An independent NumPy regression and full matrix
Bartlett sandwich calculation on seeded synthetic data (seed 42,
232 initial origins minus 4, 17 and 75, intercept plus four normal
controls, one normal shock and one normal outcome, bandwidth 9)
agreed with the coefficient exactly and with the standard error
within 3e−17. No additional runtime dependency is introduced.

Gate 05 has a documented partial reconstruction and diagnostic
estimates. Exact archive replication, separate tax-type shocks,
post-2007 evidence, and full legislative paths remain outstanding.
Gate 06 (PR 8/10) should use the supported restricted windows,
bounded assumptions about economic feedback and explicit
accounting/closure tests.
