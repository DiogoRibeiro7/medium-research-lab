# Sequential success, learning and the limits of persistence

Status: planned theoretical and synthetic study; no empirical claims or verified computational results yet.

## Research question and estimands

For a sequence of attempts, let T be the first successful attempt (infinity if none). Define h(k) = P(T = k | T >= k) wherever the conditioning event has positive probability. The primary estimands are survival S(n) = P(T > n), cumulative success F(n) = 1 - S(n), threshold crossing time inf{n : F(n) >= q}, and expected attempts with and without a finite horizon. Attempt index is discrete and dimensionless; costs and benefits use common arbitrary utility units. There is no geographic or empirical target population.

The chain rule gives S(n) = product of (1 - h(k)) for k = 1,...,n. This does not require independent attempts when hazards are conditional on all previous failures. If survival has reached zero, subsequent hazards are irrelevant. A fixed unconditional marginal probability alone does not determine the joint failure probability.

## Analytical design

- Baseline: constant h(k) = 0.01; distinguish expected count in 100 unrestricted independent trials from probability of first success by attempt 100. Verify the geometric distribution and quantile formula with integer rounding.
- Additive learning: h(k) = min(1, 0.01 + 0.01*(k-1)). Relative learning: h(k) = min(1, 0.01*1.01**(k-1)). These are different hypothetical hazard paths, not observations of learning. Evaluate survival, quantiles and restricted mean attempts at predeclared horizons (10, 20, 30, 50, 100, 200, 500).
- Diminishing returns: h(k) = a/k**r, with a = 0.01 and r in {0.5, 1, 2}. Prove the eventual-success criterion: if all hazards are below one, the infinite survival product is positive exactly when their sum converges; handle any unit hazard separately. For r=2, verify the Euler sine-product closed form. Distinguish almost-sure eventual success from finite expected waiting time.
- Latent heterogeneity: compare a common fixed probability with P drawn once per individual from Beta(alpha,beta), followed by conditionally independent Bernoulli attempts. Use equal means and different concentrations; derive survival as a beta-function ratio and the posterior predictive hazard after failures. Distinguish learning about an unknown fixed propensity from improving that propensity. Include a perfectly dependent benchmark to show that equal marginal probabilities are insufficient.
- Sequential decision: for a reward R on first success, per-attempt cost c, finite horizon N and deterministic conditional hazards, compare stopping and continuing with backward induction, V(k) = max(0, -c + h(k)*R + (1-h(k))*V(k+1)), V(N+1) = 0. Compare with the fixed-horizon expected net benefit. Add switching or exploration only after specifying transition costs, information and alternative hazards; do not assume myopic threshold rules are optimal under learning.

## Synthetic validation

Use deterministic analytical checks and Monte Carlo with a recorded seed (20261209) and 100,000 independent trajectories per selected scenario. Generate independent uniforms conditional on survival for the specified hazard paths, and draw a latent probability once per trajectory for mixture models. Retain the right-censored count at each finite horizon; do not treat censoring as permanent failure. Report Monte Carlo standard errors and sampling uncertainty, compare simulated and analytical cumulative success, and check threshold minimality. Report expected attempts using the survival sum, with explicit truncation.

Implement typed functions, probability bounds and parameter validation; handle zero, one, saturation and infinite or unreachable thresholds. Accumulate survival with log1p and recover cumulative probability with expm1 to avoid cancellation; retain log survival where rounding hides extremely small failure probabilities. Test monotonicity of cumulative success, known closed forms, edge cases, simulated agreement and deterministic replay. Do not copy unverified numerical tables into the article.

## Planned outputs and evidence

Use the repository's locked environment, shared runner and evidence contracts. Record the run specification, code commit, seed, scenario definitions, attempted/completed/censored counts and output fingerprints. Produce analytical tables, simulation comparisons, cumulative-success and log-survival figures, mixture hazard curves and an optimal-stopping policy illustration. Verify the run and replay before staging publication artifacts.

No external datasets, registry changes, provider access, or dataset pins are required for this mathematical study. Synthetic scenarios are not real-world estimates; assumptions about costs, feedback, ability and future opportunities must remain explicit. Survivorship selection can be illustrated through simulation but does not establish a causal claim about entrepreneurship or individual outcomes.

## Run the synthetic experiment

The configuration uses ten scenarios, seven horizons and 100,000 independent
trajectories per scenario. The beta priors have the same mean (1%) and
concentrations 10, 100 and 1,000. For beta mixtures, geometric inversion
samples the first-success time conditional on one latent propensity per
trajectory; this is distributionally equivalent to repeated independent
uniform draws conditional on that propensity. Each scenario has its own
deterministic random stream derived from the recorded seed.

From a clean checkout in the locked environment:

```bash
poetry sync --extras figures
poetry run pytest -q tests/test_persistence_simulation.py tests/test_persistence_evidence.py
poetry run medium-research run --spec studies/mathematics/mathematics-of-persistence/run.json --destination ../persistence-run
poetry run medium-research reproduce --spec studies/mathematics/mathematics-of-persistence/run.json --destination ../persistence-replay --expected ../persistence-run/manifest.json
```

The runner records the source commit, configuration and output hashes.
`events.csv` contains first-success counts and a separate censoring row at
the maximum horizon for each scenario, with latent propensity sums for
mixtures. `summary.json` contains analytical and simulated probabilities,
pointwise Wilson intervals, plug-in Monte Carlo standard errors, restricted
mean waiting times and the selected versus unselected population's latent
propensities. The full sample and successful subset must not be conflated.
A zero plug-in standard error at a boundary does not imply zero uncertainty;
the Wilson interval is retained. The intervals are pointwise, not simultaneous.

Small offline tests exercise deterministic simulation, output reconstruction
and runner replay. A full-size run and independent replay remain necessary
before using these numbers as publication evidence.

## Publication tables and figures

The experiment also exports `thresholds.csv` (50 threshold searches up to
1,000 attempts, distinguishing unattainable targets from targets beyond the
search horizon) and `stopping.csv` (every cutoff from 0 to 100 for rewards
of 100 and per-attempt costs 0.5, 1, 2 and 5). All utilities are illustrative,
not empirical. Infinite-horizon success probabilities are theoretical, not
extrapolated simulation results.

The six figure directories contain a Medium PNG, a print PDF and metadata.
They compare learning, decreasing hazards, log survival, latent
heterogeneity, outcome selection and optimal stopping. Figures show
analytical curves; the simulation summary separately records sampling error.
Install the locked figures extra before running or replaying. Review the
outputs and their matching replay before dispatching the existing
`study-release.yml` workflow. No release is created automatically.
