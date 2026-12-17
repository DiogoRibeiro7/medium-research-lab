# Conservative neural heat-flux stencils for wall thermal dynamics

## Research design

Can a small neural network improve the local constitutive law in a classical
two-mass thermal model? The population represented here is one experimental
wall under one recurring environmental-chamber temperature cycle. The dataset
has 864 observations at five-minute intervals, 20–23 April 2012. Measured
inputs are indoor/outdoor boundary temperatures (°C); the outcomes are signed
heat fluxes on both faces (W/m²). Internal cell temperatures are latent.

Use the first 576 observations (two days) for parameter estimation and the
last 288 (one day) for evaluation. At prediction time, actual recorded boundary
temperatures are prescribed. No held-out flux observation is used to update
the fitted state or parameters. This is conditional prediction, not a forecast
of unknown weather. The previous day's measured flux at the corresponding time
is the simplest baseline; it uses only the second training day.

## Model

For two effective thermal capacities C₁, C₂, and three local conductances G:

```
C₁ dx/dt = q₀ − q₁
C₂ dy/dt = q₁ − q₂
q(TL, TR; G) = G (TL − TR) exp(zθ)
```

The multiplier zθ has two tanh hidden units whose inputs are the symmetric
mean temperature and smoothed absolute difference, scaled by 5 °C. Both models
use a shared internal flux and conserve energy at the discrete balance level;
positive conductances enforce passive heat flow. The classical model sets zθ
identically to zero. This is an inverse system-identification adaptation of
neural stencil emulation, not a direct few-shot emulator trained on simulator
operator labels. The primary numerical objective is bounded nonlinear least
squares using the two training flux channels scaled by their respective training
standard deviations. The neural model starts from the calibrated classical
model with a fixed small, nonzero neural initialisation and an L2 penalty
0.02 times the number of training rows. Both integrate with five 60-second
forward-Euler substeps per observation interval, linearly interpolating boundary
inputs. Parameter bounds and initialisation are in `analysis.py`.

Report per-face MAE, RMSE and signed bias on the held-out day. This design was
first explored in a preliminary local prototype; the test interval is not a
fresh blind validation sample. Do not select architecture or regularisation
according to this test result. A secondary sensitivity analysis and validation
on independent walls/forcing regimes would be necessary for stronger claims.

## Data and offline execution

`inputs.json` pins the merged [registry record](https://github.com/DiogoRibeiro7/data/blob/6f4143c138907f7dfaa6bcd68c574b8978cd2841/external/ucl-tcwall-heat-transfer/metadata.yaml)
and the [platform importer](https://github.com/DiogoRibeiro7/data-platform-lab/blob/e180aefe6304068c46e566b46503e9822b49642b/docs/tcwall-raw-cache.md).
Prepare the verified shared cache separately through that importer. The study
uses `Cache.resolve(..., policy="offline")` from the existing SDK and verifies
source bytes and schema again before running. No data downloads occur here.
The CSV's redistribution rights are unresolved; keep the cache private and do
not commit raw observations, per-sample predictions or figures with underlying
individual measurements until the publication rights are reviewed.

From the research repository root:

```bash
poetry sync --extras platform --extras science
poetry run pytest -q tests/test_neural_stencil_heat_transfer.py
poetry run python studies/energy/neural-stencil-heat-transfer/analysis.py --output-dir ../tcwall-run
```

Use a new output directory outside the checkout. The aggregate results and
input/configuration/code fingerprints and numerical-library versions are in
`results.json`. The shared runner's `article-data-v1` contract currently covers
curated tables, not this external raw source; this study uses an explicit raw
pin and standalone CLI rather than mislabelling the source as canonical or
synthetic. The committed aggregate evidence is in [publication/](publication/). The
primary run was replayed twice with byte-identical JSON under Python 3.12.16,
NumPy 2.4.6 and SciPy 1.17.1. The sensitivity grid uses the same split and
training-only estimation; it was evaluated twice with identical numerical
rows. Use the same numerical environment and a verified private cache to
reproduce the results:

```bash
poetry sync --extras platform --extras science --extras figures
poetry run python studies/energy/neural-stencil-heat-transfer/sensitivity.py --primary ../tcwall-run/results.json --output ../tcwall-run/sensitivity.json
mkdir ../tcwall-run/figures
poetry run python studies/energy/neural-stencil-heat-transfer/figures.py --primary ../tcwall-run/results.json --sensitivity ../tcwall-run/sensitivity.json --output-dir ../tcwall-run/figures
```

Figures require Matplotlib 3.11.2 (the locked version); use the figure metadata
for the Medium caption and both PNG/PDF versions. The committed files contain
aggregate model performance and fitted parameters only.

## Results

Held-out RMSE (W/m²); lower is better:

| Model | Indoor | Outdoor |
| --- | ---: | ---: |
| Previous day | 0.170341 | 1.060816 |
| Classical | 0.334750 | 1.325582 |
| Neural (primary λ = 0.02) | 0.334750 | 1.325589 |

The primary neural closure is almost exactly classical: because each tanh
unit is bounded by one, the learned exponential multiplier is bounded
globally by 0.999777 and 1.000223. This is a bound relative to the neural
model's own learned conductance, not an observed range of heat fluxes.
Both thermal models lose to the previous-day baseline on both faces.

The exploratory fixed grid of λ = 0, 0.0001, 0.001, 0.02 and 0.1
produced converged fits within the same 100-evaluation budget. Without
regularisation, the indoor RMSE is 0.327782 (2.08% below classical)
and the outdoor RMSE is 1.323663 (0.14% below classical). Neither gain
surpasses the previous-day baseline. The unregularised model's multiplier
bound is much wider; this bound alone does not establish a physically
meaningful nonlinear response. The inspected holdout cannot support
selection of a different penalty or establish generalisation.

- [Primary aggregate results](publication/results.json)
- [Regularisation diagnostic](publication/sensitivity.json)
- [Holdout comparison](publication/figures/holdout-benchmark/medium.png)
- [Sensitivity comparison](publication/figures/regularisation-sensitivity/medium.png)

## Limitations

The neural model is regularised towards the linear model and may learn no
substantial correction. The single chronological holdout cannot establish
performance under different boundary regimes or wall compositions; the two
latent states and inferred effective parameters are not validated internal
measurements. The method is not a guarantee of convergence, physical validity
of all learned parameters, or computational acceleration. A direct NSE
experiment would require a separately defined fine-grid simulator with labelled
local stencil fluxes and evaluation on distinct operating conditions.

References: [Jantre et al. (2026)](https://doi.org/10.1088/2632-2153/ae94e0),
[Gori et al. (2017)](https://doi.org/10.1016/j.enbuild.2016.10.043),
[Marincioni and Altamirano (2016), source dataset](https://discovery.ucl.ac.uk/id/eprint/1527422/).
