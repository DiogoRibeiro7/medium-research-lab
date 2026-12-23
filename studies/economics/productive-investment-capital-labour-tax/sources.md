# Statutory source ledger — mainland Portugal, calendar 2026

Reference date: 23 December 2026. All links below were consulted during
source review for the statutory model. Numerical values are law parameters,
not newly estimated empirical results. No public dataset was downloaded.

| Rule | Parameter / modelling interpretation | Source |
| --- | --- | --- |
| Article 68 CIRS | Bracket endpoints, marginal rates and rounded average rates in force after 4 Nov 2026 | [Decree-Law 212/2026, 4 November](https://diariodarepublica.pt/dr/detalhe/decreto-lei/212-2026-1190825214), [AT consolidated Article 68](https://info.portaldasfinancas.gov.pt/pt/informacao_fiscal/codigos_tributarios/cirs_rep/Pages/irs68.aspx) |
| Article 68-A CIRS | 2.5% on taxable income above EUR 80,000 through EUR 250,000; 5% on the excess over EUR 250,000 | [AT Article 68-A](https://info.portaldasfinancas.gov.pt/pt/informacao_fiscal/codigos_tributarios/cirs_rep/Pages/irs68a.aspx) |
| Articles 71 and 72 CIRS | ordinary domestic capital income and covered net securities gains: 28% separate taxation | [AT Article 71](https://info.portaldasfinancas.gov.pt/pt/informacao_fiscal/codigos_tributarios/cirs_rep/Pages/irs71.aspx), [AT Article 72](https://info.portaldasfinancas.gov.pt/pt/informacao_fiscal/codigos_tributarios/Cirs_Rep/Pages/irs72.aspx) |
| Article 43(5) CIRS | eligibility limited to specified listed securities or open investment fund units; exclusions of 10%, 20%, 30% at the applicable calendar holding periods | [AT Article 43](https://info.portaldasfinancas.gov.pt/pt/informacao_fiscal/codigos_tributarios/cirs_rep/Pages/irs43.aspx), Law 31/2024 |
| Article 72(14) CIRS | mandatory aggregation of covered positive balance below 365 days at taxable-income threshold including balance | [AT Article 72](https://info.portaldasfinancas.gov.pt/pt/informacao_fiscal/codigos_tributarios/Cirs_Rep/Pages/irs72.aspx) |
| Article 40-A CIRS | qualified dividends: half inclusion if aggregated, not a half rate on separate taxation | [AT Article 40-A](https://info.portaldasfinancas.gov.pt/pt/informacao_fiscal/codigos_tributarios/cirs_rep/Pages/irs40a.aspx) |
| Article 55 CIRS | negative securities balance may carry forward for five subsequent years when aggregated; no inter-year carryforward in this implementation | [AT Article 55](https://info.portaldasfinancas.gov.pt/pt/informacao_fiscal/codigos_tributarios/cirs_rep/Pages/irs55.aspx) |
| IAS 2026 | EUR 537.13 | [Portaria 480-A/2025/1](https://files.diariodarepublica.pt/1s/2025/12/25001/0000200002.pdf) |
| Article 25 CIRS | salary deduction capped at gross income; larger of 8.54 IAS and mandatory employee contributions | [AT Article 25](https://info.portaldasfinancas.gov.pt/pt/informacao_fiscal/codigos_tributarios/cirs_rep/pages/irs25.aspx) |
| Article 70 CIRS | minimum-existence reference, three-piece abatement, household income exclusion, floor/ceiling | [AT Article 70](https://info.portaldasfinancas.gov.pt/pt/informacao_fiscal/codigos_tributarios/cirs_rep/Pages/irs70.aspx), [DR consolidated Article 70](https://diariodarepublica.pt/dr/legislacao-consolidada/lei/2014-70048167-1000777568) |
| Article 78-B CIRS | 35% of qualifying documented family general expenses, EUR 250 cap for baseline | [AT Article 78-B](https://info.portaldasfinancas.gov.pt/pt/informacao_fiscal/codigos_tributarios/cirs_rep/Pages/irs78b.aspx) |
| Social contributions | 11% worker and 23.75% employer of covered gross pay, general scheme | [Contributory Code Article 53](https://diariodarepublica.pt/dr/legislacao-consolidada/lei/2009-34514575-43545575) |
| General IRC 2026 | 19% general national rate, under transitional law; scenario excludes local/state surtax and other relief | [AT CIRC Article 87 and transitional provision](https://info.portaldasfinancas.gov.pt/pt/informacao_fiscal/codigos_tributarios/CIRC_2R/Pages/irc87.aspx) |

## Calculation conventions

### Progressive IRS

The code uses the marginal schedule as the primary research estimand and
integrates continuously. The statutory Article 68(2) uses rounded average
rates for completed brackets. For a stylised schedule these agree up to the
small rounding differences tested at all boundaries; the model does not
claim to reproduce cent-exact tax authority settlement.

### Minimum-existence salary-only calculation

Let R be the reference, d the specific deduction, c the general-expense
credit cap, t the first marginal rate and b its upper limit. The Article
70 breakpoint L is R + (b - c/t)/3.60, which is the common intersection
of the second and third abatement expressions in Article 70(2).
This clarifies the fraction/parentheses in the web rendering of Article
70(3). The three branches are R-d-c/t, R-2.60(gross-R)-d-c/t, and
L-b-1.35(gross-L)-d, respectively. Clamp to [0, gross-d]; set to zero
above the single-person gross-income limit in Article 70(4)(a).
The statutory cap c is not the amount of credit actually claimed, which
is computed separately from documented expenses. This function covers
only a single person with salary as the sole income.

### Securities

The two-year exclusion boundary is strict; five and eight years are
inclusive. The distinct short-holding test uses elapsed days, not the
one-year anniversary. February 29 anniversaries are represented as the
last day of February when necessary. Article 43(5) relief is separately
parameterised from Article 72(14) aggregation; an isolated homogeneous
negative balance creates no current tax but loss reporting/aggregation
requirements and five-year carryforward are outside scope. Nonqualifying
securities scenarios mean ordinary fully included gains (not the special
unlisted small/micro-enterprise rules).

## Context and future benchmarks

- [Eurostat ESA 2010 Chapter 3](https://ec.europa.eu/eurostat/esa2010/chapter/view/3/)
  and [Chapter 5](https://ec.europa.eu/eurostat/esa2010/chapter/view/5/):
  real capital formation versus changes in financial claims.
- [OECD Portugal Economic Survey 2026](https://www.oecd.org/en/publications/oecd-economic-surveys-portugal-2026_025b3445-en/full-report/strengthening-fiscal-policy-and-long-term-growth_0e777c26.html):
  policy discussion, not a replacement for statute.
- [Hourani et al. (2023), OECD working paper](https://doi.org/10.1787/04f8d936-en):
  comparable stylised labour/capital effective rates and integrated company
  taxation. Distinguish their reference year from the new model.
