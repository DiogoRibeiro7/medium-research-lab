# Who pays a tax: statutory and economic incidence measured in EU data

Status: active. Part 1 has a recorded design, a canonical data snapshot and a
provisional analysis run outside the runner; its formal runner evidence waits
for data-platform curation (see Part 1 status below).

## Programme

The law names who sends a tax to the state (statutory incidence). Prices and
wages decide who ends up poorer (economic incidence). The programme measures
the gap between the two for six taxes, each with an EU-wide panel and one
case country. The quantity response that creates excess burden is measured
inside each part rather than in a separate study.

| Part | Tax | Case | Planned method | Status |
| --- | --- | --- | --- | --- |
| 1 | Social contributions | Romania 2018, Lithuania 2019 | Synthetic control | Provisional results |
| 2 | VAT | Germany 2020 cut and reversal | Event study against HICP at constant tax rates | Planned |
| 3 | Fuel excise | Italy, 2022 and 2026 cuts | Synthetic difference-in-differences, EU Weekly Oil Bulletin | Planned |
| 4 | Sugar-sweetened beverage taxes | Poland 2021 | Synthetic control on HICP soft-drink prices | Planned |
| 5 | Property transfer duties | France, 2025 départemental rise | Staggered difference-in-differences on DVF transactions | Planned |
| 6 | Corporate income tax | Hungary 2017 | Event study, identification limits | Planned |

Each part records its design here before data are acquired. Inputs follow
the shared order: canonical registry snapshot, data-platform curation and an
`article-data.json` contract resolved offline by the runner. Manuscripts stay
in the private editorial repository.

## Part 1: a payroll tax that changed only its payer

### Question

On 1 January 2018 Romania moved almost all social contributions from employers
to employees. On 1 January 2019 Lithuania did the same. In a competitive labour
market with no frictions, the statutory side is irrelevant: gross wages rise by
exactly the amount the employer stops paying, and both the employer's cost and
the worker's net pay are unchanged. The two reforms test that prediction
directly, because the total contribution rate barely moved while the name on
the bill changed.

Lithuania required every employer to multiply gross pay by 1.289, so the
outcome was fixed by law and serves as a positive control for the method.
Romania raised the minimum wage and asked the private sector to renegotiate,
but did not mandate a conversion, so the outcome there was decided by
employers and workers.

### Statutory rates (to be cited from primary or official sources in the manuscript)

| | Romania 2017 | Romania 2018 | Lithuania 2018 | Lithuania 2019 |
| --- | --- | --- | --- | --- |
| Employer contributions, % of gross | 22.75 | 2.25 | 31.18 | 1.79 |
| Employee contributions, % of gross | 16.5 | 35 | 9 | 19.5 |
| Personal income tax rate, % | 16 | 10 | 15 | 20 (base differs) |
| Mandated gross-up | No | No | No | ×1.289 |

