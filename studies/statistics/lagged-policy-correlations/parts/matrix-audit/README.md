# Matrix audit: what a lagged correlation matrix measures

Analysis for the single part of the `lagged-policy-correlations` study. The design
is recorded in the [study README](../../README.md) and was committed before the
unemployment and debt snapshot was acquired.

## Inputs

Five Eurostat tables from three registry snapshots, curated by the data platform
without changes into the `eu-fiscal-cycle` Silver namespace (registry commit
`0feb04e816f65dcb19d7b861a451e0d0ef6242a9`):

- `eu-fiscal-cycle.gov_10a_main` (alias `government`) and
  `eu-fiscal-cycle.nama_10_gdp` (`growth`), from
  `eurostat-government-spending-gdp-2026-11-28`
- `eu-fiscal-cycle.prc_hicp_aind` (`prices`), from
  `eurostat-debt-adjustment-incidence-2026-12-01`
- `eu-fiscal-cycle.lfsa_urgan` (`unemployment`) and
  `eu-fiscal-cycle.gov_10dd_edpt1` (`debt`), from
  `eurostat-unemployment-gross-debt-2026-12-08`

`article-data.json` pins each table by catalogue and Parquet SHA-256 and names the
columns read. The runner resolves the contract offline through the platform SDK,
which verifies every byte, and passes the report to the analysis with `--inputs`.
Each variable in `config.json` names its table alias and the filters that select it.
The panel built from these tables is identical, value by value and break flag by
break flag, to the one the provisional run built from the raw registry files.

## Run

Install the platform and figure extras, make sure the five pinned tables are in the
SDK cache (resolve the contract once from the archive with the platform CLI), commit
the study files, then from the repository root:

    poetry run medium-research run \
        --spec studies/statistics/lagged-policy-correlations/parts/matrix-audit/run.json \
        --destination ../lagged-policy-correlations-run --timeout 900
    poetry run medium-research reproduce \
        --spec studies/statistics/lagged-policy-correlations/parts/matrix-audit/run.json \
        --destination ../lagged-policy-correlations-replay --timeout 900 \
        --expected ../lagged-policy-correlations-run/manifest.json

The seed is 20261208 (declared in `run.json`). The run takes about two minutes on one
core (499 AR-sieve surrogates for each of 27 countries and three transformations), so
the default 60-second limit is raised. A replay must give a byte-identical manifest.

## Outputs

- `results/estimates.json`: every number reported, by method.
- `results/surviving_cells.csv`: the 315 unique cells under three versions
  (raw levels, raw changes and the final prewhitened, year-demeaned changes),
  with mean correlation, panel z, p-value, Benjamini-Hochberg decision and the
  direction in which the cell reads.
- `figures/<id>/`: Medium PNG, print PDF and metadata for eleven figures.

Display equations are rendered from `equations-input.json` with
`python -m medium_research.equations`.

## Publication assets

`publication/` holds the reviewed outputs used by the manuscript: the eleven Medium
PNGs with their metadata, the eight equation PNGs with `equations.json`, and the two
results files. Print PDFs are not committed; the run regenerates them. The run's
manifest is kept next to them as `publication/run-manifest.json`.

## Status

Run and replay under the runner at source commit
`42c975787d460c858415c44d4c14f9ca7291ef39`, with byte-identical manifests. The
handoff's `publication.json` has SHA-256
`99fd3943d71cffcb48084b6bd034a3888ded006902f597bd86bdd066c8c6bfa9`. Every number
and the CSV are identical to the provisional run, and the figures are identical
pixel for pixel. Only the provenance block of `estimates.json` changed: it now
records the contract and the five table pins instead of the raw file digests.

The pins in `article-data.json` are the published identities. The control plane published
the `eu-fiscal-cycle` job on 9 December 2026 (run 48376430245, push of its PR 43 at
`aec16ab`). The hosted curation manifest
`3010d043d932298fdb725924c996a3cd02904c0607519d3c7bc26360efa30368` and all five Parquet
SHA-256 values, with their row counts, equal the pins, and the publish step accepts a
catalogue only when it equals the preview `c6ba6c2c…` that the same engine gives for these
inputs. The run and replay above therefore read the published bytes.
