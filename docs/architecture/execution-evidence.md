# Research execution and evidence

Every executable analysis declares its configuration and outputs in a
`run.json`. A standalone study uses
`studies/<domain>/<study-id>/run.json`; a series can use
`studies/<domain>/<study-id>/parts/<analysis-id>/run.json`. For a standalone
study, the analysis ID equals the study ID.

Example specification (illustrative, not a registered study):

```json
{
  "schema_version": 1,
  "study_id": "example",
  "analysis_id": "example",
  "data_mode": "synthetic",
  "seed": 42,
  "configuration": "config.json",
  "article_data": null,
  "outputs": ["results/summary.json"]
}
```

The packaged run-v1 schema defines the contract. Paths are relative to the
run directory. Platform-backed analyses must identify their article-data
contract; other modes must use null. The seed can be null for analyses that
do not use randomness.

## Evidence capture

After executing an analysis, use
`medium_research.execution.capture_run(root, spec_path, code_commit=...)`
with the actual full source commit SHA. The root must contain the study
metadata, the dependency lock and the declared files. Serialize the returned
manifest with `manifest_json`. The manifest must not be among its own
declared outputs.

The manifest records SHA-256 digests and sizes of the exact specification,
study metadata, configuration, dependency lock, optional article-data
contract, and output files. It contains portable relative paths and has a
stable ordering without timestamps. Absolute paths, traversal, symbolic
links, missing files and repeated input/output paths are refused.

`verify_run(root, manifest)` reconstructs the evidence and rejects changed
files. This is a file-integrity check, not an experiment replay or independent
proof of the source commit, installed environment, seed usage, or actual
dataset contents. The caller must provide a truthful source revision and
run from a trusted checkout without concurrent file changes. Platform inputs
must still be resolved and verified through the data-access adapter. Keep
the dependency lock committed and do not substitute a synthetic lock in
actual research.

## Remaining work

The [runner](runner.md) now binds execution to a checked source revision,
input fingerprints, offline input resolution and fresh output generation.
The low-level capture and verification APIs also accept an optional
output_root for a separate result bundle. A real end-to-end synthetic
reference study in the locked environment remains to be added.
The baseline is still gated on a reviewed dependency lock, passing CI and
actual SDK integration verification. No workflow changes or new runtime
dependencies are introduced here.
