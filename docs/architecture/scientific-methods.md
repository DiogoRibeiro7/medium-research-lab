# Scientific methods and experiment conventions

The shared methods package contains small, independently tested building blocks.
It is not a replacement for established scientific libraries. Introduce new
estimators or dependencies only when a study requires them. Keep experimental
design and substantive assumptions in the study, not in generic utilities.

## Monte Carlo performance

The first shared method, `medium_research.statistics.summarize_estimates`,
summarises independent simulation replications with a known scalar target.
For n replications with estimates x_i and target theta, it reports:

- Bias: sum(x_i - theta) / n.
- Empirical standard deviation: sample SD of the estimates (denominator n-1).
- RMSE: sqrt(sum((x_i - theta)^2) / n).
- Monte Carlo standard error of bias: empirical SD / sqrt(n).
- Optional interval coverage: fraction of intervals containing theta, including endpoints.
- Optional plug-in Monte Carlo standard error of coverage: sqrt(p * (1-p) / n).

Use the same target and a common replication ordering when comparing estimators.
The coverage MCSE is an approximation under independent replications; a zero
plug-in MCSE at a boundary does not establish exact coverage with certainty.
MCSE describes the numerical precision of the simulation summary, not the
sampling uncertainty of an individual estimate.

```python
from dataclasses import asdict

from medium_research.statistics import summarize_estimates

summary = summarize_estimates(
    [0.0, 2.0, 4.0],
    truth=2.0,
    intervals=[(0.0, 1.0), (2.0, 2.0), (1.0, 4.0)],
)
metrics = asdict(summary)
```

This is a known-answer illustration, not a scientific result. The function
refuses non-finite values, insufficient replications and invalid intervals.
It does not discard missing or failed replications or infer independence.
Use ordinary Python numeric scalars, converting other numerical types explicitly.

## Study design checklist

Before running a simulation, document the estimand, data-generating process,
parameter grid, competing methods, interval level, replication count, seed
policy and planned metrics. Choose the number of replications to achieve a
defensible Monte Carlo precision. Use independent replications within a
scenario and preserve paired inputs across competing methods when appropriate.

Record attempted, successful and failed replications per method and scenario.
Do not silently remove failed estimates or intervals. Explain any conditional
analysis of successful runs, and do not compare metrics on unequal subsets
without documenting the consequences. Save per-replication results when
necessary for paired comparisons or uncertainty calculations.

Use deterministic fixtures with known answers for routine CI. Large simulation
runs belong to explicitly initiated research execution, not PR validation.
Do not equate replay of output bytes with scientific validity, or Monte Carlo
performance under a synthetic design with evidence about a real population.

The first synthetic reference study will exercise this interface alongside the
runner, evidence manifests and publication artifact conventions. No new runtime
dependency or workflow is introduced by this foundation step.
