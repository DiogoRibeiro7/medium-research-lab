# Real-data validation and confirmation freeze

The platform replay and the CPU neural validation sweep have completed.
At the time of this validation freeze, the final 2024–2025 holdout had not
been scored. The subsequent frozen evaluation is documented in
[CONFIRMATION.md](CONFIRMATION.md).

## Data-platform replay

The released access SDK v0.4.0 materialised all 40 canonical objects from
the exact registry commit with byte and checksum verification, using the
explicit registry transport (not Energy-Charts' live API). It then
materialised the same contract into a fresh workspace through the offline
policy with 40 cache hits. See [data-replay.json](data-replay.json),
the [registry receipt](evidence/sdk-registry-receipt.json), and the
[offline cache receipt](evidence/sdk-cache-receipt.json).

The two Python raw-to-baseline outputs were byte-identical.
Every audited source-file field, training/validation origin count, country
scale, candidate ridge penalty and reported baseline metric matched the
previously checked evidence exactly; zero maximum numerical difference.
The [full replay output](evidence/baseline-replay.json) is preserved once.

## Prespecified validation sweep

The [validation plan](validation-plan.json) was written before the first
neural run. Two distinct tuning seeds (100 and 101) and widths 16 and 24
were used, with cooperative block lengths of one or four epochs. A
non-alternating schedule has no block-length hyperparameter and is reused
across those candidates. The alternating-zero control used block length
four and was required to reproduce the independent prediction hash for
each width and seed, which it did on the actual data.

Training used fixed Adam learning rate 0.001, batch size 64, ten active
epochs per member, and the same 1,947 complete training origins and 648
complete validation origins as the ridge baseline; every member received
310 optimizer updates. Joint fusion updates both members in one optimizer
call per batch. Only the train partition supplied normalization scales.
The short, fixed budget is not a claim that the CNNs converged. The number
of effective hyperparameters differs between cooperative and non-alternating
methods; this bounded experiment does not exhaust each model's tuning space.

The width/block selector minimized the equally weighted mean validation
MAE of the independent and cooperative pair over the two tuning seeds.
It did not choose each architecture's width separately.

| Encoder width | Block length | Pooled primary-pair validation nMAE |
| ---: | ---: | ---: |
| 16 | 1 | 6.1657% |
| 16 | 4 | 6.1720% |
| 24 | 1 | 5.9903% |
| 24 | 4 | 6.2039% |

The shared selection was **width 24, block length 1**, embedding 32 and
head width 64. The near-parameter-matched wider single CNN used width 47
(65,443 parameters versus 66,256 for the pair). The compute-matched
independent pair used 14 active epochs per member, or 434 updates each.
This is the ceiling of the cooperative budget using an explicit approximate
layer MAC model, not an exact FLOP or elapsed-time match. The wider single
is a parameter sensitivity, not a compute-matched sensitivity.

## Validation results

All neural entries are means over the two tuning seeds at the selected
configuration, not independent test estimates. Errors are normalized by
the training-country mean MW and averaged equally over countries, hours
and origins; they are not MAPE. Lower is better.

| Model | Validation nMAE | Training MAC proxy (billions) | Mean training seconds |
| --- | ---: | ---: | ---: |
| Daily seasonal naive | 6.6763% | — | — |
| Weekly seasonal naive | 5.4964% | — | — |
| Ridge (alpha 1) | 2.7058% | — | — |
| Single CNN | 6.1113% | 62.79 | 4.21 |
| Independent pair | 5.9964% | 125.57 | 8.49 |
| Alternating zero-transfer pair | 5.9964% | 125.57 | 10.43 |
| Cooperative pair | 5.9842% | 167.02 | 12.38 |
| Joint-fusion pair | 5.9455% | 125.57 | 8.28 |
| Wider single CNN | 6.1193% | 228.45 | 6.99 |
| Compute-matched independent pair | 5.7173% | 175.80 | 10.91 |

The cooperative minus equal-update independent validation differences were
-0.1003 and +0.0758 percentage points for seeds 100 and 101, respectively.
The mean was -0.0122 percentage points, a very small and seed-dependent
difference. Cooperation used about 33.0% more estimated training MACs
and more wall time. The 14-epoch independent sensitivity used about 5.3%
more MACs than cooperation by construction (integer-epoch rounding), yet
had lower validation error for both tuning seeds: cooperative minus
compute-matched independent differences of +0.2243 and +0.3094 percentage
points. Joint fusion was also slightly better on average.

The ridge baseline was markedly stronger than all CNNs at this bounded
budget, and even the weekly naive baseline outperformed the neural variants
on average. These validation-selected results suggest no convincing
cooperation advantage so far. They do not establish that the architecture
cannot benefit from longer training, other hyperparameters, or another
forecasting problem. No test-performance or significance claim is made.

All 24 tuning runs and four sensitivity runs (28 total) are preserved in
[validation-results.json](validation-results.json), including source/plan/
implementation SHA-256 identities, per-run and country-specific error
metrics, member update counts, prediction digests, measured CPU train and
inference time, and approximate training and inference MACs. For joint
fusion the recorded final-epoch member losses both contain the mean joint
head loss, not independently measured head losses. Training durations are
hardware-dependent and include scheduling overhead; one process-peak RSS is
reported, not model-specific peak memory. Total measured training time was
about 204 seconds (Python 3.12.16, NumPy 2.4.6, PyTorch 2.8.0+cpu, one
Torch thread). No intermediate model weights or raw input observations are
committed.

## Replay commands

Prepare the immutable inputs via the existing platform as documented in
[DATA-BASELINES.md](DATA-BASELINES.md). Install the locked platform and
CNN extras from repository root:

```bash
poetry sync --extras platform --extras cnn
study=studies/machine-learning/cooperative-deepnet-load-forecasting
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  poetry run python "$study/training.py" --output "$study/artifacts/validation-replay.json"
```

The runner refuses overwriting an existing report. Compare model/settings,
update counts, prediction digests on the same deterministic runtime and
numeric metrics with the committed evidence; timing and host measurements
are not expected to be byte-identical. CI verifies the code and synthetic
model/runner contracts and the committed replay receipts without acquiring
real data or executing the full benchmark.

## Freeze before final test

The [confirmation plan](confirmation-plan.json) ties the selected architecture,
update budgets, controls, baseline alpha and the ten original confirmation
seeds 0–9 to the exact validation evidence hash. Fit only on 2016–2021,
evaluate 2024–2025 with the fixed models and matched common origins, and
publish paired differences and moving calendar-block bootstrap uncertainty
with 28 days (7 and 56 day sensitivities). The two tuning seeds are not
used for confirmation. Retain the train-only scaling, same information set
and forbidden test-dependent tuning. The later [confirmation report](CONFIRMATION.md) records the evaluation
under this unchanged plan.
