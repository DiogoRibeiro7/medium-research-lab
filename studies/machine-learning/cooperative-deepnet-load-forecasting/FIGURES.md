# Publication figures

The research phase is complete. These eight figures use the frozen
[confirmation results](confirmation-results.json), the study's model
contract, and one verified illustrative forecast. The entire pack follows
the shared [UltraPlot house style](../../../src/medium_research/visualisation.py):
1440-pixel Medium PNGs with titles and vector print PDFs at 117 mm width
without titles. Every figure has a caption, alt text, data-kind designation
and source in its `figure.json`.

| Figure | Medium | Print | Content |
| --- | --- | --- | --- |
| 1. Alternating feature exchange | [PNG](figures/alternating-feature-exchange/medium.png) | [PDF](figures/alternating-feature-exchange/print.pdf) | Conceptual adapted architecture; frozen partner and active member |
| 2. Held-out benchmark | [PNG](figures/heldout-benchmark/medium.png) | [PDF](figures/heldout-benchmark/print.pdf) | All ten methods; zero-based nMAE |
| 3. Paired block contrasts | [PNG](figures/paired-block-contrasts/medium.png) | [PDF](figures/paired-block-contrasts/print.pdf) | All four contrasts; 7-, 28- and 56-day intervals |
| 4. Paired seed effects | [PNG](figures/paired-seed-effects/medium.png) | [PDF](figures/paired-seed-effects/print.pdf) | Ten paired seed differences and their means |
| 5. Accuracy versus compute | [PNG](figures/accuracy-compute-tradeoff/medium.png) | [PDF](figures/accuracy-compute-tradeoff/print.pdf) | CNN MAC proxy and accuracy-only baseline references |
| 6. Country and season | [PNG](figures/country-season-diagnostics/medium.png) | [PDF](figures/country-season-diagnostics/print.pdf) | Descriptive normalized error by group |
| 7. Hourly error profile | [PNG](figures/hourly-error-profile/medium.png) | [PDF](figures/hourly-error-profile/print.pdf) | Error by UTC forecast hour |
| 8. Illustrative day | [PNG](figures/illustrative-day-forecast/medium.png) | [PDF](figures/illustrative-day-forecast/print.pdf) | Observed and frozen forecast load in GW, 1 January 2024 |

The key editorial distinction is between the small equal-update advantage
and the reversal at approximately matched estimated compute. Figures 2, 3,
4 and 5 should remain together in the article. The temporal percentile
intervals in Figure 3 are conditional on the fitted seeds, not intervals
over future training randomness. Seed dispersion in Figure 4 is descriptive.
Figures 6 and 7 are descriptive subgroup and lead-time diagnostics; no
subgroup or pointwise significance is claimed.

## Illustrative forecast provenance

The first eligible origin (2024-01-01 00:00 UTC) and seed 0 were selected
without reference to any error column. No new settings or performance
analysis were introduced. The two neural models were replayed on the
existing pinned data with the exact frozen settings. Both **entire-test
prediction SHA-256 digests matched** the seed-0 confirmation receipts, and
all 705 daily losses for each forecast and ridge matched the saved losses
to absolute tolerance 1e-12. The
[example excerpt](evidence/example-forecast.json) stores only the 24 x 4
hourly observed means and three model forecasts, not the original source
files, full prediction arrays or model weights. Figure 8 independently
recomputes the displayed origin's loss against the original receipts.
New Year's Day is illustrative, not necessarily representative.

Source: Fraunhofer ISE Energy-Charts, CC BY 4.0 subject to each source
response's terms; the exact snapshot and response identity are in the
[raw contract](raw-contract.json) and [data audit](DATA-BASELINES.md).
Derived hourly mean load is expressed in GW in Figure 8; each panel has
its own vertical axis.

## Re-render offline

From repository root, use the existing lock and shared exporter:

```bash
poetry sync --extras cnn --extras figures
study=studies/machine-learning/cooperative-deepnet-load-forecasting
PYTHONPATH=src MPLBACKEND=Agg poetry run python "$study/publication_figures.py" \
  --output "$study/artifacts/publication-figures-replay"
```

Rendering the full figure pack needs no raw loads, training or network
access once the locked dependencies are installed. The renderer verifies
the plan, confirmation implementation and all paired evidence file hashes,
and checks the example's forecast identities and daily errors. It refuses to
overwrite an output directory. The [manifest](figures/manifest.json) binds
the 24 figure artifacts to the confirmation report, example excerpt,
renderer, shared exporter and plotting versions. Graphics may vary in exact
bytes with fonts and renderers on another host; preserve committed release
assets and check data, units, labels and profile dimensions on regeneration.

To independently regenerate **only the example receipt**, materialise the
pinned source files with the existing data-platform SDK
([DATA-BASELINES.md](DATA-BASELINES.md)), install the locked CPU extras and
use a fresh output path:

```bash
poetry sync --extras platform --extras cnn
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  poetry run python "$study/replay_example.py" \
  --output "$study/artifacts/example-forecast-replay.json"
```

The example replay fails closed if any full-test neural prediction digest
or paired loss differs. It does not choose a new example to work around a
numerical mismatch. The same shared CI job verifies the figure receipt,
all figure metadata and a fresh offline render; no new workflow or real-data
training is needed in pull requests.

Next: the standalone Medium manuscript in the private editorial repository,
using these reviewed figures and the confirmed study as its evidence.
