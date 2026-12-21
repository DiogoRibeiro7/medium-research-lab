# Architecture

Status: public; technical foundation and hosted integration validated, 8 December 2026.

The lab is a structured research monorepo. Its boundaries follow the existing data-platform architecture, especially its contract-driven access layer and private hosted control plane.

## Dependency direction

    studies -> shared research methods -> research input boundary
                                          -> data-platform-access
                                          -> verified local data

    study evidence -> immutable reference -> editorial manuscript

The initial [offline research input adapter](data-access.md) preserves the article-data-v1 contract and delegates resolution to the optional data-platform-access v0.2.0 SDK. Its boundary is unit-tested, and the optional real-SDK suite exercises a synthetic local Parquet cache and complete runner replay. Locked integration CI passed in [run 48098294155](https://github.com/DiogoRibeiro7/medium-research-lab/actions/runs/48098294155) (85 tests). The laboratory package and vendor adapters are not research dependencies.

Shared scientific methods depend on typed arrays, tables or explicit domain models, not on network clients, storage providers or article directories. Study orchestration composes methods and owns the study-specific configuration. The catalogue discovers manifests without importing analysis code.

## Layers

| Layer | Responsibility |
|---|---|
| Contracts | Study identity and metadata; later input and evidence contracts |
| Scientific library | Reusable statistics, econometrics, evaluation and visualisation |
| Study | Research plan, study-specific analysis, configuration and reproducible evidence |
| CLI | Common validation, discovery and eventually execution |
| CI | Credential-free validation and offline tests |

Create modules when they have tested functionality rather than scaffolding empty packages.

## Decisions

- [ADR 0001: structured research monorepo](adr/0001-structured-research-monorepo.md)
- [ADR 0002: data access and evidence boundaries](adr/0002-data-access-and-evidence.md)
- [ADR 0003: study identity and catalogue](adr/0003-study-catalogue.md)

The [run and evidence contracts](execution-evidence.md) define analysis identity, input and output declarations, and deterministic evidence verification. The [experiment runner](runner.md) now supports trusted subprocess execution, fresh bundles, and deterministic replay. The [synthetic reference study](../../studies/statistics/synthetic-reference/README.md) combines the runner, statistical summaries and publication figures. Its locked-environment replay and actual SDK integration passed in that same run.

The initial [shared statistical methods](scientific-methods.md) provide known-target Monte Carlo performance summaries and explicit experiment conventions, without additional runtime dependencies.

The [publication figure exporter](publication-figures.md) provides separate Medium PNG and book PDF layouts, shared metadata and reproducible export conventions through an optional figures extra (Matplotlib and UltraPlot). New figures use UltraPlot in the lab's house style.

The [publication handoff](publication-handoff.md) verifies matching bundles and prepares selected, fingerprinted assets for a reviewed release. It does not create releases or publish data.

The [equation renderer](equations.md) produces fixed-scale Medium PNGs from reviewed LaTeX fragments; it preserves native equation sources for books and does not change established Medium-Blog tooling.

## Delivery gates

1. Foundation: package layout, study schema, catalogue CLI, test suite and shared CI.
2. Dependency lock and reliable offline validation: the committed lock passed [CI run 48094884963](https://github.com/DiogoRibeiro7/medium-research-lab/actions/runs/48094884963).
3. Data-platform access integration with verified pinned inputs and offline fixtures.
4. Execution contracts, evidence manifests, results and reproducibility.
5. Shared scientific/figure conventions and a tested end-to-end synthetic reference study.
6. Editorial repository and registry integration: the programme-continuity policy is merged in [editorial PR 430](https://github.com/DiogoRibeiro7/research-articles-medium/pull/430); independent lab consumer registration is documented in [registry PR 384](https://github.com/DiogoRibeiro7/data/pull/384).
7. Publication handoff and equation tooling: implemented; validate real rendering when needed.
8. [Public-release review](public-release.md): owner approval of licence, security checks, runner retirement and public CI acceptance.

Hosted acceptance is complete. New research programmes proceed through their own data and evidence gates. Existing programmes stay in their established companions.
