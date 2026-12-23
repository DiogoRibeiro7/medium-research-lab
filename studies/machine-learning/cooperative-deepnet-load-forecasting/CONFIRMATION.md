# Frozen out-of-sample confirmation

The [confirmation plan](confirmation-plan.json) was frozen before test
scoring. PR [#110](https://github.com/DiogoRibeiro7/medium-research-lab/pull/110)
was merged with passing CI. The runner verified all frozen source and
validation hashes and exactly reproduced both the independent and cooperative
validation prediction digests for tuning seed 100 before constructing test
windows. It then trained every frozen configuration from scratch on
2016–2021 only. No configuration was selected or changed using test results.

## Evaluation sample

- Train: 1,947 complete daily origins; 245 rejected.
- Final holdout: 705 of 731 UTC daily origins in 2024–2025; 26 rejected
  (3.56% of calendar days). Each eligible day contains 24 hours x 4 countries.
- Ten paired confirmation seeds (0 through 9), seven neural configurations,
  70 completed training runs, plus three deterministic benchmarks.
- Every run retained the same eligible dates and the original training-only
  country scales. Independent and alternating zero-transfer predictions
  matched bit-for-bit for all ten seeds.
- A first local parallel launch reached the unchanged deterministic baseline
  computation but failed on restricted tensor process sharing before any
  neural job began. The retry changed only the transport to NumPy arrays,
  not data, training, model selection or statistical settings. No results
  from the failed launch entered the confirmation report.

The primary outcome is country/hour/origin-equal normalized mean absolute
error (nMAE), expressed as a percentage of the fixed training-country
mean-load scale, not a MAPE. Neural outcomes are means of the ten separate
seed scores, not predictions averaged across ten fitted models.

## Held-out accuracy and compute

| Model | nMAE | Seed SD (pp) | Params | Training MACs (billions) | Train seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Daily seasonal naive | 6.6137% | — | — | — | — |
| Weekly seasonal naive | 5.4582% | — | — | — | — |
| Ridge (alpha 1) | 3.7128% | — | — | — | — |
| Single CNN | 6.3619% | 0.279 | 33,128 | 62.79 | 5.37 |
| Independent pair | 6.2114% | 0.247 | 66,256 | 125.57 | 10.64 |
| Alternating zero-transfer pair | 6.2114% | 0.247 | 66,256 | 125.57 | 11.24 |
| Cooperative pair | 6.1483% | 0.218 | 66,256 | 167.02 | 13.45 |
| Joint fusion | 6.1227% | 0.429 | 66,256 | 125.57 | 10.26 |
| Wider single CNN | 6.1329% | 0.335 | 65,443 | 228.45 | 9.85 |
| Compute-matched independent pair | 6.0428% | 0.338 | 66,256 | 175.80 | 16.05 |


The alternating-zero control reproduces the independent score exactly.
The cooperative pair has 310 active updates for each member and
approximately 33.0% more training MACs than the equal-update independent
pair. The 14-epoch independent sensitivity has 434 updates per member and
5.3% more estimated training MACs than the cooperative pair due to epoch
rounding. It is not an exact compute match; MACs ignore activation and
pooling overhead. The width-47 single model is close in allocated
parameters, not compute. Measured train and inference times are per-run
wall times obtained with five co-scheduled workers (one deterministic
Torch thread per worker), so contention prevents using them as clean
hardware-independent speed comparisons. The host exposed nine logical
CPUs on an Intel Xeon Platinum 8573C. Runtime versions, inference seconds,
per-process peak RSS (cumulative across seeds run by that process) and
actual active-member budgets are in the receipts.

## Paired contrasts and uncertainty

The contrasts below are cooperative minus comparator nMAE in percentage
points; negative favours cooperation. Each interval is a 95% percentile
moving-block bootstrap interval conditional on these ten fitted seed pairs
and the eligible calendar. All four contrasts use the same noncircular
calendar-block draws within a block-length setting. The 731-day calendar
includes rejected dates as missing; resampling does not join disjoint
eligible origins, and means exclude rejection records. Blocks are sampled
with replacement, concatenated and truncated to the calendar duration.
There are 2,000 replicates at each of 28 days (primary), 7 and 56 days.
Secondary contrast intervals are descriptive without multiplicity adjustment.

| Comparator | Mean difference (pp) | 28-day 95% CI (pp) | 7-day CI | 56-day CI | Seed SD (pp) | Coop wins |
| --- | ---: | --- | --- | --- | ---: | ---: |
| Independent pair | -0.0631 | [-0.0848, -0.0495] | [-0.0793, -0.0464] | [-0.0886, -0.0500] | 0.1859 | 6/10 |
| Compute-matched independent pair | +0.1055 | [+0.0604, +0.1479] | [+0.0711, +0.1473] | [+0.0614, +0.1385] | 0.3557 | 3/10 |
| Joint fusion | +0.0256 | [+0.0062, +0.0439] | [+0.0076, +0.0447] | [+0.0052, +0.0410] | 0.3716 | 4/10 |
| Ridge (alpha 1) | +2.4355 | [+1.9597, +2.7623] | [+2.1619, +2.7223] | [+1.8493, +2.7501] | 0.2185 | 0/10 |


**Interpretation.** Cooperative training reduced the equal-update
independent nMAE by 0.0631 percentage points (about 1.02% relative),
but the seed-level difference had a much larger 0.1859 pp SD and
cooperation was better in only six of ten seeds. The conditional temporal
interval excludes zero at every block length; it does not integrate
uncertainty about future training seeds. At approximately equal estimated
training compute, cooperation was worse by 0.1055 pp and better in only
three seeds. Joint fusion had a small lower average error. All CNNs
underperformed the weekly seasonal naive baseline, and ridge gave the
lowest overall error (3.7128% versus cooperative 6.1483%). Ridge achieved
32.0% skill relative to weekly naive under the nMAE metric. These results
support a small sample-conditional equal-update effect of feature exchange,
not an efficiency or superiority claim.

## Country and season diagnostics

Country-specific normalized errors below are seed means (percent).
They are descriptive; no subgroup-specific inferential claim is made.

| Model | FR | ES | IT | DE |
| --- | ---: | ---: | ---: | ---: |
| Weekly seasonal naive | 6.438% | 4.674% | 6.128% | 4.592% |
| Ridge (alpha 1) | 2.788% | 3.904% | 3.765% | 4.395% |
| Independent pair | 6.171% | 5.936% | 6.801% | 5.938% |
| Cooperative pair | 6.070% | 5.900% | 6.721% | 5.902% |
| Joint fusion | 5.977% | 5.896% | 6.778% | 5.839% |
| Compute-matched independent pair | 6.020% | 5.779% | 6.621% | 5.751% |


| Model | DJF (172 days) | MAM (175) | JJA (184) | SON (174) |
| --- | ---: | ---: | ---: | ---: |
| Weekly seasonal naive | 7.377% | 5.346% | 4.868% | 4.298% |
| Ridge (alpha 1) | 3.394% | 3.983% | 4.553% | 2.869% |
| Independent pair | 7.121% | 5.820% | 6.514% | 5.385% |
| Cooperative pair | 7.077% | 5.764% | 6.466% | 5.281% |
| Joint fusion | 7.035% | 5.726% | 6.475% | 5.247% |
| Compute-matched independent pair | 6.981% | 5.667% | 6.397% | 5.119% |


The cooperative mean was lower than the independent mean in each of
the four countries and seasons, but the compute-matched independent
mean was lower than cooperation in each subgroup. The machine-readable
report also includes country MAE and mean seed RMSE in MW, 24-hour lead
profile nMAE, season counts, all seed differences and weekly-naive skill.

## Reproduction and limits

The [confirmation results](confirmation-results.json) bind the report to
the frozen plan, analysis implementation and SHA-256 identities of all 22
[evidence files](evidence/confirmation/). Each seed receipt contains run
metrics, predicted-array digests and compute diagnostics; its CSV contains
the complete paired daily losses for all seven models at round-trip
precision. The separate deterministic baseline CSV has identical dates.
These are derived error data, not raw load or model checkpoints. CI
reconstructs the report from the evidence without fetching external
observations or fitting real-data models.

From the repository root, recompute the full report without raw data:

```bash
poetry sync --extras cnn
study=studies/machine-learning/cooperative-deepnet-load-forecasting
poetry run python "$study/confirmation_analysis.py" \
  --evidence "$study/evidence/confirmation" \
  --output "$study/artifacts/confirmation-analysis-replay.json"
```

For a fresh real-data replication, materialise the pinned data using the
existing SDK procedure described in [DATA-BASELINES.md](DATA-BASELINES.md),
install the locked CPU extras and use a new output directory:

```bash
poetry sync --extras platform --extras cnn
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  poetry run python "$study/confirmation.py" \
  --output "$study/artifacts/confirmation-replay" --workers 5
```

The runner intentionally requires the validated prediction hashes before
test scoring; differences in CPU kernels or software versions can cause
bitwise replay failure even if predictions are numerically similar.
Timing and memory receipts are environment dependent. The ten-epoch
budget does not demonstrate convergence and the validation sweep has only
two tuning seeds. The dataset is a retrospective snapshot, not an
availability-time backtest; missing origins are excluded rather than
imputed and there is no completed observation-delay sensitivity. The
bootstrap is conditional on the fitted models and period, uses moving
noncircular blocks and may not capture regime change or training
randomness. The study is a Co-DeepNet-inspired adaptation, not a full
replication or a universal comparison of neural versus linear models.
Any future architecture or dataset tuning based on these results is
exploratory; a new independent test period would be needed to confirm it.

[Publication figures](FIGURES.md) are ready. Next: a standalone Medium
manuscript representing the positive equal-update effect and negative
compute-adjusted result with equal prominence.

