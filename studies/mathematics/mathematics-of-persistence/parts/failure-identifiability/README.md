# Failure, information and identifiability

Status: theoretical design and exact mathematical implementation; simulation and
intervention evidence pending.

Research programme: [mathematics-of-persistence](../../README.md).
The first article's [released evidence](https://github.com/DiogoRibeiro7/medium-research-lab/releases/tag/mathematics-of-persistence-v1)
remains unchanged. This part has its own analysis directory and will have a
separate run specification and release.

## Question

Can observations of the time to first success distinguish deterioration within
an individual from selection among individuals with different fixed propensities?
If not, which additional observations or interventions could identify the
mechanism?

The unit is a synthetic individual, the time scale is a discrete attempt count,
and all probabilities are dimensionless. No external empirical data or
population-level claims are required.

## Observationally equivalent mechanisms

Use a positive integer b, with b = 99 in the primary example.

- A (attempt-age deterioration): all individuals share a deterministic hazard
  h(k) = 1/(b+k) on their kth attempt. Draw fresh independent Bernoulli outcomes
  given attempt age. Attempt age counts all attempts since the last reset.
- B (fixed latent heterogeneity): draw one P ~ Beta(1,b) for each individual;
  conditional on P, attempts are independent Bernoulli(P). P remains fixed
  throughout that individual's observed history.

Let T be the first successful attempt. In A, telescoping the failure product
gives S(n) = P(T > n) = b/(b+n). In B, integrate (1-P)^n over the beta density,
or take the beta-function ratio B(1,b+n)/B(1,b), to obtain the same survival.
The conditional hazard in B after k-1 failures is also 1/(b+k).

For both mechanisms:
- F(n) = n/(b+n).
- P(T=k) = b/[(b+k-1)(b+k)] for k >= 1.
- The right-censored observation (min(T,N), 1(T<=N)) has the same distribution
  at every fixed horizon N.

Consequently any independent sample of these observations has the same
likelihood under A and B, for every sample size. The total variation distance
and KL divergence between the observational laws are exactly zero. With equal
prior odds, the Bayes-optimal probability of correctly classifying the
data-generating mechanism from these observations alone is 1/2. More samples
can estimate the shared distribution better but cannot identify its mechanism.
The conclusion also holds for a common independent censoring mechanism; it
does not extend automatically to informative censoring.

## Intervention: reset attempt age, not latent propensity

At a fixed landmark n, restrict eligibility to people with no success in their
first n attempts. Randomly assign eligible individuals to reset or no reset.
In A, reset sets attempt age back to zero. In B, the same action does not
change or redraw the individual's latent propensity. Both groups receive m
additional attempts, ending at their first success or the new horizon.

The conditional risk of success during the next m attempts is

- no reset, either model: m/(b+n+m);
- reset, A: m/(b+m);
- reset, B: m/(b+n+m).

The within-eligible-population causal risk difference is positive in A for
n,m > 0 and zero in B. This is a counterfactual distinction despite exact
observational equivalence. Randomization must occur within the same landmark
risk set. Comparing reset survivors against fresh entrants would mix treatment
and selection.

These intervention results depend on a structural assumption: reset affects
attempt age but does not directly affect a fixed latent propensity. If a
real intervention also changes opportunities or ability, the predictions are
not identified by the original time-to-event data alone. Redrawing P in B
would define a different intervention.

## Alternative observation design

For a separate thought experiment, continue recording unrestricted Bernoulli
outcomes even after a success. Explicitly extend A so that its hazard depends
only on the total number of past attempts, irrespective of past outcomes.
Then after s successes and f failures its next probability is 1/(b+s+f+1).
In B the posterior is Beta(1+s,b+f), with predictive probability
(1+s)/(b+s+f+1). Histories containing a success can distinguish the models.
This additional observation scheme is not part of the original censored data.

## Planned synthetic experiments

- Exact arithmetic checks of telescoping survival, integrated beta
  probabilities, right-censored likelihood and the two intervention responses.
- Simulate observational cohorts independently under both mechanisms
  (direct Bernoulli attempt-age draws for A; one latent beta draw per individual
  and geometric first-success sampling for B). Compare empirical survival
  against the common theoretical law, not against an expectation of identical
  sample counts. Use seed 20261212, 100,000 trajectories per mechanism and
  horizons 10, 20, 50, 100, 200 and 500.
- Randomized landmark experiment at n = 100 and m = 100, with sensitivity to
  n in {10, 50, 100, 200} and m in {10, 50, 100, 200}. Simulate selected
  individuals under B using Beta(1,b+n), not the original unselected prior.
  Record enrollment, eligibility, assignment, successes, censoring and
  Monte Carlo uncertainty. Estimate reset-minus-control risk differences and
  compare them against the exact conditional estimands.
- Additional unrestricted-outcome experiment: distinguish predictive
  probabilities given success-containing histories, where A is extended as
  specified above. Report the assumptions separately from the primary
  first-success observation scheme.

Outputs should include analytical probability and intervention tables,
simulation counts and summaries, overlapping observational survival curves
and divergent intervention curves. Use the existing locked environment,
shared runner and publication handoff. No new dependencies, workflows or
external datasets are required for the analytical core.

## Limitations

This is an illustrative pair of structural models, not a proof that a
particular real-life failure process is caused by deterioration or latent
heterogeneity. Randomization can identify the response to a well-defined
intervention under its assumptions, not every possible explanation of failure.
A successful fit to first-success data is not evidence that either structural
mechanism is uniquely true. No empirical treatment effect is claimed.
