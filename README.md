# Medium Research Lab

Shared, reproducible scientific research supporting Medium articles and books.

Status: private foundation work. No scientific study has started here.

## Repository boundaries

- [Data registry](https://github.com/DiogoRibeiro7/data): source identity, provenance and licensing.
- [Data platform architecture](https://github.com/DiogoRibeiro7/data-platform-lab/blob/main/docs/architecture/README.md): data contracts, ingestion, storage and verified access.
- Medium Research Lab (this repository): studies, shared scientific methods, tests, evidence and publication figures.
- [Editorial repository](https://github.com/DiogoRibeiro7/research-articles-medium): private manuscripts, books and research proposals.
- [Medium-Blog](https://github.com/DiogoRibeiro7/Medium-Blog): existing research archive; preserve historical links and releases.

One research repository, not one repository per article. Studies share infrastructure but own their scientific questions and evidence. A study may become a separate academic-paper or software project only by a separate author decision.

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

The catalogue is generated from validated study manifests, never maintained independently. At foundation stage it is intentionally empty. The CLI supports trusted offline-oriented research execution and exact evidence replay through the [experiment runner](docs/architecture/runner.md). It does not acquire data. The [run and evidence contracts](docs/architecture/execution-evidence.md) support deterministic file fingerprints and evidence verification. An optional [offline input adapter](docs/architecture/data-access.md) delegates existing article data contracts to the shared platform SDK. The initial dependency lock still needs to be reviewed and committed before the baseline is declared complete. Until then, the existing pull-request workflow generates it when absent and exposes only the lock file as the short-lived `bootstrap-poetry-lock` artifact. After it is committed, CI must reject missing or stale locks. The same single offline validation job checks the installed wheel and its packaged schema; no duplicate main-branch run is needed after a reviewed merge.

The repository stays private until the owner approves publication.
