# Do cooperative neural networks improve electricity load forecasts?

Status: **2024–2025 frozen confirmation and publication figures completed**. This empirical study is
a Co-DeepNet-inspired adaptation, not a faithful replication of an epigenetic
clock. See [data and baselines](DATA-BASELINES.md), [validation results](VALIDATION.md),
and [held-out confirmation](CONFIRMATION.md).

## Motivation and scope

Jaddi et al. (2025), [Co-DeepNet: A Cooperative Convolutional Neural Network for
DNA Methylation-Based Age Prediction](https://doi.org/10.1049/cit2.70026), study
two CNNs whose active training periods alternate, with learned feature maps
transferred to the receiving network. Their application is age regression and
their full method also uses genetic optimisation. This study adapts the
cooperation mechanism to temporal convolutional regression, without the
genetic optimiser. It does not claim that their original results generalise.

The real problem is forecasting the next 24 hourly electricity-load values
for France, Spain, Italy and Germany. Accurate demand profiles are useful for
grid planning, but this experiment is a historical forecast simulation, not
an operator's production forecasting system.

## Registered data and release gate

Use the existing [Energy-Charts 2016–2025 registry snapshot](https://github.com/DiogoRibeiro7/data/tree/main/datasets/energy-charts-public-power-fr-es-it-de-2016-2025-2026-12-07).
Its metadata declares 40 source files (four countries by ten years),
downloaded on 2026-12-07, with individual SHA-256 identities. The registry
records CC BY 4.0 as the default licence, subject to each response's licence
field. The data are from Fraunhofer ISE. The registry's immutable upstream
consumer contract is
[here](https://github.com/DiogoRibeiro7/Medium-Blog/blob/6332dd620cbca906947307a693409a5c122ad575/data_sources/peak-demand-temperature.json).

The authoritative file metadata blob observed at protocol definition was
`13cf887d9c72c2fc31aacb8799746f8e4c8f6b1b` (Git object identity, not a
dataset checksum). The [canonical raw contract](raw-contract.json) pins the registry commit and
all 40 file identities. The [data gate](DATA-BASELINES.md) records independent
byte verification and real-data validation benchmarks; the canonical and offline
SDK replays have reproduced the evidence exactly. No live API acquisition
belongs in this lab. Do not equate catalogue presence with verified cache availability.

Audit the load series name and units (expected MW), timestamp interval
semantics, changing source cadence, missing/duplicate timestamps, per-response
licences, country coverage and year-boundary overlap. Convert interval starts
to UTC, time-weight average complete sub-hourly intervals to hourly MW and
retain missing hours as missing; reject ambiguous overlaps or unknown
cadence. Do not sum power or forward-fill across gaps. Record exclusions per
country and year. If the expected load is not consistently available, stop
and revise the protocol before any test evaluation.

## Forecast protocol

- Unit: one 00:00 UTC origin with four country load vectors, one per hour.
- Predict the 24 hourly mean MW values for the UTC day starting at that origin;
  use only the 168 hourly observations immediately before the origin plus
  deterministic calendar features known at the origin (hour, weekday, season).
- This assumes retrospectively observed load is available immediately at the
  interval end. The retrospective snapshot can contain revisions; it cannot establish
  what load values were available in real time. Exclude generation, realised
  future weather, operator forecasts and other future observations from inputs.
  Audit a one-hour observation-delay sensitivity before claiming operational
  usefulness. This is not a market gate-closure/day-ahead auction forecast.
- Train origins: 2016-01-01 through 2021-12-31; validation: 2022-01-01 through
  2023-12-31; final test: 2024-01-01 through 2025-12-31, all UTC.
  Drop incomplete windows; targets must stay within the respective split.
  Historical windows may cross an earlier split boundary. No random split.
- Fit per-country normalisation and all other preprocessing only on training
  data. Validation alone selects settings. Freeze all choices before test
  evaluation. Use identical complete origins across all models and seeds,
  and publish retained/excluded counts, including gaps and boundary losses.
- The initial `windows.py` module expects already-normalised-in-time hourly
  series (not standardised load); it builds forecast days without fetching
  data and supplies seasonal baselines and a per-origin loss function.
- Main evaluation is a fixed fitted model on the holdout using newly observed
  histories, not retraining on test targets. This assesses forecast stability
  over time rather than causal effects or genuine prospective deployment.

## Model design and controls

Use the opt-in locked CPU PyTorch environment specified in the
[model contract](MODEL-CONTRACT.md). Use identical input features for every
learned model. The network backbone is a 1D temporal CNN (time as the
convolution axis, countries as channels), followed by pooled embeddings and a
direct 24 x 4 regression head. The comparison includes:

| Model | Purpose |
| --- | --- |
| Daily and weekly seasonal naive | Strong load-specific reference |
| Ridge on the same histories and calendar features | Linear benchmark |
| Single CNN | Test whether a pair adds value |
| Two independent CNNs with mean prediction | Main comparator |
| Alternating CNN pair with no exchanged features | Isolate training schedule |
| Alternating CNN pair with exchanged frozen embeddings | Main intervention |
| Jointly trained feature-fusion pair | Separate alternating updates from fusion |

For the cooperative pair, let each CNN produce an embedding h_i(x) from the
same forecast history. In an active block, predict from the concatenated
active embedding and the inactive partner embedding on the same input.
Keep the inactive encoder and head frozen, compute its embedding in
evaluation mode without gradient tracking, and train only the active network
and its regression head. Swap active roles after a fixed epoch block.
Never transfer features derived from future target values or from a different
forecast origin. At inference, evaluate both heads using both encoders and
average predictions. The initial weights, seed pairing, input windows and
loss must be comparable. Missing partner features in the no-exchange
ablation are explicitly zeroed; the head shape and schedule otherwise match.

This is a Co-DeepNet-inspired adaptation, not the original paper's exact
architecture. Before the experiment, document the exact CNN tensor shapes,
feature fusion, optimizer, step counts, initialization and stopping policy.
Choose the block length and shared architecture on validation only by a
fixed and equally allocated trial budget; log every run. Compare matched
parameter counts and optimizer update budgets, including a wider single
CNN sensitivity. Partner forward passes raise cost even when frozen, so
also report actual training/inference wall time, hardware, peak memory and
estimated compute; include a compute-matched independent-pair sensitivity
if costs differ materially. Do not interpret equal epochs as equal compute.

## Estimand and uncertainty

The primary score is the mean absolute forecast error normalized by the
training-period mean absolute MW of each country, averaged equally over
countries, forecast hours and test origins. Report absolute country-level
MAE in MW, RMSE, errors by horizon, season and country, and seasonal-baseline
skill as secondary diagnostics. No normalization uses holdout outcomes.

Primary contrast: cooperative minus independent ensemble test loss. Lower
is better; a negative difference favours the cooperative variant. Use ten
preselected paired seeds (0 through 9). Report seed-level contrasts and
the mean across seeds. Resample paired daily test losses in contiguous
28-day moving blocks (sensitivity: 7 and 56 days, 2,000 replicates), jointly
across countries and methods; keep seed variability separate from temporal
sampling uncertainty. The main interval is for the mean-over-seeds paired
contrast conditional on the fitted models and observed evaluation period.
Check whether the sign and effect size remain meaningful across countries
and seasons. Do not claim universal superiority from a single dataset or
many exploratory subgroups. Report null or negative findings as readily as
positive findings.

## Delivery sequence

1. Design and leakage-safe window tests.
2. **Data verification and validation baselines:** registry bytes verified,
   coverage and naive/ridge results recorded; full canonical and offline SDK replays verified.
3. **CPU model contract:** PyTorch implementations, freeze behaviour, gradient
   isolation, shape checks, deterministic seeds and matched active-epoch tests.
   See [model contract](MODEL-CONTRACT.md); real-data budget receipts are in the
   [validation evidence](validation-results.json).
4. **Validation and confirmation:** 28 real-data validation runs completed,
   [configuration frozen](confirmation-plan.json); 70 held-out neural runs
   and paired uncertainty with ten confirmation seeds completed. See
   [confirmation results](CONFIRMATION.md).
5. **Publication figures completed:** [eight figure pairs and captions](FIGURES.md),
   including a hash-verified illustrative forecast. Next: use the reviewed
   evidence and figures in a standalone Medium manuscript in the private
   editorial repository.

No numerical claim about the cooperative architecture is made before
completion of steps 2–4. A change to this design after seeing holdout
outcomes must be identified as exploratory rather than confirmatory.

## Initial tests

From the repository root, run:

    python -m unittest discover -s tests -p 'test_cooperative_deepnet_windows.py'

The tests use only synthetic, explicitly constructed hourly panels. They
test the window contract and loss, not the accuracy of neural networks.

