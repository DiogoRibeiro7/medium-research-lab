# Offline research inputs

The research lab consumes existing article-data-v1 contracts through the
released [data-platform-access v0.2.0](https://github.com/DiogoRibeiro7/data-platform-access/tree/v0.2.0)
SDK. The SDK remains responsible for validating contracts, resolving exact pins,
verifying bytes and locating the shared cache. The research lab does not
implement another data catalogue, downloader or storage connector.

Install the optional platform extra when working with actual data:

    poetry install --extras platform

Keep the standard development and CI installation lightweight: the extra is not
installed by default. Poetry's lock must still cover the optional dependency.

Given an existing, valid contract and verified cached inputs:

```python
from pathlib import Path

from medium_research.inputs import resolve_article_data

inputs = resolve_article_data(Path("article-data.json"))
report = inputs.report
retrieval = inputs.retrieval
```

The cache location follows the SDK's existing environment configuration.
No archive is configured by the default research adapter; both the default
client and each resolution explicitly select the offline policy. A missing
or corrupt pinned input is an error, not permission to acquire another
dataset. Prepare the required inputs separately through the data platform
and rerun the analysis.

The adapter returns the SDK's report and retrieval metadata unchanged.
Keep machine-specific paths and any private data local. A later evidence
contract will define which provenance fields can be published.

## Verification and release gates

The standard unit tests use a small injected client and synthetic responses.
They verify the research boundary, not the SDK's actual cache implementation.
The optional SDK installation, a real cached-contract integration test,
a reviewed dependency lock and a successful CI run remain mandatory before
the baseline can be considered complete.

The dedicated local runner passed all standard checks and generated the initial lock in [run 48093437105](https://github.com/DiogoRibeiro7/medium-research-lab/actions/runs/48093437105). Routine CI requires the reviewed lock. Actual optional SDK integration is still a separate verification gate; standard CI deliberately excludes the platform extra.
