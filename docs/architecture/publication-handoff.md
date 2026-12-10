# Publication handoff

The research lab prepares scientific results and figures for editorial work
without copying manuscripts into this repository or moving existing
Medium-Blog programmes. The local handoff is an explicit selection of
reviewed artifacts from a run and a matching replay, not an automatic release.

## Prepare a handoff

Use the exact clean source checkout and the locked environment. First run
and reproduce the analysis using [the runner](runner.md). For example, after
running and replaying the synthetic reference study as described in its
[README](../../studies/statistics/synthetic-reference/README.md):

```bash
poetry run medium-research handoff --bundle ../synthetic-reference-run --replay ../synthetic-reference-replay --destination ../synthetic-reference-publication --include summary.json --include figures/sampling-error/medium.png --include figures/sampling-error/print.pdf --include figures/sampling-error/figure.json
```

Each `--include` is a declared, run-relative output path. Select only results,
figures and metadata cleared for publication. The command checks both full
bundles and their input fingerprints against the source commit, including
unselected output files. It checks the entrypoint and platform pins, refuses
missing, changed or unexpected files and requires a fresh external destination.

The directory contains:

- `publication.json`: the study and analysis IDs, source commit, specification
  path, manifest fingerprint and selected assets with source paths, SHA-256
  hashes and byte counts.
- `run-manifest.json`: canonical runner evidence, including all declared
  output fingerprints and portable retrieval pins.
- `asset--...`: the exact bytes of each selected output, flattened to
  unique release asset names (nested path separators become double hyphens).
  For example, `asset--figures--sampling-error--medium.png`.

The original bundles and source checkout are untouched. No unselected data
files are copied. The manifest still discloses declared file names, hashes,
sizes and dataset identities: review these as well as file contents for
confidentiality, source licensing and unintended metadata.

## Publish and cite

Publication is a separate, explicit owner action, after the repository's
public-release gates. Review numerical claims, figures, alt text, original
data attribution, licences and the publication manifest. MIT covers the
software and technical documentation, not the publication assets by default.
Record any separately approved artifact licence in the release notes; see
[licence scope](../../LICENSE-SCOPE.md). Preserve the source
commit and use a unique release tag for each approved version, targeting that
exact commit. Upload the reviewed handoff files as release assets. Use
immutable releases where supported and enabled; otherwise preserve the
recorded hashes and never replace an existing release asset in place.
A GitHub release URL alone does not establish immutable bytes.

The editorial manuscript and its sibling README should record the actual
source commit, run specification, release URL and the SHA-256 of
`publication.json`. Check downloaded asset hashes against its inventory.
For Medium, upload the reviewed PNG in the editor and provide caption,
alt text and evidence links. For books, use the matching PDF and cite
the same release and results. Do not invent release URLs or assume Medium
can render a GitHub download URL as an inline image.

For displayed equations, follow the [equation renderer](equations.md) and
include the declared PNGs and equation metadata in the handoff. Preserve
native TeX for books; existing Medium-Blog equations remain untouched.

Canonical registry consumer records for lab programmes may be registered
once verified public evidence and canonical source lineage exist; follow the
[registry consumer guide](https://github.com/DiogoRibeiro7/data/blob/main/consumers/README.md#medium-research-lab-records).
Existing programmes in Medium-Blog or another companion continue there.

## Release workflow

[`study-release.yml`](../../.github/workflows/study-release.yml) does the steps above on
GitHub, from `main`, when the owner dispatches it: install the locked environment with the
analysis's extras, run, replay, prepare the handoff with the named outputs, and create a
release whose tag targets the exact commit, with every handoff file as an asset and the
SHA-256 of `publication.json` in the notes. A dispatch with `preview_only=false`
(the existing default) is the explicit publication action. It refuses a tag that already exists, so a new version of the evidence always gets
a new tag and no asset is replaced. For example:

```bash
gh workflow run study-release.yml -R DiogoRibeiro7/medium-research-lab \
  -f spec=studies/data-engineering/data-platform-architecture/parts/package-graph/run.json \
  -f include="summary.json figures/package-graph/medium.png figures/package-graph/print.pdf figures/package-graph/figure.json" \
  -f tag=data-platform-architecture-package-graph-v1
```

Each include is a declared output file; directories are not accepted.

Set `preview_only=true` to perform the same input verification, run, replay and
handoff without creating any Git tag or release. The selected handoff is uploaded
as a seven-day Actions artifact named `study-preview-<run id>-<attempt>`.
A syntactically valid tag is still required by the dispatch form but is not used
or reserved in this mode. The artifact and run logs are not confidential in a
public repository; never select private or unapproved data for upload. Inspect
the outputs, source attributions, manifest and licences before dispatching an
actual release. This is a manual preview, not a new routine CI job.

A platform-mode analysis reads curated tables, and the workflow holds no credential to fetch
them. Give `platform_lab_commit`, a full commit of the public
[data-platform-lab](https://github.com/DiogoRibeiro7/data-platform-lab), and the `platform`
extra. [`platform-inputs.sh`](../../.github/scripts/platform-inputs.sh) then finds, at that
commit, the research-ingest job whose recipe defines each dataset of the run's
`article-data.json`, checks out the public data registry at the job's pinned commit, repeats
the job's curation offline into a local archive and resolves the contract from it into the
cache the runner reads. The resolution fails unless every catalogue and Parquet SHA-256 equals
the contract's pins, so the release uses the same bytes as the published tables or does not
happen. The release notes name the commit. The script runs the same way locally:

```bash
.github/scripts/platform-inputs.sh studies/economics/eu-tax-incidence/parts/property-transfer-duties/run.json \
  0bf12616ca76c3ad7734a5c1f905d988f0164d5d ../platform-inputs
DATA_PLATFORM_CACHE_DIR=../platform-inputs/cache poetry run medium-research run \
  --spec studies/economics/eu-tax-incidence/parts/property-transfer-duties/run.json --destination ../run
```

Enabling GitHub's
immutable releases for the repository adds a platform guarantee on top of the workflow's
own refusal to reuse a tag. The review of numbers, figures and licences before dispatch
stays with the owner.

## Limits

This utility compares two bundles; it does not prove that the replay was
independently executed, verify a signature, re-fetch input data, establish
scientific validity or grant redistribution rights. Use trusted runner
outputs and a stable single-writer checkout. It performs no network access,
GitHub writes or release creation. The tests use small Git fixtures and
simulated SDK provenance; actual SDK and figure replay were verified in
[integration CI run 48098294155](https://github.com/DiogoRibeiro7/medium-research-lab/actions/runs/48098294155).
