# Research trajectory and scope control

The study is bounded to the question and scenarios in README.md.
The implementation budget is **10 planned PRs**, inclusive of this
protocol and any necessary upstream data-registration/acquisition PRs.
This is a work allocation, not an elapsed-time promise. Existing
data and infrastructure should be reused wherever possible.

| Gate | Deliverable | PR allocation | Acceptance criteria |
| --- | --- | ---: | --- |
| 01 | Research protocol | 1 | Registered manifest, estimands, counterfactuals, model sequence, exclusions and stopping rule reviewed; no data or result claims. |
| 02 | Historical data | 2 | Inventory existing registry/platform contracts first; register/acquire only missing critical inputs; immutable pins, units, fiscal/calendar alignment, missingness and reconciliation documented. If no upstream change is needed, use fewer PRs. |
| 03 | Tax legislation and shocks | 1 | Provision-level ledger with baseline, vintage, offsets, phase-outs and extensions; separate narrative shock data from statutory scores; audit coverage, overlap and unknowns. |
| 04 | M0 fiscal accounting | 1 | Observed debt identity reconciles within documented measurement tolerances; zero intervention and synthetic interest tests pass; annual accounting counterfactuals with explicit score persistence and no overlapping revenue or interest charges. |
| 05 | M1 econometric evidence | 2 | First reproduce a feasible literature benchmark or record why replication fails; then estimate parsimonious dynamic responses with diagnostic and inference evidence, report identification limitations and sample sensitivity. |
| 06 | M2 dynamic simulation | 1 | Document model closure, calibration, fiscal and monetary rules; verify baseline recovery, zero-shock identity and accounting consistency; run feasible separate/joint scenarios including feedback; label any unidentifiable scenario. |
| 07 | M3 uncertainty and robustness | 1 | Deterministic sensitivity runs or justified bounds, dependence-aware inference and model/parameter/scoring uncertainty distinguished; show convergence or limitations and explain divergent results. |
| 08 | Research closeout | 1 | Verified pinned evidence bundle, reproducible tables and figures, conclusions with identification caveats, owner-reviewed publication handoff and explicit stop. |

## Governance

- Current gate: 05, planned PR 7/10, following #97.
  [M1 responses](m1-responses.md) records the current-vintage benchmark and conditional LP diagnostics.
  Exact archive replication and provision-specific and post-2007 responses remain unresolved.
  Gate 06 (PR 8/10) implements bounded dynamic simulation and closure tests.
  See [legislative evidence](legislative-evidence.md) for missing scores,
  timing exceptions, narrative-data access and limits on scenario claims.
  See [data readiness](data-readiness.md) for baseline materialisation instructions.
  Subsequent changes must state the gate, planned PR count consumed,
  acceptance evidence, outstanding blockers, and next gate.
- Owner reviews each PR before proceeding; failed CI is repaired within
  the same PR where practical. Do not bypass tests or silently mark a
  failed gate complete. If a necessary upstream dependency needs more
  PRs than allocated, stop and request a scope/budget decision.
- Maximum planned total: 10 PRs across the project; a scope change or
  extra PR beyond the allocation requires explicit owner approval.
  Reallocate unused PRs only with owner approval. Prefer a smaller
  scientifically credible model over expanding infrastructure.
- Use the existing shared offline CI and data access contracts.
  No new repository, dedicated workflow, scheduled task, independent
  dependency environment, database, general-purpose macro package or
  unrelated infrastructure work. No agent-specific instruction files.
- Keep routine CI synthetic and lightweight. Before running expensive
  empirical experiments, record the proposed run configuration,
  iteration cap, time limit and compute location for owner review.
  Record actual run counts and runtimes with evidence; stop on budget,
  report incomplete work, and do not silently rerun large experiments.
- Do not expand into international comparisons, elections, partisan
  scorecards, broad distributional studies, forecasts beyond the
  historical cutoff, full tax microsimulation, or a full-scale DSGE model.
  They are follow-on projects only by separate decision.
- Where data or identification fails, document the exact gap, use a
  defensible restricted analysis if possible, and keep claims conditional.
  Missing evidence is a valid result, not a reason to fabricate data or
  continually add models.
- After gate 08, stop research implementation. Further model families,
  publications or new questions need a distinct owner-approved decision.

## Required final evidence

Annual observed and counterfactual debt stocks and debt/GDP trajectories,
real output and investment differences, revenue and interest
decomposition, separate and joint policy scenarios, uncertainty and
sensitivity summaries, diagnostics, versioned data/model contracts,
reproduction instructions and a concise limitations statement. Report
which outcomes/scenarios are unavailable and why. Do not add independent
scenario effects as if interactions were zero. No fixed-GDP accounting
result should be presented as a causal estimate.
