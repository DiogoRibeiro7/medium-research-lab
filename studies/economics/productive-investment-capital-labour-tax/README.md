# Productive investment, financial gains and labour taxation in Portugal

**Status:** active. Statutory model, executable scenario grid and four original
publication figures and a literature review. Numerical outputs are stylised,
not observations.
Verified locked-runner evidence remains pending.

## Research question and design

Distinguish three transactions: existing equity changing owners, new equity
financing, and actual expenditure on productive fixed assets. Compare the
personal statutory tax burden on employment income, ordinary dividends,
interest and qualifying realised securities gains in mainland Portugal under
calendar-year 2026 law at 23 December 2026. A separate integrated comparison
uses a common illustrative employer cost or pre-corporate-tax profit. A
[literature review](literature-review.md) examines the mechanisms linking tax
relief and real investment; this model does not estimate a causal effect.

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
recalculation and loss carryforwards remain outside the bounded scenario grid. Do not interpret the
incremental IRS on a fixed other-income base as a person's full tax bill.

## Scenario grid and outputs

The [configuration](config.json) and [run specification](run.json) make
all assumptions and outputs explicit. The runner uses data mode `none`,
no external data, no seed and the existing optional `figures` extra. The hypothetical
amounts, nominal returns and inflation inputs are not market forecasts or
historical observations.

| Output | Basis and scenario |
| --- | --- |
| `personal_tax.csv` | Same annual gross wage, gross dividend/interest or net realised gain before holding exclusion; separate IRS and employee/employer contributions, with distinct wage-credit scenarios |
| `integrated_burden.csv` | Same employer cost or pre-IRC domestic profit; national 19% IRC scenario and a 25% stress assumption, with separate/aggregated eligible dividends |
| `aggregation_sensitivity.csv` | Same positive security gain, other already-taxable income held fixed; 364 vs 365 days and longer holding periods, explicit elections and mandatory outcomes |
| `timing_inflation.csv` | Same hypothetical initial principal, return and horizon; annual flat taxation, flat taxation at exit, holding-period relief, and eligible Article 50 2026 basis correction |
| `lump_vs_annual.csv` | Same total nominal income, received as equal end-of-year gross wages or a single terminal net gain (excluding principal) |
| `summary.json` | Sampled tax-rate crossing intervals, selected personal scenarios and output row counts |

### Publication figures

The default entrypoint exports these four original figures with the shared
UltraPlot house style. Each directory under `figures/` contains
`medium.png`, `print.pdf` and `figure.json` (caption, alt text, source and
format metadata). All twelve files are declared in the run specification.

| Figure ID | Scientific content |
| --- | --- |
| `follow-the-money` | Three hypothetical EUR 100 cash flows: existing equity transfer, new financing and acquisition of newly produced equipment |
| `personal-tax-rates` | Personal average IRS and employee contributions on the same gross pay or realised net gain; separate short-holding aggregation panel |
| `integrated-burden` | Six stacked partitions of matched employer cost or pre-IRC profit at EUR 30k, 100k and 250k |
| `timing-and-inflation` | Real annualised returns at hypothetical 5% nominal return: horizon at 2% inflation, and inflation at eight years |

The conceptual illustration uses ESA 2010. The quantitative figures read the
exact serialized CSVs from the current run. The no-tax line is a mathematical
benchmark. All four are theoretical, not evidence of observed behaviour.
SSC means social security contributions. Holding-age relief and Article 50
indexation are conditional on statutory eligibility. The figure captions
are part of the scientific content; do not strip the qualifications.

The four `medium.png` files are committed in `publication/figures/`
(one PNG per figure ID) so the Medium manuscript can link them at public,
commit-pinned addresses. They are byte-identical to the verified locked
preview (run 51403814766); their SHA-256 values are recorded in the
manuscript README. `publication/cover.jpg` is the article's editorial
cover illustration, not a research output.

The publication selections and captions are specific to the declared
configuration. Use `--tables-only` for alternative configurations and
standard-library checks. This mode is deliberately not the complete
publication run or a valid bundle for the shared runner.

### Denominators and scope

Rates are fractions, not percentages. In the personal comparison, the
denominator is the gross personal wage/dividend/interest or the realised net
gain before the holding exclusion (after any acquisition-basis correction).
Employer SSC is disclosed but not included in the personal wage burden.
The integrated analysis uses an intentionally matched resource amount:
employer cost for a worker, pre-IRC profit for a domestic company. This
is a stylised accounting comparison, not a causal counterfactual or an
estimate of who ultimately bears a tax.

The salary-only primary scenario assumes EUR 1,000 in documented eligible
general expenses, capped as prescribed; a zero-credit sensitivity is
available. Aggregated capital scenarios do not model general household
credits. The results are not final return assessments. The field
`irs_increment_next_euro` is the modeled tax difference for one extra euro
at a fixed case, not a derivative or a statutory marginal rate. It can
capture discontinuities such as compulsory aggregation at the top-band
boundary. The crossing interval in the summary is only the first sampled
grid amount where **salary IRS alone**, after the modeled salary credit,
exceeds capital IRS under the indicated case; it is not an exact root or
a comparison of all taxpayers.

