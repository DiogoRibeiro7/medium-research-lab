# Medium Research Lab

Shared, reproducible scientific research supporting Medium articles and books.

Status: public research repository; the technical foundation and GitHub-hosted integration checks have passed. Individual studies record their own research and evidence status.

## Repository boundaries

- [Data registry](https://github.com/DiogoRibeiro7/data): source identity, provenance and licensing.
- [Data platform architecture](https://github.com/DiogoRibeiro7/data-platform-lab/blob/main/docs/architecture/README.md): data contracts, ingestion, storage and verified access.
- Medium Research Lab (this repository): studies, shared scientific methods, tests, evidence and publication figures.
- Private editorial repository: manuscripts, books and research proposals; not part of this public research companion.
- [Medium-Blog](https://github.com/DiogoRibeiro7/Medium-Blog): established research programmes continue there through completion; preserve historical links and releases.

One research repository for entirely new Medium programmes, not one repository per article. Keep existing programmes intact in their established companions. Studies share infrastructure but own their scientific questions and evidence. A study may become a separate academic-paper or software project only by a separate author decision.

## Layout

    src/medium_research/       Shared Python tooling and contracts
    studies/<domain>/<id>/    Research programmes and their study manifests
    templates/study/          Standard starting point
    tests/                    Deterministic infrastructure tests
    docs/architecture/        Architecture and decision records
    .github/workflows/        Shared offline validation

See [architecture](docs/architecture/README.md), [contribution rules](CONTRIBUTING.md) and [study conventions](studies/README.md).

## Development

Python 3.11+ and Poetry 2 are the proposed baseline. From the repository root:

    poetry install
    poetry run pytest
    poetry run ruff check .
    poetry run mypy src tests
    poetry run medium-research validate
    poetry run medium-research list
    poetry run medium-research catalogue

The catalogue is generated from validated study manifests, never maintained independently. The catalogue includes the [synthetic reference study](studies/statistics/synthetic-reference/README.md), which exercises the shared research infrastructure without external data. The CLI supports trusted offline-oriented research execution and exact evidence replay through the [experiment runner](docs/architecture/runner.md). It does not acquire data. The [publication handoff](docs/architecture/publication-handoff.md) stages explicitly selected verified outputs from a matching run and replay for separate owner review and release. The [run and evidence contracts](docs/architecture/execution-evidence.md) support deterministic file fingerprints and evidence verification. An optional [offline input adapter](docs/architecture/data-access.md) delegates existing article data contracts to the shared platform SDK. CI requires a committed, current `poetry.lock`; the dependency resolver runs only when dependencies are deliberately updated. The first successful private-runner CI run (#10) generated the initial lock for review. See [private CI](docs/architecture/private-ci.md) for the bootstrap record. The same single offline validation job checks the installed wheel and its packaged schema; no duplicate main-branch run is needed after a reviewed merge.

## Licensing

Original research code and technical documentation are licensed under the
[MIT License](LICENSE). Articles and books retain their copyright; research
publication artifacts and third-party data follow their separately stated
terms. See [licence scope](LICENSE-SCOPE.md).

The initial [public-release review](docs/architecture/public-release.md) and hosted validation are recorded. Publication of each study's evidence remains a separate decision.
