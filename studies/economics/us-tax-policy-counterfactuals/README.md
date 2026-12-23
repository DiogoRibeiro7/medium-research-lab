# Taxation, economic growth and public debt: dynamic US counterfactuals

Status: Gate 08, scoped implementation complete (PR 10/10), pending owner review. See the [publication evidence and conclusions](publication/README.md). Full legislative and causal policy paths remain unresolved; the quantitative comparison ends in FY2025.

## Question and scope

Reconstruct alternative trajectories of US federal debt held by the public,
real and nominal GDP, and private investment from fiscal year 1981 through
FY2026, initialized from the observed end-FY1980 debt stock. Use the latest
verified vintage for historical data; mark preliminary FY2026 observations,
or stop the observed comparison at the latest complete year if FY2026
coverage is insufficient. Model estimation may use quarterly post-war
observations from 1947 onward where comparable series and identification
data permit; publish the actual estimation sample and missingness.

The estimand is the difference between observed and conditional
counterfactual outcomes under specified federal tax legislation paths.
Primary endpoints are end-of-period debt held by the public in nominal USD
and percent of nominal GDP, and cumulative real GDP and investment
differences (in consistent constant-price units). Report annual trajectories
as well as terminal differences. Secondary outcomes include the primary
balance, tax receipts, consumption, employment, inflation, effective
borrowing rates and interest costs. Distinguish gross debt from debt held
by the public and real output from nominal fiscal amounts. Align fiscal-year
flows, stocks, calendar-quarter activity and legislative effective dates
explicitly; never combine unmatched denominators.

This is an academic exercise, not a test of political allegiance. Neither
the sign nor the magnitude of the economic or fiscal effects is imposed.
All consequential federal tax legislation enters the baseline irrespective
of party; attribution is to identified statutory provisions, not a
presidential average. Do not equate an enactment-date legislative score
with a realized exogenous shock or a permanent revenue loss.

## Intervention scenarios

- S0: observed baseline, with the historical policy mix and reconciliation
  of debt, primary balances, net interest and stock-flow adjustments.
- S1: remove the specified Reagan-era discretionary net tax reductions
  (begin with ERTA 1981; identify subsequent offsets and interactions,
  including the 1986 reform, rather than calling every rate reduction a net
  tax cut).
- S2: remove the 2001 and 2003 Bush tax reductions and attributable
  extensions/permanence, including provisions enacted under later
  administrations.
- S3: remove the 2017 Tax Cuts and Jobs Act reductions; identify subsequent
  amendments and expirations.
- S4: remove the incremental 2025 tax reductions and extensions relative
  to a documented pre-enactment baseline. Do not count the same revenue
  effect again in S3 or S5 or confuse spending provisions with tax changes.
- S5: jointly remove the targeted reductions using a reconciled provision
  history, not the sum of independent dynamic simulations.
- S6: revenue-neutral variants of targeted reforms, where a defensible
  replacement tax mix and scoring basis can be specified. This is a
  conditional sensitivity exercise, not a unique counterfactual.

For each intervention, document the legal provision, enactment and effective
dates, tax base, scheduled phase-ins/outs, indexing, extensions, baseline
and score vintage. Preserve inflation indexing or test its removal
separately. Keep non-targeted legislation and contemporaneous expenditure
in the fixed-policy benchmark insofar as logically compatible; test
alternative treatments of dependent offsets and replacement policies.
Distinguish a no-cut regime from a regime that reverses both cuts and
subsequent tax increases. Historical non-tax shocks are held common where
identifiable, not historical macroeconomic outcomes. Do not silently
assume the same tax base, growth or borrowing rate in the dynamic models.

## Model sequence

M0 — mechanical accounting, explicitly noncausal. With nominal opening
debt D, effective interest r, primary expenditure G, receipts T and
stock-flow adjustment A, reconcile D[t] = (1+r[t]) D[t-1] + G[t] - T[t] + A[t].
Use verified legislative revenue paths and report assumptions outside
the scoring window. Carry interest savings without double-counting
scored debt service; test exact reconciliation and zero-shock identity.
Do not claim the debt would actually have followed this path.
See [M0 accounting](m0.md) for reproduction instructions and conditional results.