### Timing and inflation

Let P be initial principal, r the hypothetical nominal annual return,
i the hypothetical annual inflation rate, and n years. Gross terminal
wealth is P(1+r)^n; deflate any terminal amount by (1+i)^n. The annual
flat-tax benchmark reinvests P(1+r(1-t)) each year at the explicitly fixed
standard capital rate t; the deferred-flat case pays t on the nominal gain
only at exit. Both are accounting benchmarks with a constant-law assumption,
not a claim about actual tax rules in each preceding year. Compare them to
isolate the compounding effect of tax timing before varying the rate.

The two deferred-relief cases apply the 2026 statutory holding-age exclusion
to the gain at the reference sale date. The nominal-basis scenario assumes
no Article 50 correction. The other applies the official coefficient only
to eligible parts of capital held strictly more than 24 months. The selected
acquisition-year coefficients are transcribed in the configuration and cited
in [sources.md](sources.md). They are not hypothetical inflation factors;
do not infer eligibility for every ETF. The assumed inflation path is used
only as a purchasing-power sensitivity and need not equal actual historical
inflation or the official indexation coefficient.

The table reports nominal cash taxes summed across dates, terminal net
wealth, real gains and the annualised real net return. Summed nominal taxes
do not have a common payment date; use terminal wealth loss relative to
the no-tax benchmark to compare timing effects (includes foregone
reinvestment). The share of positive real pre-tax gain lost to taxation
and foregone reinvestment is blank when that denominator is non-positive.

The annual-wage versus single-terminal-gain example also explicitly fixes
the total gross nominal income. Calculate the purchasing-power value of
end-of-year annual wage flows and the final gain under the same assumed
inflation rate; the level annual nominal equivalent is net purchasing-power
value divided by the end-of-year annuity factor. This is not a comparison
of identical wealth, effort, risk, or opportunity cost. No salary growth,
reinvestment, fees, distributions, different historical laws, or loss
carryforward is assumed in this particular comparison.

### Verification

Run the focused tests from the repository root:

    python -m unittest discover -s tests -p test_productive_investment_tax.py
    poetry run pytest tests/test_productive_investment_tax.py

The second command is the standard repository test environment. For the
scenario outputs, run both focused test modules and a fresh analysis:

    python -m unittest discover -s tests -p 'test_productive_investment*.py'
    python studies/economics/productive-investment-capital-labour-tax/analysis.py --config studies/economics/productive-investment-capital-labour-tax/config.json --output-dir ../tax-scenarios-local --tables-only
    poetry install -E figures
    poetry run pytest tests/test_productive_investment_tax.py tests/test_productive_investment_scenarios.py
    poetry run medium-research run --spec studies/economics/productive-investment-capital-labour-tax/run.json --destination ../tax-scenarios-run
    poetry run medium-research reproduce --spec studies/economics/productive-investment-capital-labour-tax/run.json --destination ../tax-scenarios-replay --expected ../tax-scenarios-run/manifest.json

The last two commands require the locked environment and a clean checkout.
With the figures extra installed, the focused suite also runs the default
entrypoint twice, compares every declared output byte for byte and validates
figure metadata. The local standard-library run is not a substitute for
runner evidence. A manual preview of the full publication handoff can be
created after merge with the existing [study-release workflow](../../../.github/workflows/study-release.yml):

```bash
spec=studies/economics/productive-investment-capital-labour-tax/run.json
gh workflow run study-release.yml -R DiogoRibeiro7/medium-research-lab \
  -f spec="$spec" -f include="$(jq -r '.outputs | join(" ")' "$spec")" \
  -f tag=productive-investment-capital-labour-tax-v1 \
  -f extras=figures -f timeout=180 -f preview_only=true
```

This uploads a temporary review artifact, not a release or tag. Use it to
inspect exact source and replay fingerprints before requesting publication.
The OECD Taxing Wages 2026 country note uses 2025 rates and wage inputs;
do not call that a validation of the 2026 scenario. A like-for-like benchmark
requires the same reference year and household assumptions. Tests cover
manual bracket calculations, boundary conditions, source-rate cross-checks,
securities holding dates, aggregation and mainland/general scheme
assumptions, separate social contributions, integrated profit cash-flow
identities and invalid inputs. No external provider is called.

### Next stages

1. Statutory core, deterministic scenario grid and original figures implemented.
2. Complete locked-environment validation, replay and preview; pin the
   verified source and outputs before using figures as publication evidence.
3. Literature review completed: [mechanisms and empirical evidence](literature-review.md).
   Keep case-specific causal evidence separate from the statutory scenarios.
4. Editorial manuscript, author review and publication in the private
   editorial repository. No empirical finding is asserted by the scenarios.
