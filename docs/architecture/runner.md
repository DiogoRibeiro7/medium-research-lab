# Experiment runner and replay

The runner executes trusted Python analyses from a clean Git checkout. It
requires the tracked dependency lock, study manifest, run specification,
configuration, optional data contract, and an `analysis.py` next to `run.json`.
No additional runtime dependency or workflow is introduced.

An analysis receives these explicit arguments:

- `--config`: absolute path to the declared configuration.
- `--output-dir`: a fresh directory, outside the source checkout.
- `--seed`: the declared integer seed, omitted when null.
- `--inputs`: for platform mode only, a temporary local JSON report from
  verified offline SDK resolution.

Write exactly the declared output files relative to the output directory.
Use the seed explicitly in each random computation and keep generated
figures deterministic. Do not fetch data from providers.

## CLI

Once the real dependency lock exists, install the corresponding environment
and commit the study files before running. For an illustrative study:

```bash
poetry run medium-research run --spec studies/statistics/example/run.json --destination ../example-run
poetry run medium-research reproduce --spec studies/statistics/example/run.json --destination ../example-replay --expected ../example-run/manifest.json
```

The parent of each destination must exist; the destination itself must not.
The default analysis timeout is 60 seconds; choose a different bounded
limit with `--timeout`. The output bundle mirrors the repository-relative
paths of declared outputs and contains a deterministic `manifest.json`.
The original checkout and previous bundles are not output targets.

A new run records the actual Git HEAD, entrypoint fingerprint, declared
inputs and generated output hashes, and Python version. Platform runs
resolve their pinned inputs before execution and retain only the public
dataset identifiers, catalogue hashes, artifact hashes and byte counts
from verified offline retrieval records. The full local SDK report is
temporary and excluded from the bundle. Replays compare the canonical
manifest, including output hashes, before publishing a new bundle.

For a replay, use the same source commit, configuration, input pins and
Python version as the original run. An execution error, dirty checkout,
missing or unexpected output, or differing manifest prevents publication.

## Limits

The runner executes trusted repository code in a subprocess, not a sandbox.
It does not enforce network isolation, installed dependency versions,
absence of undeclared reads, or actual seed usage. Use a reviewed, locked
environment with no unnecessary credentials and a stable checkout without
concurrent changes. A matching replay proves agreement of the recorded
inputs and output bytes under these conditions, not scientific correctness.

The standard tests use small committed synthetic Git fixtures. The installed SDK and synthetic reference replay also passed [locked integration CI](https://github.com/DiogoRibeiro7/medium-research-lab/actions/runs/48098294155). These are not empirical studies. See the [publication handoff](publication-handoff.md) for staging verified output selections.