M1 — dynamic econometric evidence. Replicate a feasible published
narrative-tax-shock specification (Romer and Romer as first candidate)
before extensions. Estimate parsimonious local projections or IV local
projections where valid independent instruments exist, with documented
information sets, lag selection and horizons. Separate personal, corporate
and other tax changes only where sample and instruments support it.
Identify anticipated versus unanticipated changes, endogenous responses,
instrument strength and plausible exclusion failures; check pretrends,
structural stability, residual dependence and sensitivity to crisis
observations. Use appropriate time-series inference, including block
bootstrap or other defensible dependence-robust intervals. Report weak
identification or failed replication, not a preferred causal coefficient.
See the [M1 replication record](m1-benchmark.md) for the exact sample and data gap.
See [M1 conditional responses](m1-responses.md) for reconstructed narrative shocks and robustness diagnostics.
Avoid double-counting GDP-mediated revenue and separately estimated
revenue responses.

M2 — bounded semi-structural simulation, not a new general-purpose DSGE
platform. Calibrate/estimate a transparent system linking consumption,
investment and capital accumulation, output and taxable bases, effective
tax rates, labor and productivity responses as supported, inflation,
borrowing rates, debt service and fiscal/monetary rules. Allow private
investment incentives and lower public borrowing/crowding out to operate
in either direction. Specify model closure, expectations/anticipation,
initial states and non-tax shocks. Reconstruct the observed baseline
before simulating S1–S5; allow stabilizers and alternative fiscal/monetary
rules, distinguishing fixed-policy experiments from policy-response
experiments. Use M1 and independent empirical literature as validation or
calibration constraints, not proof of structural invariance. Revenue-neutral
S6 is conditional on feasible data and model identification.
If identification is weak, publish conditional simulations or bounds
rather than invent a point-identified counterfactual.
See [M2 dynamic simulation](m2.md) for conditional paths and closure assumptions.

M3 — uncertainty and robustness. Propagate correlated parameter
uncertainty, uncertainty in legislative scores and persistence, initial
conditions and model-specification uncertainty separately. Compare
alternative fiscal/monetary closure, supply and demand responses and
interest-rate dynamics; include a no-feedback M0 reference. Report
conditional intervals with their interpretation, failed draws and model
disagreement. Use deterministic seeds, predeclared convergence checks
and feasible compute budgets. Never label scenario ranges as statistical
confidence intervals or present calibrated distributions as empirically
identified probabilities. See [M3 uncertainty](m3.md) for conditional bootstrap intervals and scenario sensitivity.

## Inputs and provenance

Candidate inputs (not registered or validated by this PR): CBO and OMB
historical budget tables; Treasury debt and historical revenue-effect
scores (Treasury OTA Working Paper 81); BEA national accounts; FRED
macro and fiscal series; JCT legislative scores; Congressional legislative
texts; narrative tax-shock replication materials for Romer and Romer
(2010, DOI 10.1257/aer.100.3.763) and Mertens and Ravn (2013, DOI
10.1257/aer.103.4.1212). Verify source versions, definitions, availability,
coverage, license and existing dataset contracts before acquisition.
These are discovery leads, not verified coverage or inputs.

Reuse the central data registry and data-platform-lab access contracts;
register only genuine gaps upstream and pin immutable verified vintages.
Keep provider access, credentials, data dumps, private editorial material
and independent workflows out of this repository. Use the shared locked
environment and offline validation. Do not change shared infrastructure
unless a demonstrated blocker is approved under the roadmap.

## Execution and completion

The [roadmap](ROADMAP.md) defines eight sequential milestones, a planned
ten-PR implementation budget and explicit acceptance gates. No numerical
claims are authorized by registration of this protocol. Record changes to
the design before looking at results where possible, distinguish exploratory
analysis, and retain negative findings and model limitations. A complete
study can legitimately conclude that the available evidence does not
identify a unique counterfactual.

Publication-ready evidence is released only after owner review, provenance
verification and reproducible execution. Manuscripts remain in the
separate editorial repository.
