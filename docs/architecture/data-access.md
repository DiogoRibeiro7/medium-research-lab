# Offline research inputs

The research lab consumes existing article-data-v1 contracts through the
released [data-platform-access v0.4.0](https://github.com/DiogoRibeiro7/data-platform-access/tree/v0.4.0)
SDK. The SDK remains responsible for validating contracts, resolving exact pins,
verifying bytes and locating the shared cache. The research lab does not
implement another data catalogue, downloader or storage connector.

Install the optional platform extra when working with actual data:

    poetry install --extras platform

The extra installs data-platform-access v0.4.0 with core v0.2.1, connectors
v0.2.1 and lakehouse v0.4.0, which reads catalogues containing the Weekly Oil
Bulletin and AMECO tables. These tags are licensed under the
[PolyForm Noncommercial License 1.0.0](https://github.com/DiogoRibeiro7/data-platform-access/blob/v0.4.0/LICENSE);
this repository's own code stays under the MIT License.

Keep standard development and unrelated PRs lightweight: the extra is not installed by default. The committed Poetry lock covers the optional dependency. Changes to the data boundary, runner, execution contracts, reference study, figure infrastructure or dependencies exercise the optional platform and figures extras in the same CI job.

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

The v0.3.1 access/lakehouse pair (the v0.3.0 code, retagged) accepts curated
catalogues from flat XLSX sources, including the historical GDP and
population table. The other locked packages and optional group membership
are retained. The upgraded Git pins match the platform's resolved package
metadata; production-cache retrieval still requires an actual verified
archive read.

## Verification and release gates

The standard unit tests use an injected client and synthetic responses.
The optional integration suite builds an isolated, two-row Parquet file and
compatible v2 catalogues with CSV and XLSX-flat source-format identities and
actual artifact and catalogue SHA-256 identities. The XLSX test exercises
catalogue reading, not workbook ingestion.
Source lineage in this fixture is synthetic, not an accepted registry vintage.
It exercises the installed SDK, including cache resolution, column selection,
missing and corrupt files, disagreement between pins and catalogue, and a
complete runner replay that checks the expected sum and public provenance.
The test process refuses socket connections and name lookups. The child
analysis reads only the verified Parquet path; the runner is not a sandbox.

Run the optional integration tests in the existing locked environment:

```bash
poetry sync --extras platform --extras figures
poetry run pytest -q tests/test_platform_integration.py tests/test_synthetic_reference.py
```

The existing single CI job automatically includes both extras for changes
affecting integration, or on explicit manual dispatch with integration=true.
An import preflight prevents a missing optional dependency from turning
selected integration tests into a successful skipped suite. No hosted data,
new jobs or dependency resolution is needed.

The committed lock passed [run 48094884963](https://github.com/DiogoRibeiro7/medium-research-lab/actions/runs/48094884963).
Real SDK and figure replay verification passed in [run 48098294155](https://github.com/DiogoRibeiro7/medium-research-lab/actions/runs/48098294155), with 85 tests passing in the locked environment. This synthetic test does not
verify hosted archive access, production dataset availability or upstream
source correctness.
