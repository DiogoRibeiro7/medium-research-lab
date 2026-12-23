# Productive investment, financial gains and labour taxation in Portugal

**Status:** active. First implementation: a credential-free, deterministic
statutory tax model. No empirical results or figures have been released.

## Research question and design

Distinguish three transactions: existing equity changing owners, new equity
financing, and actual expenditure on productive fixed assets. Compare the
personal statutory tax burden on employment income, ordinary dividends,
interest and qualifying realised securities gains in mainland Portugal under
calendar-year 2026 law at 23 December 2026. A separate integrated comparison
uses a common illustrative employer cost or pre-corporate-tax profit. A
literature review will examine the mechanisms linking tax relief and real
investment; this model does not estimate a causal effect.

The accounting comparison uses ESA 2010 and hypothetical transactions; the
tax simulation uses explicit law parameters and stylised nominal euro inputs,
not survey microdata or a downloaded dataset. There is no data acquisition,
new data contract or invented pin in this PR. A search of the canonical
registry for Portugal IRS did not identify a directly compatible statutory
parameter table. The statutory sources are documented in [sources.md](sources.md).
Before any optional empirical data are acquired or reused, search the registry
and analytical platform and record verified exact vintages.

### Estimands and population

- A single mainland resident, no dependants, general regime, annual 2026
  income. Exclude special regimes, cross-border withholding/credits, housing
  and cryptoassets.
- Personal tax on a common gross wage, gross dividend/interest or net
  securities gain; distinguish gross wages from taxable income. Compare
  average effective rates first, marginal rates separately.
- Isolated securities transactions with one holding-age/eligibility class
  and no other gains or brought-forward losses. Original acquisition basis
  adjustments and eligible costs are reflected in the caller's net balance.
- Sensitivity to an explicitly supplied already-computed other taxable base
  for aggregation. This is incremental IRS holding that base fixed, not a
  full mixed-income household tax calculation.
- Salary-only general payroll: employee and employer social contributions
  are separate from IRS, and the denominator for the labour-cost wedge is
  total employer cost. Contributions confer social-insurance entitlements;
  this calculation does not price them or cash benefits.
- Integrated domestic-company illustration: common pre-tax profit,
  configurable assumed corporate tax rate, immediate full distribution
  and ordinary dividend taxation; no surtaxes, credits or reduced IRC
  and no claim that the burden is borne by a particular economic actor.

### Implemented model

| Component | Method |
| --- | --- |
| Ordinary IRS | Continuous integration of Article 68 marginal brackets; official rounded column B recorded for verification |
| Solidarity | Article 68-A slices above statutory thresholds |
| Gain relief | Article 43(5); calendar anniversary boundaries; strictly after two years, inclusive at five and eight |
| Short holding | Article 72(14); under 365 days and total taxable base including positive balance reaches top threshold |
| Capital | Ordinary dividends and interest at standard separate rate, explicit aggregation scenarios; Article 40-A for eligible dividends |
| Employment | Article 25 deduction; Article 70 salary-only minimum-existence abatement; ordinary payroll contributions; optional documented Article 78-B general expenses |
| Integrated profits | Configurable IRC followed by eligible domestic shareholder dividend taxation |

All calculations use Decimal arithmetic with no result-level cent rounding.
The continuous bracket approximation differs slightly from the statutory
formula using rounded average rates; tests bound the discrepancy. Results
are stylised statutory schedules, not final assessments or personalised tax
advice. Other personal credits, minimum collection/settlement rounding,
municipal changes, unequal social contribution bases, tax treaties and
mixed portfolios/holding ages are excluded. Mixed-income minimum-existence
recalculation, loss carryforwards, inflation and annualised multi-year
cash-flow scenarios remain for subsequent work. Do not interpret the
incremental IRS on a fixed other-income base as a person's full tax bill.

### Verification

Run the focused tests from the repository root:

    python -m unittest discover -s tests -p test_productive_investment_tax.py
    poetry run pytest tests/test_productive_investment_tax.py

The second command is the standard repository test environment. Tests cover
manual bracket calculations, boundary conditions, source-rate cross-checks,
securities holding dates, aggregation and mainland/general scheme
assumptions, separate social contributions, integrated profit cash-flow
identities and invalid inputs. No external provider is called.

### Next stages

1. Review and merge this statutory core. Expand source-led validation with
   independently calculated reference cases and remaining sensitivity
   scenarios (including Article 70 mixed-income restrictions and full
   treatment of losses only if correctly supported).
2. Produce a deterministic scenario grid with labelled common bases, tax
   and contribution components, short/long holding scenarios, inflation and
   annualised multi-year comparisons. Benchmark against published OECD cases
   with matching year/household/rate assumptions; do not compare different
   years as if identical.
3. Generate original publication figures and verify execution/replay through
   the shared lab runner. Use exact commit/release/evidence links.
4. Editorial manuscript, author review and publication in the private
   editorial repository. No numerical finding is asserted by this design.