Sources consulted for the design: [KPMG Flash Alert 2017-173](https://assets.kpmg.com/content/dam/kpmg/xx/pdf/2017/11/fa17-173.pdf),
[LIS newsletter 27 (Romania)](https://www.lisdatacenter.org/newsletter/nl-2023-27-im-2/),
[LIS newsletter 27 (Lithuania)](https://www.lisdatacenter.org/newsletter/nl-2023-27-im-3/),
[OECD Taxing Wages 2020](https://www.oecd.org/en/publications/2020/04/taxing-wages-2020_6a65f91b/full-report/component-8.html)
and [Grant Thornton Lithuania, Tax Reform in 2019](https://www.grantthornton.lt/globalassets/1.-member-firms/lithuania/pdf/tax-reform-2019.pdf).
Exact rates, caps and exemptions are verified again against official texts
before any result is reported.

### Estimand

Let *m* be the change in log hourly labour cost that would occur if gross pay
did not move at all (employers keep the whole cut):

- Romania: *m* = ln(1.0225 / 1.2275) = −0.1827
- Lithuania: *m* = ln(1.0179 / 1.3118) = −0.2537

Let *g* be the average post-reform gap between the treated country's log
labour cost index and its synthetic counterfactual. The pass-back share is

    theta = 1 − g / m

*theta* = 1 means full conversion into gross pay (statutory incidence
irrelevant, labour cost unchanged). *theta* = 0 means gross pay did not move
and employers kept the whole cut. Values above 1 mean labour cost rose relative
to the counterfactual.

A second, independent estimate uses the wage component: *theta_w* = *g_w* / (−*m*),
where *g_w* is the post-reform gap in the log wages-and-salaries index. The
two estimates should agree if the reform is the only shock to the cost mix.
Net pay is derived, not estimated: for Romania, ignoring personal deductions,
ln(net after / net before) = *theta* × 0.1827 + ln(0.65 × 0.90 / (0.835 × 0.84)),
which is about +0.1 % at *theta* = 1 and about −16.6 % at *theta* = 0.

### Data

- Eurostat labour cost index, quarterly, `lc_lci_r2_q`: index 2020 = 100,
  seasonally and calendar adjusted (`SCA`), components `D1_D4_MD5` (total),
  `D11` (wages and salaries) and `D12_D4_MD5` (other labour costs), business
  economy `B-N` and NACE sections B to N, EU-27 member states, 2010-Q1 to latest.
- Eurostat labour cost levels, annual, `lc_lci_lev`: euros per hour by component,
  used for the donor screen and the observed change in the non-wage share.
- Eurostat minimum wages, `earn_mw_cur`, for the Romanian minimum-wage
  confounder.

The business economy (`B-N`) excludes public administration, education and
health, which removes Romania's 2018 public-sector pay law from the primary
outcome.

### Design

- Windows: Romania pre 2010-Q1 to 2017-Q4, post 2018-Q1 to 2019-Q4. Lithuania
  pre 2010-Q1 to 2018-Q4, post 2019-Q1 to 2019-Q4. Post-periods stop before
  2020 because the pandemic changed hourly labour cost through hours and
  composition. Extensions to 2020 and later are secondary and labelled.
- Outcome: log index rebased to the mean of the four last pre-reform quarters.
- Donor pool: EU-27 member states with complete series, excluding the other
  treated country and any member state whose non-wage share of labour cost in
  the business economy (`lc_lci_lev`) changed by more than 2 percentage points
  between 2016 and 2019. The rule removes donors with their own statutory
  payroll changes and is applied before outcomes are compared.
- Estimators: (a) synthetic control with weights on the simplex, matched on the
  full pre-period path; (b) demeaned synthetic control, which allows a constant
  level difference. Primary is (a). If the treated pre-period RMSPE exceeds
  twice the median placebo pre-period RMSPE, the treated country lies outside
  the donors' range and (b) on log indices with each country's linear
  pre-period trend removed becomes primary. The rule is fixed here.
- Inference: placebo in space. Each donor is treated as if reformed on the same
  date with the remaining donors; the treated country's post/pre RMSPE ratio is
  ranked among all units, giving a permutation p-value of rank / (J + 1).
  Placebo gaps also give the band shown around *theta*.
- Positive control: Lithuania's *theta* should be close to 1 because the
  conversion was mandated. A value far from 1 indicates a problem with the
  method or the data, and Romania's estimate is then not reported as a finding.
- Heterogeneity (descriptive): Romania's *theta* by NACE section, with the same
  placebo bands. Section F (construction) is flagged after 2019-Q1 because of
  Romania's sector-specific tax exemptions from that date.

### Competing explanations

- **Minimum wage.** Romania raised the gross minimum wage by about 31 % on
  1 January 2018. For a minimum-wage worker the employer's cost rose even after
  the contribution cut, so *theta* above 1 in low-wage sections may reflect the
  minimum wage rather than bargaining. Minimum-wage bite by section is reported
  alongside.
- **Anticipation.** The reform was announced in late 2017. A robustness run ends
  the pre-period in 2017-Q3.
- **Recording breaks.** Eurostat flags in 2018 (Romania) and 2019 (Lithuania)
  are reported. The `lc_lci_lev` non-wage share gives an independent check that
  the statutory shift appears in the data.
- **Shocks to donors.** The donor screen and the leave-one-out synthetic control
  (dropping each donor with positive weight in turn) are reported.
- **Caps and exemptions.** Statutory rates apply to most but not all pay;
  Lithuania introduced a contribution ceiling in 2019. *m* is therefore an
  approximation, and the observed non-wage share change is reported next to it.

### Limitations

Aggregate indices show the average outcome, not the distribution: reports of
lower net pay for some Romanian private-sector workers in January 2018 cannot
be confirmed or rejected with these data. Net pay is derived from statutory
rates. Two treated countries and a short pre-pandemic post-period limit
precision. The result describes these two reforms, not payroll taxes in general.

### Status and reproduction

- Canonical inputs: registry dataset `eurostat-payroll-contribution-shift-2026-12-08`
  (three Eurostat JSON-stat responses retrieved 2026-12-08). The analysis checks
  each file's SHA-256 against `parts/payroll-contribution-shift/config.json`.
- Data-platform curation and the `article-data.json` contract do not exist yet,
  so there is no `run.json` and no runner manifest. Until then the analysis runs
  directly against a verified registry checkout and its outputs are provisional:

      poetry sync --extras figures
      poetry run python studies/economics/eu-tax-incidence/parts/payroll-contribution-shift/analysis.py \
        --config studies/economics/eu-tax-incidence/parts/payroll-contribution-shift/config.json \
        --registry-root ../data --output-dir ../payroll-contribution-shift-run

  Two runs in the same environment produced byte-identical outputs.
- The synthetic control solver (`medium_research.synthetic_control`) is an exact
  primal active-set method on the simplex, with placebo-in-space inference.

### Deviations from the recorded design

1. **Donor screen.** `lc_lci_lev` publishes the non-wage share only for Labour
   Cost Survey years (2008, 2012, 2016) and from 2020 onwards, and 2020 is
   distorted by pandemic wage subsidies. The screen therefore uses the change in
   ln(other labour costs / wages and salaries) from the quarterly index between
   the 2016 and 2019 annual means, with the threshold set to the equivalent of
   2 percentage points of share at the donor median 2016 share (22.25 %), that is
   0.112. Excluded: Finland, Hungary, Luxembourg. Malta has an incomplete series.
   The screen was applied before outcomes were compared.
2. **Positive control.** The recorded design used Lithuania's *theta* from total
   labour cost as the positive control. It came out at 0.79, outside the placebo
   range (0.93 to 1.04). The wage-side estimate, *theta_w* = 0.96, is inside its
   placebo range (0.94 to 1.05), so wages moved as the law required. The survey
   levels show why the total does not: Lithuania's other labour costs were
   0.445 of wages in 2018, 13.4 points more than the 31.18 % employer rate, and
   fell to 0.065 in 2019, 4.7 points above the new rate. Other labour costs that
   are not employer contributions fell as well, which the statutory benchmark *m*
   does not describe. Romania passes the same check: 2.3 points before, 2.7 after.
   Romania's estimate is reported with this caveat, and Lithuania is read through
   wages. This is a judgement made after seeing the data and is flagged as such.

### Provisional results (not runner evidence)

- **Romania** (fallback specification, as the rule required: plain pre-period
  RMSPE 0.024 against a threshold of 0.015): *theta* = 1.12, placebo range 0.84 to
  1.29; *theta_w* = 0.99. Neutrality is not rejected (RMSPE-ratio p = 0.45); full
  retention by employers is rejected at the smallest attainable level (p = 1/22).
  Annual labour cost growth was 12.8 % in 2017, 12.9 % in 2018 and 13.0 % in 2019,
  while wages and salaries grew 33.7 % in 2018. All robustness variants give
  *theta* between 1.11 and 1.33.
- **Lithuania**: wages rose 0.243 log points relative to the synthetic control,
  against ln(1.289) = 0.254 required by law.
- **Romania by sector**: estimates cluster at or above 1. The three lowest are
  mining (0.79), administrative services (0.80) and accommodation and food (0.97),
  all within placebo noise of 1. Construction (1.89) is flagged for its 2019
  exemptions.
