# Logs, metrics and traces: a service-localisation ablation

Companion experiment for *Beyond the Three Pillars of Observability: A Data
Scientist's Perspective on Logs, Metrics and Traces*.

## Data

Use RE2-OB from the author-distributed [RCAEval dataset](https://huggingface.co/datasets/phamquiluan/RCAEval)
(Pham et al., WWW 2025 companion proceedings, [data DOI](https://doi.org/10.5281/zenodo.14590730),
MIT). The [data registry record](https://github.com/DiogoRibeiro7/data/tree/4ff32aaf1c260a22d3cbee9c7e56b839f2be7c29/external/rcaeval-microservice-telemetry)
pins the author-maintained Parquet distribution. [Preparation PR #233](https://github.com/DiogoRibeiro7/data-platform-lab/pull/233)
generated six compact, injection-aligned tables. The successful [full-cohort
run](https://github.com/DiogoRibeiro7/data-platform-lab/actions/runs/51644418759)
processed 90 controlled cases, 15,053,223 log rows and 34,461,235 span
rows. All six file sizes and SHA-256 digests match the pinned manifest.
The compact tables contain 428,655 rows in total (90 cases and 90 labels
included). No raw messages or traces are copied here.

## Design

- Known injection time is an **oracle start**, so this is a localisation
  experiment, not incident detection. Six injected fault types, five
  affected services, three repetitions per service/fault combination.
- Baseline is [-600, 0) seconds; diagnose at 30, 120 and 300 seconds using
  the completed 30-second windows [0, cutoff). The 120-second cut is a
  convenient reporting point, not a statistically selected optimum.
- Candidate inventory is the union of services observed in the baseline
  across modalities, not the list of labelled faulty services. Names are
  retained verbatim; e.g., frontend and frontendservice are separate
  recorded identities. 12–15 candidates per case. All 90 labelled services
  occur in the inventory. All methods use the identical candidates,
  including the random-ranking reference.
- Metrics use the window means; logs use observed event counts and
  keyword-event fractions; traces use completed span counts, mean durations,
  nonzero-status fractions and directed peer-link counts at both endpoints.
  The keyword fraction is a heuristic, not validated log severity.
  No absence of events is interpreted as a zero count. No valid status
  or message denominator means no fraction.
- For each feature require at least four observed baseline windows and one
  observed diagnostic window. Compare the diagnostic median to the baseline
  median. If d is this absolute displacement, and b is the count of baseline
  observations at least d away from their median among n observations, use
  log10((n+1)/(b+1)). This bounded empirical surprise score is not a
  calibrated p-value; it has no fitted weights or label-dependent parameters.
- Average each service's three largest available feature scores (or fewer if
  fewer exist) within each modality. Absent evidence contributes zero to the
  service score, but missing observations are never filled with synthetic
  zeros. Equal-weight fusion averages all three modality scores.
  Candidate and modality coverage necessarily differ. This is a simple
  comparative baseline, not a claim about the best possible RCA algorithm.
- Score all cases. With ties, average over uniform random ordering within a
  tie group; fractional top-k values are expected hits, not fractional cases.
  If a true root is absent, count a miss. Report top-1, top-3 and MRR, and
  per-fault results. Paired 95% percentile bootstrap intervals for
  fusion-minus-single-modality use 2,000 deterministic draws of 30
  service/fault clusters, retaining all three repeats in each sampled
  cluster. Intervals are exploratory and not adjusted for multiple comparisons.

## Reproduce

Obtain the prepared directory from artifact **17792370763** of the
workflow linked above (temporary GitHub Actions artifact; it expires
2026-12-31). Or use the [pinned preparation
instructions](https://github.com/DiogoRibeiro7/data-platform-lab/blob/4b39f604c8a2ff0ab8f46df7b6e4cedf0302f4dd/docs/rcaeval-preparation.md)
to reconstruct it from the pinned upstream revision. The source-lock file
contains the exact manifest SHA-256 and six file hashes. It is not a claim
that private platform archival has already succeeded.

From this repository root, using the existing optional platform runtime:

    poetry sync --extras platform
    poetry run python studies/data-engineering/observability-root-cause/benchmark.py \
      --prepared /path/to/evidence/prepared --output /path/to/new-results

The script can also run with Python 3.11+ and PyArrow 26.0.1 alone.
If re-creating the acquisition receipt, use the explicit --regenerated
switch; all six output hashes and the preparation identity must still match.
If they do not, fail instead of silently consuming a different snapshot.
The original artifact is verified by default. Local outputs include the
four aggregate CSVs below and a full case_scores.csv for adjudication.
The committed results were generated locally from the downloaded, hash-verified
workflow artifact using PyArrow 26.0.1. No credential or network access is
required for the benchmark itself.

## Exploratory results (90 cases; 120-second cutoff)

| Method | Expected top-1 | Expected top-3 | Mean reciprocal rank |
| --- | ---: | ---: | ---: |
| Random | 7.7% | 23.0% | 0.244 |
| Logs | 6.7% | 27.1% | 0.258 |
| Metrics | 63.7% | 87.9% | 0.771 |
| Traces | 32.9% | 84.8% | 0.583 |
| Fusion | 67.2% | 92.8% | 0.801 |

See [summary](results/summary.csv), [paired contrasts](results/paired.csv),
[by fault](results/by_fault.csv) and [coverage](results/coverage.csv).
Fusion-minus-metrics top-1 is +3.5 percentage points at 120 seconds
(95% paired cluster interval -8.7 to +15.7 points). The observed improvement
does not establish superiority. Logs perform near random with this
particular feature representation; that does not make log evidence generally
unhelpful. Trace coverage is incomplete: only seven service identities have
span rows, and edges add dependency context. At 300s, 88 of 90 cases reach
the cutoff for metrics, 88 for logs and 89 for spans, using last-record time
as a coarse coverage audit (not proof of continuous sampling). All cases
remain in the denominators. The study is a single controlled testbed with
oracle injection times and limited repeated interventions. Do not generalise
to arbitrary production incidents, infer causal direction from call links,
or claim this is the optimal feature fusion technique.

The results are exploratory; no supervised model was trained, no
hyperparameters were tuned against held-out labels, and no claim of
out-of-sample predictive performance is made. Preserve the exact pinned
inputs and code when producing figures or a manuscript.

## Publication figures

The three figures below are generated from the exact aggregate evidence at
[benchmark commit `71b861d`](https://github.com/DiogoRibeiro7/medium-research-lab/tree/71b861d9185522f513b0ce11c28e9fc24337692c/studies/data-engineering/observability-root-cause).
They do not require the raw telemetry or rerunning the benchmark. The renderer
refuses different input bytes, validates all denominators and reconciles the
fault strata and paired differences with the aggregate results. Each figure
has Medium PNG, 117 mm print PDF, caption and alt text; the
[publication manifest](publication/figures/manifest.json) records source and
output hashes as well as renderer versions.

| Figure | Medium | Print | Caption and alt text |
| --- | --- | --- | --- |
| Localisation after 120 seconds | [PNG](publication/figures/localisation-at-120s/medium.png) | [PDF](publication/figures/localisation-at-120s/print.pdf) | [Metadata](publication/figures/localisation-at-120s/figure.json) |
| Paired fusion-minus-metrics intervals | [PNG](publication/figures/fusion-uncertainty/medium.png) | [PDF](publication/figures/fusion-uncertainty/print.pdf) | [Metadata](publication/figures/fusion-uncertainty/figure.json) |
| Top-1 by injected fault | [PNG](publication/figures/top1-by-fault/medium.png) | [PDF](publication/figures/top1-by-fault/print.pdf) | [Metadata](publication/figures/top1-by-fault/figure.json) |

Regenerate with the existing locked figures extra:

    poetry sync --extras figures
    PYTHONPATH=src MPLBACKEND=Agg poetry run python \
      studies/data-engineering/observability-root-cause/figures.py \
      --output-dir /path/to/new-figures

Use a new directory so prior publication evidence is never overwritten.
The 120-second and 300-second top-3 paired intervals narrowly exclude zero
at their lower ends; these are exploratory, unadjusted intervals. Top-1
intervals include zero at every horizon. Fusion does not improve every
fault stratum. Do not select only the favourable cutoffs or infer a universal
benefit from the plots. No new empirical benchmark or model tuning is
performed by figure generation.
