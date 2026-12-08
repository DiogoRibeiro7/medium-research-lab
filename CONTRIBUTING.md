# Research contribution rules

## Scientific workflow

1. Specify the question, estimand, population, variables, units, time range and design before acquiring data.
2. Discover compatible existing datasets using the data registry and shared platform. Reuse an exact verified vintage; register genuine gaps upstream, not here.
3. Keep a versioned data contract with each analysis. Never invent dataset IDs, hashes, source coverage or results.
4. Implement typed, documented code and deterministic tests. Put reusable methods in the shared package once they have a real consumer; keep study-specific analysis inside the study.
5. Produce auditable evidence with dataset pins, code version, configuration, seed (where applicable), results and limitations. Distinguish descriptive, causal and forecast claims.
6. Verify results before linking them from a manuscript. Use immutable release tags or exact commits. Never overwrite historical evidence silently. Use the [publication handoff](docs/architecture/publication-handoff.md) to stage reviewed results and figures.

## Engineering boundaries

- No upstream scraping, data-provider SDKs, database provisioning or duplicated data-platform implementations in this repository.
- No manuscripts, books, private editorial notes, credentials, data dumps, private caches or large intermediate outputs in Git.
- No hosted services or credentials in pull-request jobs. Use offline tests with synthetic fixtures; hosted access belongs behind the private data-platform control plane.
- One shared workflow; do not create an individual workflow or independent dependency environment for each study by default.
- All changes use reviewed branches. Keep PRs small, with targeted tests. Entirely new programmes belong here; existing Medium-Blog programmes continue there through completion. Do not split programmes or modify published companion paths or tags as part of new study development.

## CI efficiency policy

GitHub Actions minutes and runner time are a limited resource. Design workflows around the smallest useful verification, not the maximum possible execution.

- One shared, bounded validation job for pull requests; avoid repeating it on every merge or branch push. Manual dispatch is available for an explicit recheck. Review a passing check against the intended merge base before merging.
- Cache public dependency downloads keyed by the dependency contract and Python version. Use a committed lock and do not resolve dependencies afresh during routine CI. CI rejects missing or stale locks.
- Keep routine checks credential-free and offline with respect to research data. No live provider calls, full data acquisition, full experiment reruns, expensive Docker builds or large artifact uploads in standard PR validation.
- Select the optional SDK and figure integration checks when shared inputs, execution, rendering, schemas, the synthetic reference study, their tests or dependency files change, or when explicitly requested by manual dispatch. Reuse the same job and locked dependency installation. Unrelated PRs run the lightweight suite. Do not silently skip required checks or weaken scientific verification for speed.
- Run expensive reproducibility checks, benchmark suites or broader runtime matrices only when needed, explicitly dispatched or release-gated. Set concurrency cancellation and time limits. Do not add a schedule, job matrix, dedicated workflow or repeated artifact upload without a demonstrated requirement.
- Inspect actual elapsed time and failure logs before expanding CI. Prefer correcting the cause over rerunning jobs.

Private foundation CI uses the owner's repository-scoped Docker runner; see [runner registration and retirement](docs/architecture/private-ci.md). Before public release, detach all self-hosted runner registrations from this repository.

## Publication gate

The owner decides when this repository becomes public. Original software
and technical documentation are MIT-licensed under the
[licence scope](LICENSE-SCOPE.md). Articles, books and separately licensed
research artifacts are not covered by that grant. Verify ownership and
redistribution rights before contributing or releasing content. Complete the [public-release checklist](docs/architecture/public-release.md), including full-history secret screening, dependency review, licence approval and runner retirement before changing visibility. Verify the existing workflow on GitHub-hosted CI after publication. Do not publish private manuscripts, private inputs or unapproved assets. No visibility change is performed by foundation work.
