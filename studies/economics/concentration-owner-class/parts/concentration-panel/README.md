# Concentration panel: large firms and the owners of their own work

Analysis for the single part of the `concentration-owner-class` study. The design is
recorded in the [study README](../../README.md) and was committed before the
business statistics were acquired.

## Inputs

Nine tables curated by the data platform without changes into the
`eu-business-size-owners` Silver namespace (registry commit
`ce3b7ef13c641df0fcdd5c2447df0e64c6801325`):

- `sbs_sc_ind_r2`, `sbs_sc_con_r2`, `sbs_sc_dt_r2`, `sbs_sc_1b_se_r2` (business
  statistics by size class, 2008 to 2020), `sbs_sc_ovw` (from 2021),
  `lfsa_esgan2`, `lfsa_egan2` (Labour Force Survey) and `demo_pjanbroad`
  (population aged 15 to 64), from `eurostat-business-size-self-employment-2026-12-09`
- `ecb_ssi_concentration` (CR5 and Herfindahl index of credit institutions' total
  assets), from `ecb-banking-concentration-2026-12-09`

`article-data.json` pins each table by catalogue and Parquet SHA-256 and names the
columns read. The runner resolves the contract offline through the platform SDK,
which verifies every byte, and passes the report to the analysis with `--inputs`.
A row enters only when its value is present, as in the provider's JSON-stat files.
The inputs built from these tables are identical, value by value and flag by flag,
to the ones the provisional run built from the raw registry files.

## Run

Install the platform and figure extras, make sure the nine pinned tables are in the
SDK cache (resolve the contract once from the archive with the platform CLI), commit
the study files, then from the repository root:

    poetry run medium-research run \
        --spec studies/economics/concentration-owner-class/parts/concentration-panel/run.json \
        --destination ../concentration-owner-class-run --timeout 300
    poetry run medium-research reproduce \
        --spec studies/economics/concentration-owner-class/parts/concentration-panel/run.json \
        --destination ../concentration-owner-class-replay --timeout 300 \
        --expected ../concentration-owner-class-run/manifest.json

The seed is 20261209 (declared in `run.json`) and every wild cluster bootstrap uses
9,999 replications with Webb weights. A replay must give a byte-identical manifest.

Display equations are rendered from `equations-input.json` with
`python -m medium_research.equations`.

## Variables

- `large_share`: persons employed in enterprises with 250 or more persons
  employed, percent of all persons employed in the cell.
- `owners_density`: LFS self-employed per 1,000 people aged 15 to 64;
  `employers_density` and `solo_density` split it by whether the owner has
  employees.
- `owners_share`: LFS self-employed as a percent of LFS employment in the cell.
- `micro_density`: enterprises with 0 to 9 persons employed per 1,000 people
  aged 15 to 64 (business statistics).

Cells are the 27 member states × 12 NACE sections (B to N without K), 2008 to
2019. Coefficients are per percentage point of `large_share`. The manuscript
reports them per 10 points.

## Outputs

- `results/estimates.json`: every number reported, by method.
- `results/long_difference_cells.csv`: the long differences (2008-2009 to
  2018-2019) of each cell and its leave-one-out instrument.
- `figures/<id>/`: Medium PNG, print PDF and metadata for six figures.

## Publication assets

`publication/` holds the reviewed outputs used by the manuscript: the six Medium PNGs
with their metadata, the three equation PNGs with `equations.json`, and the two results
files. Print PDFs are not committed; the run regenerates them. The run's manifest is
kept next to them as `publication/run-manifest.json`, with the handoff's
`publication/publication.json`.

## Status

Run and replay under the runner at source commit
`bbb399c21b087c1b847130ba5003a28d83b9f2cd`, with byte-identical manifests. The
handoff's `publication.json` points to the run manifest with SHA-256
`f3c66355ab4488c8c44ed3a0989f81cb476fcd3b7f57bd6fc34b51981e6468cc`. Every number in
`estimates.json` and the CSV are identical to the provisional run. Only the provenance
block of `estimates.json` changed: it now records the contract, the nine table pins and
the seed. The figure metadata are identical. The PNGs differ from the provisional ones
in rendering only: text glyphs and the antialiased edges of lines and markers move by
about a pixel (2 to 6 percent of pixels), because the provisional run rendered them
outside the locked environment. The
provisional code run inside the locked environment gives the same PNGs as this run,
pixel for pixel. The manuscript's figure links stay pinned to the provisional commit
`f45a55a`.

The pins in `article-data.json` are the published identities. The control plane published
the `eu-business-size-owners` job on 9 December 2026 (run 48395147541, push of its PR 47 at
`81797f2`). The hosted curation manifest
`97b9305866d6d2f630fa9f67f089a39582fe50e257fe83fd73504ac3b2d2c29f` and all nine Parquet
SHA-256 values equal the pins, and the publish step accepts a catalogue only when it equals
the preview `e5db6adc…` that the same engine gives for these inputs. The SDK cache for
this run was filled from a local archive written by that engine from the same curation
(every file verified by the SDK against its pin), not downloaded from R2. Because the
bytes are fixed by their SHA-256, a cache filled from R2 gives the same manifest.
