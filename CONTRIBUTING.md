# Research contribution rules

## Scientific workflow

1. Specify the question, estimand, population, variables, units, time range and design before acquiring data.
2. Discover compatible existing datasets using the data registry and shared platform. Reuse an exact verified vintage; register genuine gaps upstream, not here.
3. Keep a versioned data contract with each analysis. Never invent dataset IDs, hashes, source coverage or results.
4. Implement typed, documented code and deterministic tests. Put reusable methods in the shared package once they have a real consumer; keep study-specific analysis inside the study.
5. Produce auditable evidence with dataset pins, code version, configuration, seed (where applicable), results and limitations. Distinguish descriptive, causal and forecast claims.
6. Verify results before linking them from a manuscript. Use immutable release tags or exact commits. Never overwrite historical evidence silently.

## Engineering boundaries

- No upstream scraping, data-provider SDKs, database provisioning or duplicated data-platform implementations in this repository.
- No manuscripts, books, private editorial notes, credentials, data dumps, private caches or large intermediate outputs in Git.
- No hosted services or credentials in pull-request jobs. Use offline tests with synthetic fixtures; hosted access belongs behind the private data-platform control plane.
- One shared workflow; do not create an individual workflow or independent dependency environment for each study by default.
- All changes use reviewed branches. Keep PRs small, with targeted tests. Do not modify published Medium-Blog paths or tags as part of new study development.

## Publication gate

The owner decides when this repository becomes public and which licence applies. Before publication: review Git history and tracked files for secrets and private material, complete the dependency lock, data-access integration, evidence contracts, offline reproducibility and CI checks. No visibility change is part of foundation work.
