# Who pays a tax: statutory and economic incidence measured in EU data

Status: active. All six parts have runner evidence on curated platform
inputs. Parts 1, 2, 4 and 5 are released, Parts 3 and 6 are not yet.

## Programme

The law names who sends a tax to the state (statutory incidence). Prices and
wages decide who ends up poorer (economic incidence). The programme measures
the gap between the two for six taxes, each with an EU-wide panel and one
case country. The quantity response that creates excess burden is measured
inside each part rather than in a separate study.

| Part | Tax | Case | Planned method | Status |
| --- | --- | --- | --- | --- |
| 1 | Social contributions | Romania 2018, Lithuania 2019 | Synthetic control | Runner evidence |
| 2 | VAT | Germany 2020 cut and reversal | Stacked event study against HICP at constant tax rates | Runner evidence |
| 3 | Fuel excise | Italy, 2022 and 2026 cuts | Synthetic difference-in-differences, EU Weekly Oil Bulletin | Runner evidence |
| 4 | Sugar-sweetened beverage taxes | Poland 2021 | Synthetic control on HICP soft-drink prices | Runner evidence |
| 5 | Property transfer duties | France, 2025 départemental rise | Staggered difference-in-differences on DVF transactions | Runner evidence |
| 6 | Corporate income tax | Hungary 2017 | Event study, identification limits | Runner evidence |

Each part records its design here before data are acquired. Inputs follow
the shared order: canonical registry snapshot, data-platform curation and an
`article-data.json` contract resolved offline by the runner. Manuscripts stay
in the private editorial repository.

### Releases

A part with runner evidence is released by the owner-dispatched
[`study-release`](../../../.github/workflows/study-release.yml) workflow, one
tag per part, with every declared output as an asset. Its inputs are curated
tables, so the dispatch names the data-platform-lab commit whose jobs curate
them (`eu-tax-incidence`, `eu-wages-house-prices` for Part 1's minimum wages,
and `eu-tax-incidence-dvf`). The workflow rebuilds them from the public data
registry and refuses to run unless every pin of the part's `article-data.json`
matches ([publication handoff](../../../docs/architecture/publication-handoff.md)).
For Part 5:

    spec=studies/economics/eu-tax-incidence/parts/property-transfer-duties/run.json
    gh workflow run study-release.yml -R DiogoRibeiro7/medium-research-lab \
      -f spec="$spec" -f include="$(jq -r '.outputs | join(" ")' "$spec")" \
      -f tag=eu-tax-incidence-property-transfer-duties-v1 -f extras="figures platform" \
      -f timeout=600 -f platform_lab_commit=0bf12616ca76c3ad7734a5c1f905d988f0164d5d

Parts 1, 2 and 4 use the same command with their own `run.json` and the tags
`eu-tax-incidence-payroll-contribution-shift-v1`,
`eu-tax-incidence-vat-pass-through-v1` and `eu-tax-incidence-soft-drink-taxes-v1`.
At data-platform-lab `0bf1261`, the script rebuilt all three catalogues with the
contracts' hashes on Python 3.11 and Poetry 2.2.1, as on the hosted runner, and
the four parts ran, replayed and passed the handoff in 10 to 42 seconds, with
outputs byte-identical to their runner evidence.

Released on 10 December 2026 from source commit `05f96034a3677bad1cd368186e2612840b071127`
(Python 3.11.18), inputs rebuilt by data-platform-lab `0bf1261`:

- [`eu-tax-incidence-payroll-contribution-shift-v1`](https://github.com/DiogoRibeiro7/medium-research-lab/releases/tag/eu-tax-incidence-payroll-contribution-shift-v1),
  `publication.json` SHA-256 `8ebe9e826e382cfed407cf480782261741b6e00ba3d7ae40e3b9bc6c604988d8`
- [`eu-tax-incidence-vat-pass-through-v1`](https://github.com/DiogoRibeiro7/medium-research-lab/releases/tag/eu-tax-incidence-vat-pass-through-v1),
  `publication.json` SHA-256 `316b516e6abe1bcee8ea480edbb6582ad4369cf48879def3ad105342415bf671`
- [`eu-tax-incidence-soft-drink-taxes-v1`](https://github.com/DiogoRibeiro7/medium-research-lab/releases/tag/eu-tax-incidence-soft-drink-taxes-v1),
  `publication.json` SHA-256 `0f9236e2f2566eb978dcbfe5d22739e827c7f1a30f1bcac85e7a4d07f8498f28`
- [`eu-tax-incidence-property-transfer-duties-v1`](https://github.com/DiogoRibeiro7/medium-research-lab/releases/tag/eu-tax-incidence-property-transfer-duties-v1),
  `publication.json` SHA-256 `394e8a73ef6b720dae9de2893fd40a6c7aa9b7e8e5ebca3e9862edec4623931f`

Every result file and `figure.json` in the four releases is byte-identical to the
runner evidence above. The PNG and PDF figures were rendered on the hosted Ubuntu
runner, so their bytes differ from the evidence runs while showing the same values
(the font and operating-system condition in the figure guide). The first dispatch
(run 48563709905) stopped before publishing, because the registry's mirror script
needs PyYAML, fixed in #49.

Parts 3 and 6 read the Oil Bulletin and AMECO tables of the job
`eu-tax-incidence-oil-bulletin-ameco`, which needs the lakehouse adapters of
data-platform-lab `89cfa42` (#219), so they are dispatched with that commit:

    spec=studies/economics/eu-tax-incidence/parts/fuel-excise-pass-through/run.json
    gh workflow run study-release.yml -R DiogoRibeiro7/medium-research-lab -f spec="$spec" -f include="$(jq -r '.outputs | join(" ")' "$spec")" -f tag=eu-tax-incidence-fuel-excise-pass-through-v1 -f extras="figures platform" -f timeout=600 -f platform_lab_commit=89cfa42fdf9bcde2b3d3c4acdd0658eb68ccd632

Part 6 uses the same command with `parts/corporate-income-tax/run.json` and the
tag `eu-tax-incidence-corporate-income-tax-v1`. At `89cfa42` the script rebuilt
the three catalogues of the two contracts (`ffc3d41c…`, `f75a45cf…` and
`b4604b34…`) with the contracts' hashes on Python 3.11 and Poetry 2.2.1, and the
two parts ran, replayed and passed the handoff in 11 and 19 seconds, with every
result file and `figure.json` byte-identical to their runner evidence.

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
- Platform inputs: the data platform curates two of the three files in the
  `eu-tax-incidence` namespace (catalogue
  `f75a45cfac56ce3ce17f09deb7a0d525035ad2be50afc85b952430ba73877eb2`, registry
  commit `0c5ae37`): `eu-tax-incidence.lc_lci_r2_q` and `eu-tax-incidence.lc_lci_lev`.
  Minimum wages reuse `eu-wages-house-prices.earn_mw_cur` (catalogue
  `b4604b34391562e8ffbbe3fb97d28ce0ae3ba11ae22daca50f38b3fa5ae44ec0`): the same
  Eurostat release, and every one of the 1,836 cells of the payroll snapshot's
  `earn_mw_cur.json` is in it with the same value and flag. The contract
  `parts/payroll-contribution-shift/article-data.json` pins the catalogue and
  Parquet SHA-256 of each table and the columns used.
- Runner evidence: `parts/payroll-contribution-shift/run.json` (platform mode,
  14 declared outputs). With the three tables in the shared cache:

      poetry sync --extras platform --extras figures
      poetry run medium-research run --spec studies/economics/eu-tax-incidence/parts/payroll-contribution-shift/run.json \
        --destination ../payroll-contribution-shift-run --timeout 300
      poetry run medium-research reproduce --spec studies/economics/eu-tax-incidence/parts/payroll-contribution-shift/run.json \
        --destination ../payroll-contribution-shift-replay --expected ../payroll-contribution-shift-run/manifest.json --timeout 300

  At source commit `f914a750ef1cdc4f998a1085ab1e6bb5fee8e66a`, the run and the
  replay produced the same manifest (SHA-256
  `d36b522169ab9ae4780ff09224477311942acf8849c7c2cf0fd672733c1377fa`, Python
  3.13.18), with verified offline retrieval of all three tables. A run from a
  later commit records that commit instead, so its manifest hash differs. Every CSV and
  figure is byte-identical to the provisional run on the registry files, and
  `estimates.json` differs only in its provenance keys. The numbers below are
  therefore unchanged, and now runner evidence. The cache was filled from a
  local archive rebuilt with the platform's own curation and archival commands:
  its curation manifest (`818a2477…09c5`) and the seven Parquet hashes equal
  those of the hosted publication of 9 December 2026 (control-plane run
  48376430245), which accepted the job.
- The registry mode remains for checks against the raw snapshot:

      poetry run python studies/economics/eu-tax-incidence/parts/payroll-contribution-shift/analysis.py \
        --config studies/economics/eu-tax-incidence/parts/payroll-contribution-shift/config.json \
        --registry-root ../data --output-dir ../payroll-contribution-shift-check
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

### Results (runner evidence)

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

## Part 2: VAT pass-through measured against the HICP at constant tax rates

Design recorded on 8 December 2026, before the monthly price data were acquired.
Only dataset codes, classification codes and coverage dates were inspected.

### Question

When an EU member state changes VAT, how much of the change reaches consumer
prices, how fast, and do increases and decreases pass through by the same
amount? Germany's temporary cut of 1 July 2020 (19 % to 16 %, 7 % to 5 %) and
its reversal on 1 January 2021 are the case: the same tax went down and up
again six months apart.

### Statutory benchmark

Eurostat's HICP at constant tax rates (HICP-CT) holds product tax rates at
their level of the previous December and is computed on the assumption that a
tax change reaches prices in full and at once. For a country *c*, COICOP class
*k* and month *t*, the mechanical tax shock is

    s(c,k,t) = Δ ln HICP(c,k,t) − Δ ln HICP-CT(c,k,t)

which is the change in log prices that full and immediate pass-through of that
month's tax change would produce. It does not depend on how prices actually
responded. The observed response is measured on the HICP itself.

### Data

- `prc_hicp_midx`: HICP monthly index, 2015 = 100, ECOICOP version 1, 95 COICOP
  classes (four-digit codes), EU-27, 2002 to 2025 (archived series, final update
  February 2026).
- `prc_hicp_cind`: HICP-CT monthly index, same classes, countries and period.
- `prc_hicp_inw`: HICP item weights, for the expenditure-weighted German figure.

The archived ECOICOP version 1 series are used because they are final and cover
every month to December 2025. The version 2 series that replaced them from 2026
are not needed for a 2002 to 2025 window.

### Event definition

- Unit: country × COICOP class, monthly.
- Primary sample: the 95 classes minus those where excise duties dominate the
  tax shock or that belong to other parts of the series: alcoholic beverages
  (CP0211, CP0212, CP0213), soft drinks (CP0122, Part 4), household energy
  (CP0451 to CP0455) and fuels (CP0722, Part 3). Robustness includes them all.
- Event: a month with |*s*| ≥ 1 log point.
- Clean window: no other month with |*s*| ≥ 0.25 log points in the same unit
  from 12 months before to 12 months after the event. Germany's 2020 cut and
  reversal therefore fall outside the panel and are analysed separately.

### Estimand and estimator

For each event *e* in unit (*c*, *k*) at month *t0*, the controls are the same
class *k* in other member states with no |*s*| ≥ 0.25 log points in [*t0* − 12,
*t0* + 12] and complete data over the event window. At least five controls are
required. For horizon *h* from −6 to +12 months,

    D(e,h) = [ln P(c,k,t0+h) − ln P(c,k,t0−1)] − mean over controls of the same difference

and the cumulative pass-through at horizon *h* is the regression of *D* on *s*
through the origin across events:

    rho(h) = Σ s(e) D(e,h) / Σ s(e)²

estimated separately for increases (*s* > 0) and decreases (*s* < 0).
rho(h) = 1 means full pass-through by month *h*; 0 means none. Horizons −6 to −2
test for anticipation and pre-trends.

- Primary: rho(6) for increases and for decreases, and their difference.
- Secondary: rho(0), rho(3), rho(12), and rho by COICOP division where a
  division has at least 20 events.
- Inference: bootstrap over reform episodes (country × event month), 999
  replications, seed 20261208, percentile 90 % intervals. One VAT reform moves
  many classes at once, so episodes, not classes, are the independent units.

### Germany 2020

Classes with *s* ≤ −1 log point in July 2020 and *s* ≥ +1 log point in
January 2021. Controls: the same class in member states with no |*s*| ≥ 0.25
log points from January 2020 to June 2021. Cut pass-through: −*D* / |*s*| for
July to December 2020 relative to June 2020. Reversal pass-through: *D* / *s*
for January to June 2021 relative to December 2020. Reported unweighted and
weighted by German 2020 HICP item weights. Restaurant meals (CP1111) had a
separate VAT path in Germany from July 2020 and are reported apart.

### Competing explanations

- **Pandemic.** 2020 and 2021 shocks to demand and supply were common across
  countries for the same class; the same-class controls absorb what is common,
  not what is German.
- **Other price-setting changes in the same month.** Administered prices and
  excise changes coincide with some VAT reforms; the excise-dominated classes
  are excluded and included as a robustness check.
- **Threshold and window.** Robustness at 0.5 and 2 log points, a ±6-month clean
  window and median instead of mean controls.
- **Rounding.** Indices are published to two decimals, so shocks below a few
  hundredths of a log point are noise; the 1 log point threshold is far above it.

### Limitations

Class-level indices average over products with different VAT rates. The design
measures pass-through to consumer prices, not who bears the part not passed
through (margins, wages or suppliers). Results describe the VAT changes that
happened in the EU from 2003 to 2025, which differ from a hypothetical reform.

### Status and reproduction

- Canonical inputs: registry dataset `eurostat-hicp-constant-tax-2026-12-08`
  (seven Eurostat JSON-stat responses retrieved 2026-12-08, pinned by SHA-256 in
  `parts/vat-pass-through/config.json`).
- Platform inputs: `eu-tax-incidence.prc_hicp_midx`, `eu-tax-incidence.prc_hicp_cind`
  and `eu-tax-incidence.prc_hicp_inw` (catalogue
  `f75a45cfac56ce3ce17f09deb7a0d525035ad2be50afc85b952430ba73877eb2`). The first
  two append the three registry files of each index in file order. The contract
  `parts/vat-pass-through/article-data.json` pins them with the columns used.
- Runner evidence: `parts/vat-pass-through/run.json` (platform mode, seed 20261208,
  15 declared outputs). With the tables in the shared cache:

      poetry run medium-research run --spec studies/economics/eu-tax-incidence/parts/vat-pass-through/run.json \
        --destination ../vat-pass-through-run --timeout 300
      poetry run medium-research reproduce --spec studies/economics/eu-tax-incidence/parts/vat-pass-through/run.json \
        --destination ../vat-pass-through-replay --expected ../vat-pass-through-run/manifest.json --timeout 300

  At source commit `e1e1a20de7a255cb5b64c3570e2d731620ebb1bd`, the run and the
  replay produced the same manifest (SHA-256 `393f6d36d4c000fde7ad2a4ae621e86d668ea5ecc57807a191eda383a2cf21d6`, Python 3.13.18), with
  verified offline retrieval of all three tables. Every CSV and figure is
  byte-identical to the provisional run on the registry files, and
  `estimates.json` differs only in its provenance keys, so the numbers below are
  unchanged. The cache was filled as for Part 1.
- The registry mode remains for checks against the raw snapshot:

      poetry run python studies/economics/eu-tax-incidence/parts/vat-pass-through/analysis.py \
        --config studies/economics/eu-tax-incidence/parts/vat-pass-through/config.json \
        --registry-root ../data --output-dir ../vat-pass-through-check

### Deviations from the recorded design

1. **Event years.** The constant-tax series start between December 2002 and
   December 2012 depending on the country, and the clean window needs 12 quiet months
   before each event, so the first qualifying event is in January 2007. The panel
   covers 2007 to 2025, not 2003 to 2025.
2. **Post-hoc estimators.** Episode-level checks of the primary estimator showed
   two problems the design did not anticipate. July reforms in Spain (2010) and
   Slovenia (2013) coincide with summer sales whose timing differs between
   countries, which gives negative pass-through. VAT increases in Latvia (2009),
   Hungary (2009) and other crisis consolidations coincide with country-wide
   disinflation that the same-class, other-country controls do not remove. Two
   estimators were added after seeing these checks and are reported as post-hoc:
   a seasonal difference (each change minus the same unit's change over the same
   calendar months a year earlier) and a within-country adjustment (subtracting
   the mean same-class, other-country difference of the country's classes with no
   tax change in the window). The primary estimate is unchanged and is reported
   first.
3. **Descriptive outputs added for the manuscript.** `estimates.json` also reports
   the fifteen largest episodes under all three estimators
   (`post_hoc.episode_comparison`, with the median number of untaxed classes used
   by the within-country adjustment), the German round trip for food classes only
   (`germany_2020.food_weighted`, COICOP 01.1) and one event in full as a worked
   example (`example_event`, Estonia, bread and cereals, January 2024). These are
   descriptive and post-hoc. Earlier outputs are unchanged byte for byte.

### Results (runner evidence)

- **Sample.** 852 events (663 increases, 189 decreases) in 144 reform episodes in
  26 member states, median 16 controls, mean absolute shock 3.1 log points.
- **Primary (pre-registered).** Cumulative pass-through six months after the
  change: increases 0.43 (90 % interval 0.24 to 0.63), decreases 0.32 (0.16 to
  0.45), difference 0.10 (−0.13 to 0.36). On impact: 0.48 and 0.40. At twelve
  months: 0.31 and 0.28. Increases show a small anticipation (−0.04 to −0.09 at
  two to six months before).
- **Robustness.** Six-month pass-through for increases ranges from 0.37 to 0.50
  and for decreases from 0.32 to 0.41 across thresholds, window, median controls
  and all 95 classes.
- **Post-hoc, within-country.** Increases 0.65 (0.32 to 0.89) and decreases 0.31
  (0.18 to 0.43) at six months, difference 0.01 to 0.62; at twelve months 0.73
  and 0.27. Post-hoc, seasonal difference: 0.28 and 0.36 at six months.
- **Germany 2020.** 83 classes with both the cut and the reversal, 68 % of the
  German HICP. Expenditure-weighted cut pass-through rose from 0.54 in July to
  0.83 in December 2020. Reversal pass-through was 1.01 in January 2021 and 1.13
  in February, then 0.73 by June. Unweighted: 0.59 in July, 0.68 at its October
  peak and 0.60 in December for the cut, 0.66 to 0.48 for the reversal.
  Restaurant meals (CP1111), cut by 7.9 log points, were 0.8 log points below
  their controls in December 2020. Food classes only (9 classes, 9.9 % of the
  German HICP): cut pass-through about 1.1 from July to September, fading to 0.50
  by December, reversal 1.15 in January and 0.94 by June 2021.
- **Episode checks.** The within-country adjustment rests on a median of 5 to 10
  untaxed classes in the broadest reforms. It raises Latvia 2009 from 0.03 to 1.02
  at six months but gives 2.73 for Estonia 2024, −1.24 for Finland 2024 and −1.72
  for Slovenia 2013. The seasonal difference moves Spain 2010 from −0.87 to −0.05
  and Slovenia 2013 from −0.46 to 0.36 at six months, and Latvia 2009 to −0.77.

## Part 3: fuel excise pass-through, Italy 2022 and 2026

Design recorded on 8 December 2026, before the Weekly Oil Bulletin files were
acquired. Only the publisher's download page, file names and the Italian legal
texts were inspected.

### Question

When Italy cut its excise duty on petrol and diesel, how much of the cut reached
pump prices, how much stayed with sellers, and did prices respond in the same
way when the cuts ended or when the duty rose? Three Italian changes are the
cases:

- **2022 cut.** Decree-law 21/2022, in force from 22 March 2022: petrol from
  728.40 to 478.40 and diesel from 617.40 to 367.40 euro per 1,000 litres
  (−250), extended through 2022, smaller in December 2022 and ended from
  1 January 2023.
- **2026 alignment.** Budget law 2026 (law 199/2025, art. 1, c. 129), from
  1 January 2026: petrol and diesel both at 672.90 euro per 1,000 litres, a
  cut of 40.50 for petrol and a rise of 40.50 for diesel on the same day.
- **2026 cuts.** Decree-law 33/2026, in force from 19 March 2026: both fuels
  at 472.90 euro per 1,000 litres (−200), followed by a sequence of decrees and
  ministerial decrees that changed the cut every few weeks and treated the two
  fuels differently from May 2026.

### Statutory benchmark

Excise is a specific duty per litre and VAT (22 % in Italy throughout) is
charged on the price including excise. With net price *n*, excise *e* and VAT
rate *v*, the pump price is *p* = (*n* + *e*)(1 + *v*). Full pass-through of a
change Δ*e* leaves *n* where it would otherwise have been and moves *p* by
(1 + *v*)Δ*e*. If the net price moves by *g* relative to its counterfactual,
pass-through is

    theta = 1 + g / Δe

so theta = 1 is full pass-through and theta = 0 means the net price absorbed
the whole change. The Weekly Oil Bulletin reports prices with and without taxes,
so the net price is observed directly and Italy's excise in force in each
reporting week is recovered as *e* = *p* / 1.22 − *n*. The data path is checked
against the legal rates at each step.

### Data

European Commission (DG ENER), Weekly Oil Bulletin:

- price history from 2005 (prices with and without taxes, euro per 1,000
  litres, every member state, weekly);
- the current duties and taxes file (VAT rate and excise per country), used for
  the donor VAT rates;
- the Italian methodological note, for how Italy's weekly figures are compiled.

Population: the 27 member states. Products: Euro-super 95 and automotive gas
oil (diesel); Italian heating gas oil for the within-country check. Grain:
country × product × reporting week. Units: euro per 1,000 litres, net of all
taxes for the outcome. Windows: 26 weeks before each onset to the end of each
episode (February 2023 for 2022, the last available week for 2026).

### Estimator

Synthetic difference-in-differences (Arkhangelsky, Athey, Hirshberg, Imbens
and Wager, 2021) on the net price, one fit per product and onset, with Italy as
the only treated unit:

- unit weights on the simplex with an intercept and ridge penalty
  zeta² × T_pre, zeta = (N_tr × T_post)^(1/4) × sigma, sigma the standard
  deviation of first differences of donor outcomes in the pre-period;
- time weights on the simplex over pre-period weeks with an intercept and a
  negligible ridge (1e-6 × sigma);
- tau = weighted double difference of mean post-period net prices; theta =
  1 + tau / Δe, with Δe the mean post-period Italian excise minus its
  pre-period mean, both from the data.

Onsets, primary windows and statistics:

| Onset | Products | Pre-period | Primary post window | Δe (legal) |
| --- | --- | --- | --- | --- |
| 2022 cut | petrol, diesel | 26 weeks | first 8 weeks of the −250 spell | −250 |
| 2026 alignment | petrol (cut), diesel (rise) | 26 weeks | first 8 weeks | −40.50 and +40.50 |
| 2026 cut | petrol, diesel | weeks after the alignment, before the cut | first 6 weeks of the −200 spell | −200 against the aligned rate |

The onset week is the first reporting week in which Italy's recovered excise
differs from its previous level by at least 20 euro per 1,000 litres. A week
that straddles a legal change (a partial value) is dropped from both windows.

Primary statistics: theta for each product at the three onsets, and the
difference between petrol and diesel at the 2026 alignment (a cut and a rise on
the same day in the same country).

Secondary statistics, from the same fits extended through each episode:

- weekly gaps *g*(*t*) and the excise path Δ*e*(*t*);
- step pass-through at every later legal step of at least 20 euro per 1,000
  litres: theta_k = 1 + (mean gap over up to three full weeks after the step −
  mean gap over up to three full weeks before) / (change in excise), including
  the December 2022 reduction of the cut, its end in January 2023 and the 2026
  steps;
- a within-Italy check without donors: Italian diesel minus Italian heating gas
  oil net price, whose excise did not change, at the diesel onsets.

### Donors

The other 26 member states, screened per product and onset:

- **Tax screen.** With tax wedge *W* = *p* − *n* and the country's VAT rate *v*
  from the duties and taxes file, a donor is excluded if |Δ*W* − *v* Δ*n*|
  exceeds 10 euro per 1,000 litres in any week of the fit window. This flags
  excise and VAT changes in the donor.
- **Rigidity screen.** A donor is excluded if its net price changes by less
  than 1 euro per 1,000 litres in more than half of the pre-period weeks
  (administered or capped prices).
- **Completeness.** Every week of the fit window must be reported.

At least five donors are required. If fewer survive, the onset is reported
descriptively without a synthetic estimate.

### Inference

Placebo in space: each eligible donor in turn is treated as Italy (Italy
removed from its donor pool), with the same windows and Italy's Δ*e*, giving a
placebo distribution of theta. Reported: the placebo standard error, the rank
of Italy's |tau| among all units and the implied permutation p-value.

### Competing explanations

- **Common shocks.** Crude and product prices rose sharply in 2022 and again in
  2026. They are common to all member states and are what the donors absorb.
- **Foreign tax cuts.** Several member states cut fuel taxes in 2022. The tax
  screen removes them from the donor pool for the windows where they changed.
- **Pump discounts outside the tax wedge** (rebates paid at the pump) may move a
  donor's reported net price. The leave-one-out donor check and the
  within-Italy heating-oil comparison do not depend on them.
- **Short spells.** The 2026 steps are two to four weeks apart, so step
  estimates are noisy and reported as secondary.

### Limitations

National weekly averages, not station prices. The design measures how much of
the excise change reached the pump price, not how the retained part was shared
between refiners, wholesalers and station operators. Italy reports a national
average, and stocks bought at the old duty can delay adjustment for some days.

### Status and reproduction

- Canonical inputs: registry dataset `ec-weekly-oil-bulletin-2026-12-08` (price
  history workbook, duties and taxes workbook and the Italian methodological
  note, acquired in GitHub Actions on 2026-12-08 and pinned by SHA-256 in
  `parts/fuel-excise-pass-through/config.json`).
- Platform inputs: the job `eu-tax-incidence-oil-bulletin-ameco` (data-platform-lab
  #219, control plane #69, registry commit `0d0b467`) curates the two price sheets
  and the three tax sheets with the lakehouse's Oil Bulletin adapters (catalogue
  `ffc3d41c7c7055659943927fe22fc23c9b8cfca97edbd02af3c406d3ca65148e`). Each price
  table has one row per reporting week and column of its sheet (213,525 rows,
  empty cells kept as nulls), so its weeks and series are the sheet's. The contract
  `parts/fuel-excise-pass-through/article-data.json` pins
  `eu-tax-incidence.oil_bulletin_prices_with_tax`, `oil_bulletin_prices_wo_tax` and
  `oil_bulletin_vat` with the columns used.
- Runner evidence: `parts/fuel-excise-pass-through/run.json` (platform mode, no
  seed, 12 declared outputs). With the tables in the shared cache:

      poetry run medium-research run --spec studies/economics/eu-tax-incidence/parts/fuel-excise-pass-through/run.json --destination ../fuel-excise-pass-through-run --timeout 600
      poetry run medium-research reproduce --spec studies/economics/eu-tax-incidence/parts/fuel-excise-pass-through/run.json --destination ../fuel-excise-pass-through-replay --expected ../fuel-excise-pass-through-run/manifest.json --timeout 600

  At source commit `d50e0044ccb26a71b7e82c95f3385e7f0d73d2c9`, the run and the
  replay produced the same manifest (SHA-256
  `d583bf1c57a198b0fa9f0b6b2d01f8aed59d9b3b0a7048f44ea490e32ef0c87d`, Python
  3.13.18), with verified offline retrieval of the three tables. Both CSV files and
  every figure are byte-identical to the provisional run on the registry
  workbooks, and `estimates.json` differs only in its provenance keys, so the
  numbers below are unchanged. The cache was filled by
  `.github/scripts/platform-inputs.sh` at data-platform-lab `89cfa42`, which
  rebuilt the tables from the public registry and checked every hash against the
  contract.
- The registry mode remains for checks against the raw workbooks, which are
  read with the standard library:

      poetry run python studies/economics/eu-tax-incidence/parts/fuel-excise-pass-through/analysis.py --config studies/economics/eu-tax-incidence/parts/fuel-excise-pass-through/config.json --registry-root ../data --output-dir ../fuel-excise-check

  The estimator is `medium_research.synthetic_did` with its own tests.

### Deviations from the recorded design

1. **Reporting weeks.** The bulletin omits three holiday weeks in the window
   (2021-04-05, 2021-12-27, 2022-04-18). Differences in the screens span the
   gap. No partial weeks occurred at the three onsets: Italy's rows carry the
   new excise from the first bulletin after each change (the December 2022
   reduction, in force from 1 December, appears from 12 December). One-week
   spells in October and November 2026 are classified as partial.
2. **Post-hoc sensitivity, 2022.** Italy reports weekly averages while most
   donors report Monday prices. During the price spike after 24 February 2022
   this timing difference moves the gap (petrol −22, +25 and +59 euro per
   1,000 litres in the three weeks before the cut). The 2022 fits are repeated
   with the pre-period ending on 21 February 2022 and reported as a
   sensitivity, not as the primary estimate.
3. **Post-hoc placebo product.** The same synthetic DiD is run on Italian
   heating gas oil, whose excise did not change, to test the within-Italy
   comparison. In 2022 Italian heating oil fell 62.5 euro per 1,000 litres
   against its own synthetic control (rank 1 of 14), so the 2022 within-Italy
   comparison is not valid. It is reported with that caveat.
4. **Post-hoc first-week check.** Italy reports weekly averages (methodological
   note) but its bulletin rows apply one excise rate to the whole week, so the
   first post week can average pump prices from before and after the legal
   change. Assuming the row dated D averages D−7 to D−1, the expected gap from
   averaging alone is (days before the change / 7) × (−Δe): 35.7 for 2022 (one
   day), ±17.4 for the 2026 alignment and 85.7 for the 2026 cut (three days),
   against observed first-week gaps of 82.0 and 26.4, +27.3 and −21.8, 99.7 and
   74.6. The fits are repeated without the first post week and reported as a
   sensitivity. The first-week gaps are therefore not read as stock effects.

### Results (runner evidence)

Theta = 1 + tau / Δe, primary windows, placebo standard errors in brackets.

- **2022 cut** (onset 2022-03-28, 26 pre weeks, 8 post weeks, 12 donors each):
  petrol 0.86 (0.18), diesel 0.92 (0.20). Leave-one-out 0.80 to 0.95 and 0.86
  to 0.95. Pre-period to 21 February 2022: 0.78 (0.20) and 0.73 (0.27).
  First-week gap 82.0 and 26.4 euro per 1,000 litres. Later steps (secondary):
  December reduction of the cut 0.72 and 0.58, end of the cut in January 2023
  0.76 and 0.73 (with donor tax changes in DE, DK, LV around that step).
- **2026 alignment** (onset 2026-01-05, Δe −40.5 petrol and +40.5 diesel):
  petrol 0.83 (0.45), diesel 0.90 (0.45), difference −0.07 (placebo SE 0.80).
  First-week gaps +27.3 (petrol) and −21.8 (diesel).
- **Without the first post week:** 2022 0.87 (0.21) and 0.90 (0.24); 2026
  alignment 0.89 (0.49) and 0.97 (0.46); 2026 cut 0.73 (0.15) and 0.55 (0.37).
- **2026 cut** (onset 2026-03-23, 11 pre weeks, 6 post weeks): petrol 0.69
  (0.16, rank 2 of 14), diesel 0.57 (0.35, rank 2 of 10). Leave-one-out 0.68 to
  0.73 and 0.49 to 0.62. First-week gaps 99.7 and 74.6. Secondary steps are
  noisy (petrol: 0.39 in May, −0.19 in July; diesel from −1.46 to 1.34).
- **Within Italy, diesel minus heating gas oil:** 0.65 (2022, invalid by the
  placebo product), 0.89 (2026 alignment), 0.62 (2026 cut). Heating oil placebo
  tau: −62.5 (2022, SE 25.8), +4.8 (2026 alignment, SE 23.2), −22.2 (2026 cut,
  SE 51.9).

## Part 4: soft-drink taxes, Poland 2021

Design recorded on 8 December 2026. The data are the registry snapshot already
used in Part 2 (`eurostat-hicp-constant-tax-2026-12-08`), which holds the HICP and
the HICP at constant tax rates for class CP0122 in every member state, so no new
acquisition is needed. Before this design only the constant-tax shocks of class
CP0122 were listed (the treatment variable). No price comparison between
countries was made.

### Question

When Poland introduced its fee on sweetened drinks on 1 January 2021, how much of
it reached the consumer prices of the HICP class "mineral waters, soft drinks,
fruit and vegetable juices" (CP0122)? Was it passed on in full, in part or more
than in full, and how does it compare with the other soft-drink tax changes in
the EU recorded by the HICP at constant tax rates? Spain raised VAT on drinks
with added sugar or sweeteners from 10 % to 21 % in the same month, which gives
a second case with an ad valorem instrument.

### Statute

The Polish fee (public health act of 11 September 2015, as amended, in force
from 1 January 2021) is paid by producers and importers: PLN 0.50 per litre for
drinks with up to 5 g of sugar per 100 ml or with any sweetener, PLN 0.05 per
litre for each gram of sugar above 5 g per 100 ml, PLN 0.10 per litre for
caffeine or taurine, with a cap of PLN 1.20 per litre. Drinks with at least
20 % juice and no more than 5 g of sugar per 100 ml are exempt, and a lower
fee applies to juice drinks above that sugar content.

### Benchmark

As in Part 2, the mechanical shock for country *c* and month *t* is
*s*(*c*,*t*) = Δ ln HICP − Δ ln HICP-CT for class CP0122. The constant-tax
index registers the Polish fee as a tax on products. The benchmark for an
episode is the cumulative shock over its post window relative to the
pre-period. Pass-through: theta = mean post gap / cumulative shock.

### Outcome

*y*(*c*,*t*) = ln HICP(*c*, CP0122, *t*) minus the mean over pre-period months of
the same calendar month, which removes each country's level and its own
seasonal pattern before any comparison.

### Primary estimate (Poland)

- Pre-period 2018-01 to 2020-12 (36 months), post window 2021-01 to 2021-12
  (12 months). February 2022, when Poland cut VAT on food, is outside it.
- Donors: class CP0122 in member states with no |*s*| ≥ 0.25 log points in any
  month from 2018-01 to 2021-12 and complete data. At least five required.
- Estimator: synthetic control with simplex weights
  (`medium_research.synthetic_control.fit`) on *y*.
- Primary statistic: theta over the 12 post months. Secondary: theta in January
  2021 and over 2021-07 to 2021-12.
- Inference: placebo in space (`placebo_test`), RMSPE-ratio rank and p-value,
  and the standard deviation of placebo theta (each donor's mean post gap over
  Poland's cumulative shock).

### Secondary analyses

- **Spain 2021** (VAT 10 % to 21 % on sweetened drinks): the same design with
  Spain treated and the same donor rule.
- **Synthetic difference-in-differences** (`medium_research.synthetic_did`) on the
  same outcome and windows, for both countries.
- **Within the country:** CP0122 minus the mean of the country's food classes
  CP0111 to CP0119 and CP0121 with no |*s*| ≥ 0.25 log points in the window,
  compared with the same difference in the donors (equal weights).
  Poland introduced a retail sales tax on large retailers in January 2021, which
  affects all food classes alike.
- **EU panel:** every CP0122 event with |*s*| ≥ 1 log point, a clean ±12-month
  window and at least five same-class controls, using the Part 2 event
  definition and estimator (rho at 0, 6 and 12 months; bootstrap over events,
  999 replications, seed 20261208). Events are labelled drink-specific when
  fewer than ten other classes in the same country and month have
  |*s*| ≥ 1 log point, and general reforms otherwise.

### Competing explanations

- **Pandemic.** 2020 and 2021 demand shocks are common across countries for the
  same class and absorbed by donors.
- **Poland's retail sales tax** (January 2021) affects all retail food prices;
  the within-Poland comparison removes it.
- **Spain's VAT change** in the same month: Spain fails the donor screen.
- **Stockpiling and reformulation.** Purchases before the fee and changes in
  sugar content affect quantities and the mix of products. The HICP follows
  matched products, so reformulated products may change price per litre
  without a change in the tax they bear.

### Limitations

The class mixes taxed soft drinks with untaxed waters and juices. The benchmark
already weights the fee by the class composition, so theta is a class-level
pass-through, not the pass-through for a single drink. One year of post data.
The HICP-CT assumes full and immediate pass-through item by item.

### Status and reproduction

- Canonical inputs: the Part 2 registry dataset `eurostat-hicp-constant-tax-2026-12-08`,
  pinned by the same SHA-256 values in `parts/soft-drink-taxes/config.json`. The
  data loading and the event estimator are imported from the Part 2 analysis, not
  copied.
- Platform inputs: `eu-tax-incidence.prc_hicp_midx`, `eu-tax-incidence.prc_hicp_cind`
  and `eu-tax-incidence.prc_hicp_inw` (catalogue
  `f75a45cfac56ce3ce17f09deb7a0d525035ad2be50afc85b952430ba73877eb2`). The first
  two append the three registry files of each index in file order. The contract
  `parts/soft-drink-taxes/article-data.json` pins them with the columns used.
- Runner evidence: `parts/soft-drink-taxes/run.json` (platform mode, seed 20261208,
  9 declared outputs). With the tables in the shared cache:

      poetry run medium-research run --spec studies/economics/eu-tax-incidence/parts/soft-drink-taxes/run.json \
        --destination ../soft-drink-taxes-run --timeout 300
      poetry run medium-research reproduce --spec studies/economics/eu-tax-incidence/parts/soft-drink-taxes/run.json \
        --destination ../soft-drink-taxes-replay --expected ../soft-drink-taxes-run/manifest.json --timeout 300

  At source commit `e1e1a20de7a255cb5b64c3570e2d731620ebb1bd`, the run and the
  replay produced the same manifest (SHA-256 `69834a7735bb808ad54b054c3466b0166ccc1b89bd1195e60a5b518ef35fda26`, Python 3.13.18), with
  verified offline retrieval of all three tables. Every CSV and figure is
  byte-identical to the provisional run on the registry files, and
  `estimates.json` differs only in its provenance keys, so the numbers below are
  unchanged. The cache was filled as for Part 1.
- The registry mode remains for checks against the raw snapshot:

      poetry run python studies/economics/eu-tax-incidence/parts/soft-drink-taxes/analysis.py \
        --config studies/economics/eu-tax-incidence/parts/soft-drink-taxes/config.json \
        --registry-root ../data --output-dir ../soft-drink-taxes-check
- No deviations from the recorded design.

### Results (runner evidence)

- **Benchmark.** Cumulative constant-tax shock in 2021: Poland 9.44 log points,
  Spain 7.04. CP0122 weight in the 2020 HICP: Poland 13.1 ‰, Spain 9.1 ‰.
- **Donors** (both cases): AT, BG, CY, CZ, DK, EE, HR, HU, IT, LT, LU, LV, MT, RO,
  SE, SI. Excluded for tax shocks in 2018 to 2021: BE, DE, EL, FI, FR, IE, NL,
  PT, SK.
- **Poland, synthetic control:** theta 0.82 over 2021 (placebo SD 0.15, RMSPE
  ratio rank 1 of 17, p = 0.059), 0.44 in January, 0.86 in the second half.
  Pre-RMSPE 0.10 log points. Weights RO 0.32, IT 0.28, MT 0.09, LU 0.09, SE 0.08,
  AT 0.05, LT 0.03, CZ 0.03, LV 0.02, HR 0.01. Monthly: 0.44, 0.73, 0.85, 0.91,
  then 0.81 to 0.91. SDID 0.86 (placebo SE 0.11, rank 1). Within Poland (five
  food classes without tax shocks; five had shocks in July 2020): 0.85.
- **Spain, synthetic control:** theta 0.78 (placebo SD 0.20, rank 1 of 17,
  p = 0.059), 0.69 in January, 0.83 in the second half. Pre-RMSPE 0.26 log
  points. SDID 0.77 (0.15). Within Spain (ten food classes): 1.00.
- **EU panel:** 23 CP0122 events (21 increases). Pooled increases: rho 0.55 at
  impact, 0.81 at 6 months (90 % 0.59 to 1.04), 0.76 at 12 months (0.45 to 1.07).
  Drink-specific increases (11): 0.53, 0.81 (0.61 to 0.91), 0.74 (0.31 to 0.91).
  Broad reforms (10): 0.60, 0.79, 0.79 (0.27 to 1.71). At 12 months: PL 2021
  0.94, ES 2021 0.77, FR 2018 0.72, BE 2018 0.65, IE 2018 −0.40, FR 2012 −0.71.
  Portugal's 2017 tax (9.2 log points) fails the clean-window rule because of a
  0.27-point shock in June 2017.

## Part 5: property transfer duties, France 2025

Design recorded on 8 December 2026, before any DVF file was opened. Before
this design, only the legal calendar was read (article 116 of the 2025
finance act and press summaries of the DGFiP rate tables). No transaction
count or price was looked at.

### Question

From 1 April 2025, article 116 of loi n° 2025-127 du 14 février 2025 let each
département raise its rate of registration duty on sales of existing
buildings from 4.50 % to at most 5 %, for deeds signed until 31 March 2028.
First-time buyers keep the rate in force on 31 January 2025. Most départements
adopted the rise, on dates that depended on when their deliberation was
notified: 1 April, 1 May or 1 June 2025, then 1 January 2026 and later.

Two questions:

1. **Timing and volume.** Did buyers and sellers move deeds to before their
   own département's effective date, and did the number of sales fall after
   it, beyond the move?
2. **Incidence.** The civil code puts the costs of the deed on the buyer
   (article 1593 of the Code civil). Did sale prices fall after the rise, which
   would mean sellers bore part of it? How large a seller share can the data
   rule out?

### Statute and benchmark

Total duty on a sale of an existing dwelling = departmental rate, plus the
state's assessment levy (2.37 % of the departmental rate), plus the communal
additional tax (1.20 %). For a département moving from 4.50 % to 5 %, the total
goes from 5.807 % to 6.319 % of the price, a rise of 0.512 points, or
Δ ln(1 + τ) = ln(1.06319 / 1.05807) = 0.48 log points. These figures are
checked against the DGFiP tables before use.

If sellers bear a share φ of the rise, the sale price recorded in the deed
(which excludes the duties) falls by φ × 0.48 log points for a taxed buyer.
First-time buyers are not taxed more, and DVF does not identify them, so the
average change per sale is φ × 0.48 × (1 − *s*), with *s* the unobserved share
of exempt buyers. The price estimate is therefore reported against 0.48 log
points as an upper benchmark, with the dilution stated, not estimated.

Sales of new dwellings under the VAT regime (VEFA) pay a reduced duty that
article 116 does not change. They are the placebo outcome.

### Treatment

- Source: the DGFiP rate tables, snapshot `dgfip-dmto-rate-tables-2026-12-08`
  in the data registry (tables applicable from 1 April, 1 May and 1 June 2025,
  1 February and 1 May 2026).
- Cohort of a département = the first month whose table shows its rate under
  article 116 above its earlier rate. Départements whose rate never rises by
  the end of the data are never treated. The rise is coded from the tables,
  not from press lists.
- Dose: the change in the total rate in log points (0.48 for 4.50 % to 5 %).
  A département starting from 3.80 % has a larger dose and is analysed apart.
- Months of a later cohort count as controls only up to two months before its
  own effective date (to keep its own anticipation out of the controls).

### Data

- DVF, DGFiP, delivery of 12 October 2026: `valeursfoncieres-2023`, `-2024`,
  `-2025` and `-2026-s1`. Recorded in the registry as the external reference
  `dgfip-demandes-de-valeurs-foncieres`. DVF contains personal data (DGFiP:
  no re-identification, no indexing by search engines), so the raw files are
  never committed, here or in the public registry.
- Preparation (the registry's `scripts/aggregate_dvf_residential.py`, first
  written here as `prepare.py` and moved to the registry unchanged in its
  logic): reads the zipped files after checking their SHA-1 and SHA-256,
  rebuilds sales by grouping rows on
  département, commune, deed date, nature, price and disposition number, and
  keeps sales with exactly one dwelling (house or flat), with or without
  outbuildings or land, no commercial premises, a positive price and a
  positive built area. Output: one row per département, deed month, nature
  (sale of existing dwelling, VEFA) and type (house, flat), with the number
  of sales and price statistics (median and quartiles of price per m², mean
  and standard deviation of log price per m², sum of prices). Price
  statistics are blank for cells with fewer than 11 sales. Only this
  aggregate leaves the machine that reads the raw files.
- Coverage: every département in DVF (Alsace, Moselle and Mayotte are not in
  DVF). Deed months 2023-01 to 2026-03 in the primary window. The last
  quarter of the delivery (2026-04 to 2026-06) is used only if its counts are
  not visibly incomplete, because late registration can still be missing.

### Outcomes

For département *d* and deed month *t*:

- *n*(*d*,*t*) = ln (number of sales of existing single dwellings), houses and
  flats together and apart.
- *p*(*d*,*t*) = ln median price per m², houses and flats apart.

Each outcome is taken relative to its own département-and-calendar-month mean
over 2023-01 to 2024-12: *y*(*d*,*t*) = outcome(*d*,*t*) − mean over the two
reference years of outcome(*d*, same calendar month). This removes each
département's level and its own seasonal pattern.

### Estimator

Cohort-by-month average treatment effects in the manner of Callaway and
Sant'Anna (2021), with event time *e* = *t* − cohort month:

- ATT(*g*, *t*) = mean of *y* over départements of cohort *g* minus mean over
  control départements (never treated, and later cohorts in their clean
  months), month by month. The reference years make the pre-period difference
  zero on average, so the pre-period months are the check, not the baseline.
- Aggregation by event time, weighting cohorts by their number of
  départements (unweighted départements, primary) and by their 2024 sales
  (secondary).
- Timing: ATT at *e* = −1 (the month before the rise), at *e* = 0 and +1, and
  the sum over *e* = −2 to +2 in sales, which separates a pure move (sum
  near zero) from lost sales.
- Volume: mean ATT on *n* over *e* = +3 to +12.
- Prices: mean ATT on *p* over *e* = +4 to +12. Deeds are signed about three
  months after the preliminary contract that fixes the price, so earlier
  deeds carry prices agreed before the rise. Seller share φ = −ATT / 0.48.
- **One-month stagger.** The April and May 2025 cohorts are compared with
  each other in March and April 2025 directly, without the never-treated
  départements: in March only the April cohort has a reason to hurry.

### Inference

- Cluster bootstrap over départements (resampled within cohort and within
  the control group), 999 replications, seed 20261209, 90 % percentile
  intervals.
- Placebo in time: the same estimator with every cohort moved back twelve
  months (effective dates in 2024), whose spread gives the noise of the
  estimator in a year without a rise.
- Minimum detectable effect for prices at 80 % power and 5 % two-sided:
  2.8 times the bootstrap standard error, compared with the 0.48 log-point
  benchmark.

### Secondary analyses

- VEFA sales and prices as placebo outcomes (no change in duty).
- A département starting from 3.80 %, if the tables show it moving to 5 %,
  as a larger-dose case.
- The 2026 cohorts, with fewer post months.
- Sales-weighted aggregation.

### Competing explanations

- **The national market.** Mortgage rates and the 2025 recovery in sales are
  common to treated and control départements, which the monthly control mean
  absorbs. Differences in trends between cohorts show up in the 2023–2024
  months, which are plotted.
- **Selection of adopters.** Départements chose the rise and its date. The
  ones that did not adopt it (mostly in the south-east, judging from press
  lists) may have different markets. The one-month stagger between April and
  May compares adopters with adopters.
- **Registration lags.** The last months of a delivery can be incomplete.
  This affects treated and control départements alike unless land
  registration offices differ in delay.
- **Composition.** A median price per m² moves when the mix of sales moves.
  The bunching months mix more deeds than usual. Price effects are read after
  *e* = +4.

### Limitations

DVF does not identify first-time buyers, so the price test is diluted by an
unknown share. A 0.48 log-point price effect is small compared with the
month-to-month noise of a département median, so the price question may only
yield a bound. The rise was adopted almost everywhere, which leaves few never
treated départements. DVF deliveries revise the whole history, so the
estimates belong to the delivery of 12 October 2026.

### Status and reproduction

- Rate tables: registry datasets `dgfip-dmto-rate-table-2025-04-01-archived`,
  `-2025-05-01-archived` and `-2025-06-01-archived` (removed from impots.gouv.fr,
  stored from the Internet Archive) and `dgfip-dmto-rate-tables-2026-12-08`
  (February and May 2026). SHA-256 pins and the source of each cohort are in
  `parts/property-transfer-duties/config.json` (`rate_tables`, `cohort_sources`).
  The 2025 tables give the date from which each département's article 116 rate
  applies. The 2026 tables give rates only.
- DVF: external reference `dgfip-demandes-de-valeurs-foncieres` in the registry
  (no bytes, personal data). The four files of the delivery of 12 October 2026
  matched the SHA-1 published by data.gouv.fr and are pinned by SHA-1 and SHA-256
  in the registry's aggregation script.
- Aggregate: registry dataset `dgfip-dvf-residential-monthly-2026-10-12`
  (`derived/dvf_residential_monthly.csv`, data #412, merged as `fbc707f`), the
  same bytes as the aggregate first built here (`aggregate_sha256` in the config).
  The registry's pull request check downloaded the four DVF files on a
  GitHub-hosted runner, rebuilt the aggregate and its profile, and found both
  byte-identical to the stored files. It has 10,930 cells and no price or area
  statistic below 11 priced sales.
- Platform table: `eu-tax-incidence.dvf_residential_monthly`, curated from that
  CSV by the job `eu-tax-incidence-dvf` (data-platform-lab #215, control plane
  #51) and published on 9 December 2026 (catalogue
  `e247dab1ea02f56c6a609812e1fcdb40dd805a4dbe2b1ae36b8cdab52b96052a`, Parquet
  `f4fd8b72…5ff59`). The contract `parts/property-transfer-duties/article-data.json`
  pins it with the seven columns used.
- Runner evidence: `parts/property-transfer-duties/run.json` (platform mode,
  seed 20261209, 10 declared outputs). With the table in the shared cache:

      poetry run medium-research run --spec studies/economics/eu-tax-incidence/parts/property-transfer-duties/run.json \
        --destination ../property-transfer-duties-run --timeout 300
      poetry run medium-research reproduce --spec studies/economics/eu-tax-incidence/parts/property-transfer-duties/run.json \
        --destination ../property-transfer-duties-replay --expected ../property-transfer-duties-run/manifest.json --timeout 300

  At source commit `bde18582a35978a3b59b2497c7306d9a243bceb0`, the run and the
  replay produced the same manifest (SHA-256
  `df94778dcfa30318564d680b5670568539655dcbe0882e2f9e18acfccca72579`, Python
  3.13.18), with verified offline retrieval of the table. `results.json` and
  every figure are byte-identical to the provisional run on the aggregate, so
  the numbers below are unchanged. The cache was filled as for Part 1, from a
  local archive whose curation manifest (`5e6ba84e…1fde`) and Parquet hash equal
  those of the hosted publication (control-plane run 48422594261).
- The registry mode remains for checks against the registry files (aggregate
  and rate tables):

      poetry run python studies/economics/eu-tax-incidence/parts/property-transfer-duties/analysis.py \
        --config studies/economics/eu-tax-incidence/parts/property-transfer-duties/config.json \
        --registry-root ../data --output-dir ../property-transfer-duties-check

  The first aggregate was built by `prepare.py` in a GitHub-hosted workflow of
  this repository (run 48189904753). The script and its workflow were removed
  once the registry held the aggregate.

### Deviations from the recorded design

- **Calendar.** A first run used a calendar transcribed from press lists while the
  DGFiP tables were being acquired. The tables confirmed it except for Eure,
  which rose between March and May 2026, not in January 2026. Eure is coded at
  the earliest possible month (2026-03), so it is a control only up to January
  2026. The 2026-01 cohort (Ain, Tarn-et-Garonne, Martinique, La Réunion) is
  inferred from the tables and the calendar of article 116, III: at 5 % in the
  February 2026 table, not in the June 2025 table.
- **Rhône.** DVF codes the Rhône and the Métropole de Lyon as 69, but the Rhône
  rose on 1 April 2025 and the Métropole on 1 May 2025. Département 69 is left
  out.
- **Window.** The design used 2026-04 to 2026-06 only if not visibly
  incomplete. National counts for those months are in line with a year earlier
  (61,963, 53,665 and 66,207 sales against 67,804, 53,652 and 73,276), so the
  window ends in 2026-05: the May 2026 table is the latest, and Cantal's 5 %
  ends on 31 May 2026.
- **Stagger.** The May minus June and April minus June comparisons were added
  to the planned April minus May comparison.
- **Prices, added after the first run.** Never-treated controls only, the
  geometric mean of price per m² instead of the median, the pooled estimate
  leaving out each never-treated département in turn, and a late pre-window
  (*e* = −6 to −3). They were added because the first price estimate was
  larger than full seller incidence could produce.
- **VEFA.** Single-dwelling VEFA sales are about 1,200 a month in France, and
  their monthly differences swing by 15 to 30 log points before the rise, so
  the planned placebo has no power and is reported only for completeness.
- **Pre-period check.** Because 2024 is a reference year, pre-period
  differences in 2024 are compressed towards zero. The placebo with every
  cohort moved back twelve months (reference 2023) is the informative check.

### Results (runner evidence)

- **Calendar.** 26 départements in DVF rose on 1 April 2025, 41 on 1 May, 11 on
  1 June, 4 on 1 January 2026 and Eure in spring 2026. Never treated by May
  2026: Hautes-Alpes, Alpes-Maritimes, Ardèche, Charente, Drôme, Indre, Lozère,
  Oise, Hautes-Pyrénées, Saône-et-Loire, Guadeloupe. Benchmark: 0.48 log
  points (total duty 5.807 % to 6.319 %).
- **Sample.** 96 départements in the sales outcome, 94 for house prices and 90
  for flat prices. 2024: 407,735 sales of single houses and 306,828 of single
  flats (existing dwellings).
- **Timing (2025 cohorts, 90 % intervals).** Log sales +21.9 log points in the
  month before the rise (19.7 to 24.3), −19.4 in the month of the rise (−22.3
  to −16.4), −0.2 in the next month, +2.4 in the one after. In sales: 13,355
  more deeds in the month before (12,077 to 14,602), 9,103 fewer in the month
  of the rise. Never-treated controls only: +22.6 and −20.4. Sales-weighted:
  +23.9 and −20.2. Houses +22.8 and −21.8, flats +23.2 and −18.1.
- **One-month stagger (no never-treated départements).** April minus May
  cohort: +21.7 in March, −39.4 in April, +15.6 in May. May minus June: +22.0 in
  April, −43.1 in May, +18.7 in June.
- **Net and volume.** Sum over *e* = −2 to +2 of the proportional change: +9.3
  % of one month's sales (2.4 to 16.1), about 6,200 deeds (2,300 to 9,900),
  with never-treated controls only +12.1 % (−1.4 to 25.2). Mean change over *e*
  = +3 to +12: −0.2 log points (−2.4 to 2.3).
- **Placebo (2024).** −1.8 log points in the month before the false date (−5.5
  to 1.4), −1.1 in the month of it, +1.3 over months 3 to 12.
- **Larger dose (Morbihan, 3.80 % to 5 %, dose 1.16 log points).** +53.8 log
  points in April 2025 (49.7 to 57.9), −44.1 in May, −18.4 in June, −11.7 in
  July, +1.4 over months 3 to 12. Per log point of duty: 46 against 45 for the
  main cohorts.
- **2026-01 cohort (four départements).** +14.2 in December 2025 (4.9 to 23.6),
  −20.4 in January 2026 (−35.1 to −3.3).
- **Prices, months 4 to 12.** Pooled −1.60 log points (−3.16 to −0.03), houses
  −0.91 (−2.72 to 0.86), flats −2.52 (−4.59 to −0.32). Implied seller share
  3.3. Minimum detectable effect 2.68 log points, 5.5 times the full-incidence
  benchmark. Placebo 2024: pooled −0.09 (−1.53 to 1.29).
- **Prices, checks.** Never-treated controls only: pooled −1.81 (−3.62 to −0.08),
  but flats were already −1.87 below the never-treated in the late pre-window
  (−3.82 to −0.06) and −1.13 over *e* = −12 to −4. Geometric mean: pooled −1.04
  (−2.48 to 0.37), houses +0.10. Leaving out one never-treated département:
  −1.16 to −2.00. Sales-weighted: pooled −1.98 (−3.17 to −0.80). Reading: the
  price gap is larger than the duty could produce and partly predates the
  rise, so it reflects the départements that did not raise the duty rather
  than the duty. The design cannot measure the seller share.
- **VEFA.** +10.0 log points at *e* = −1 and +26.8 at *e* = 0, with pre-period
  months between −15.4 and +7.6: no information.

## Part 6: corporate income tax, Hungary 2017

Design recorded on 9 December 2026, before the OECD rate data were downloaded
and before any outcome series was compared across countries. The legal
facts below come from the Hungarian government's announcements of November
2016 and tax advisers' summaries. AMECO and the Part 1 Eurostat snapshot were
already in the registry. Only their variable lists were read.

### Question

What can aggregate EU data identify about the share *θ* of a corporate income
tax change borne by workers, and what can they say about Hungary's 2017 cut?

From 1 January 2017 Hungary replaced its corporate income tax of 10 % on the
first HUF 500 million of profit and 19 % above with a flat 9 %, the lowest in
the EU. The cut was part of a wage agreement signed with employers and unions
on 24 November 2016, which also raised the minimum wage by 15 % in 2017 and 8 %
in 2018, the guaranteed wage minimum for skilled workers by 25 % and 12 %, and
cut the employer social contribution tax from 27 % to 22 % in 2017 and to 19.5
or 20 % in 2018. The design has to say, before any estimate, what part of this
bundle aggregate data can separate.

### Benchmark

If workers bear a share *θ* of a change in corporate tax revenue, the wage
bill moves by *θ* times that change. With pre-reform corporate tax revenue *R*
and compensation of employees *W*, both as shares of GDP in the year before
the change, and a statutory rate moving from *τ*0 to *τ*1, the static
benchmark for the change in log compensation per employee is

*b*(*θ*) = *θ* × *R* × (*τ*0 − *τ*1) / *τ*0 / *W*.

It holds the tax base fixed and treats the statutory rate as the marginal
rate on all profit. For Hungary the top rate (19 %) overstates the cut for
small firms (10 % to 9 %), so *b* is an upper value. *R* is AMECO's current
taxes on income and wealth paid by corporations (UTYC), *W* its compensation
of employees (UWCD), both over GDP (UVGD). Every estimate is reported against
*b*(0.25), *b*(0.5) and *b*(1).

### Data

- **Statutory rates.** OECD Corporate Tax Statistics, combined statutory
  corporate income tax rate (`DSD_TAX_CIT@DF_CIT`, measure `CIT_C`,
  statutory, general government), 27 EU countries, annual. To be acquired.
- **Employer contributions.** OECD Taxing Wages, employer social security
  contributions and payroll taxes as a percentage of labour costs, single
  person without children at the average wage (`DSD_TAX_WAGES_DECOMP@DF_TW_DECOMP`,
  `ERSSC_PT`, `PT_COS_LB`, `S_C0`, `AW100`). It covers the 22 EU countries
  that are OECD members. To be acquired.
- **Outcomes and shares.** AMECO autumn 2026 (registry
  `ec-ameco-autumn-2026-2026-11-27`): nominal compensation per employee
  (HWCDW), GDP deflator (PVGD), adjusted wage share (ALCD0), gross fixed
  capital formation (UIGT), corporate tax revenue (UTYC), compensation of
  employees (UWCD), GDP (UVGD). Years up to 2025 only (2026 to 2028 are
  forecasts).
- **Hungary case.** Part 1 snapshot `eurostat-payroll-contribution-shift-2026-12-08`:
  labour cost index for wages and salaries (D11) and for other labour costs
  (D12_D4_MD5), business economy B to N, seasonally and calendar adjusted,
  2010-Q1 on, and monthly minimum wages.

### Part A: EU panel, stacked event study

- **Events.** A change of at least 2 points in the combined statutory rate
  between two consecutive years, in an EU country. Event year *g* = first year
  at the new rate. Primary events: 1999 to 2017, window *e* = −4 to +2, so
  that no window reaches 2020 (job-retention schemes moved compensation per
  employee in 2020 and 2021). Secondary: window to +4, events to 2015.
- **Controls.** For each event, EU countries whose rate changed by less than
  1 point in every year of the event window.
- **Outcomes.** Log real compensation per employee (HWCDW / PVGD), adjusted
  wage share (points), gross fixed capital formation over GDP (points) and
  corporate tax revenue over GDP (points, the first stage). Each is taken as
  the change from *e* = −1, minus the same change averaged over the controls.
- **Scaling.** Effects are divided by the size of the cut in points (a cut is
  positive), and the wage effect is also compared event by event with *b*(1),
  giving an implied *θ*.
- **Inference.** Bootstrap over countries (all events of a drawn country
  enter together), 999 replications, seed 20261210, 90 % percentile
  intervals. Placebo: the same estimator on false events, drawn at random
  among country-years with no change of 1 point or more in the window.
- **Bundling.** An event is bundled when the employer contribution rate
  (Taxing Wages) moved by at least 1 point of labour costs in *g* − 1, *g* or
  *g* + 1. Results are reported for all events and for unbundled events
  with Taxing Wages coverage.
- **Power.** Minimum detectable effect on log compensation per employee at
  80 % power and 5 % two-sided, 2.8 times the bootstrap standard error,
  against the median *b*(0.5) of the events.

### Part B: Hungary 2017

- **Outcome.** Log labour cost index for wages and salaries (D11), business
  economy, quarterly, relative to its 2016 mean, and the same for other
  labour costs (D12_D4_MD5), where the contribution cut should appear.
- **Counterfactual.** Synthetic control (`medium_research.synthetic_control`),
  pre-period 2010-Q1 to 2016-Q4, post-period 2017-Q1 to 2019-Q4. Donors: EU
  countries with no change of 1 point or more in the statutory rate and no
  change of 1 point or more in the employer contribution rate from 2015 to
  2019. Placebo in space with the RMSPE ratio rank.
- **Decomposition against benchmarks.** The Hungarian gap in wages and
  salaries is set against *b*(*θ*) for *θ* = 0.25, 0.5 and 1, against the
  rise in gross wages that would follow if employers passed the whole
  contribution cut into gross pay (ln(1.27/1.22) in 2017 and ln(1.22/1.195)
  or ln(1.22/1.20) in 2018, checked against Taxing Wages), and against the
  minimum wage rises, which have no aggregate benchmark because the share of
  workers at or near the minimum is not in these data.

### What the design can and cannot identify

The design states its limits before the data:

- *θ* is identified in Part A only if countries did not change their
  corporate tax in response to wage or profit trends, and if nothing else
  that moves wages changed at the same time. Pre-event coefficients test the
  first, the bundling split the second, but only for employer contributions.
- Part B identifies the effect of the November 2016 package, not of its
  corporate tax part. The corporate tax share of the Hungarian gap is
  bounded only through the benchmark *b*(*θ*), not estimated.
- Statutory rates are not effective rates. Allowances, the local business
  tax on adjusted turnover (unchanged) and profit shifting break the link
  between the statutory cut and the tax actually paid. The first stage on
  corporate tax revenue shows how large that break is.

### Limitations

Annual national accounts, few events and countries that choose their tax
rates. Compensation per employee mixes wages and employer contributions, so
contribution cuts move it directly. The labour cost index covers the business
economy only.

### Changes made before any outcome was compared

These follow from reading the two OECD responses (treatment and screening
variables only), before any AMECO or labour cost series was compared across
countries:

- OECD Corporate Tax Statistics starts in 2000, and the combined-rate query
  returns 26 EU countries (not Cyprus). Primary events therefore run from 2004
  (so that *e* = −4 exists) to 2017.
- The tax-wedge decomposition dataflow holds only 2025. The history of
  employer contributions comes from the comparative indicators
  (`DSD_TAX_WAGES_COMP@DF_TW_COMP`, measure `AV_R_EMPER_SSC`), as a percentage
  of gross wage earnings rather than of labour costs. The bundling threshold
  stays at 1 point, now of gross earnings.
- Taxing Wages gives Hungary's employer rate as 28.5 % of gross earnings in
  2016, 23.5 % in 2017, 21 % in 2018 and 20 % in 2019 (social contribution tax
  plus the 1.5 % vocational training contribution). The contribution benchmark
  uses these rates.

### Status and reproduction

- Canonical inputs: registry `oecd-corporate-tax-employer-ssc-2026-12-09` (new,
  OECD), `ec-ameco-autumn-2026-2026-11-27` and
  `eurostat-payroll-contribution-shift-2026-12-08` (reused), pinned by SHA-256 in
  `parts/corporate-income-tax/config.json`.
- Platform inputs: `eu-tax-incidence.oecd_cit_statutory`,
  `eu-tax-incidence.oecd_employer_ssc_aw100` and `eu-tax-incidence.lc_lci_r2_q`
  (catalogue `f75a45cf…77eb2`), `eu-wages-house-prices.earn_mw_cur` (catalogue
  `b4604b34…44ec0`, as in Part 1) and `eu-tax-incidence.ameco` (catalogue
  `ffc3d41c…148e`). The AMECO table is curated by the job
  `eu-tax-incidence-oil-bulletin-ameco` with the lakehouse's AMECO adapter: one
  row per published value of the 18 chapter files (1,459,930 rows), with the
  code split into country and variable. The contract
  `parts/corporate-income-tax/article-data.json` pins the five tables with the
  columns used.
- Runner evidence: `parts/corporate-income-tax/run.json` (platform mode, seed
  20261210, 7 declared outputs). With the tables in the shared cache:

      poetry run medium-research run --spec studies/economics/eu-tax-incidence/parts/corporate-income-tax/run.json --destination ../corporate-income-tax-run --timeout 600
      poetry run medium-research reproduce --spec studies/economics/eu-tax-incidence/parts/corporate-income-tax/run.json --destination ../corporate-income-tax-replay --expected ../corporate-income-tax-run/manifest.json --timeout 600

  At source commit `d50e0044ccb26a71b7e82c95f3385e7f0d73d2c9`, the run and the
  replay produced the same manifest (SHA-256
  `e0905ae3c7665a393789cf169ea7b83262b406ce5dd26e322c0c4a1ae2f503e1`, Python
  3.13.18), with verified offline retrieval of the five tables. `results.json`
  and every figure are byte-identical to the provisional run on the registry
  files, so the numbers below are unchanged. The cache was filled as for Part 3.
- The registry mode remains: `analysis.py --config … --registry-root ../data
  --output-dir …`.
- Additions to the design, decided before the first run: the stack keeps
  each outcome's own events (all four outcomes ended with the same 45), and
  the isolated-event subset (no other change of 1 point or more in the
  window) is reported next to the bundling split.

### Results (runner evidence)

- **Events.** 52 changes of at least 2 points from 2004 to 2017, 45 with
  complete outcomes and controls, in 21 countries: 35 cuts and 10 rises. The
  7 events left out are all of 2004 (Bulgaria, Czechia, Hungary, Latvia,
  Poland, Portugal, Slovakia): the control rule checks the rate in the year
  before the window, and the OECD series starts in 2000, so no country
  qualifies. Controls per event: 2 to 13, median 4. Median corporate tax
  revenue 2.72 % of GDP and compensation 45.31 % of GDP in the year before
  the event. Effects on real pay at *e* = +2 have a standard deviation of
  7.28 log points across events. 8 bundled with a change
  in employer contributions, 4 without contribution data (Bulgaria twice,
  Croatia, Romania).
- **Benchmark.** *b*(1) per point of cut, weighted like the estimate: 0.243
  log points (0.203 to 0.285). Median over events 0.234.
- **Real compensation per employee, per point of cut.** +0.055 log points at
  *e* = +2 (−0.190 to 0.306), +0.116 at *e* = 0, +0.163 at *e* = −4 (−0.303 to
  0.576). Implied *θ* 0.23 (−0.80 to 1.26). Minimum detectable effect 0.419
  per point, 3.6 times *b*(0.5). Placebo events: 90 % of false slopes between
  −0.366 and 0.367, and 79 % at least as large as the estimate.
- **Subsets.** Cuts only: −0.229 at *e* = +2 (−0.511 to 0.065), +0.236 at
  *e* = −4. Unbundled with contribution data (33 events): −0.330 (−0.559 to
  0.016), +0.430 at *e* = −4 (0.018 to 0.777). Isolated events (6): −0.207
  (−0.644 to 0.018), +0.603 at *e* = −4 (0.378 to 0.913). Positive values at
  *e* = −4 mean real pay grew more slowly than in the controls in the years
  before a cut.
- **Window to +4 (37 events to 2015).** +0.555 at *e* = +3 (0.003 to 1.128),
  +0.430 at *e* = +4 (−0.069 to 0.988). Implied *θ* 1.67 (−0.34 to 3.42).
- **Other outcomes, per point of cut, *e* = +2.** Corporate tax revenue −0.120
  points of GDP (−0.169 to −0.079), against a mechanical 0.102. Adjusted wage
  share +0.028 points (−0.084 to 0.149). Investment +0.216 points of GDP (0.007
  to 0.446), flat before the change.
- **Hungary in the panel.** Real compensation per employee −0.77 log points
  relative to controls at *e* = +2 (compensation includes the employer
  contribution that was cut).
- **Hungary, labour cost index.** Donors: Austria, Czechia, Germany, Ireland,
  Netherlands, Poland, Sweden. Wages and salaries: synthetic = Poland (weight
  1), pre-period RMSPE 3.1, gap +5.3 log points in 2017, +8.9 in 2018, +13.3 in
  2019, rank 3 of 8 (p = 0.375). Other labour costs: gap −8.9, −14.0, −8.1,
  pre-period RMSPE 2.1, rank 3 of 8.
- **Hungary, benchmarks.** Corporate tax revenue 2.28 % of GDP and compensation
  42.9 % of GDP in 2016: *b*(0.25) = 0.7, *b*(0.5) = 1.4, *b*(1) = 2.8 log points.
  The top rate implies a cut of 52.6 % of revenue. The government's ex ante
  costing (HUF 145 billion against HUF 689.9 billion of revenue in the 2016
  Budget) implies 21.0 %, and with it *b*(0.25) = 0.28, *b*(0.5) = 0.56,
  *b*(1) = 1.12 log points (added after the first run, from the config's
  `costing` entry). Full pass-through of the contribution cut into gross pay: 3.97 log points in
  2017, 2.05 in 2018, 0.83 in 2019 (6.85 in total). Minimum wage (HUF a month):
  111,000 in 2016, 127,500 in 2017, 138,000 in 2018, 149,000 in 2019.
  Corporate tax revenue: 2.28 % of GDP in 2016, 2.04 % in 2017, 1.32 % in 2018,
  1.25 % in 2019.
- **Reading.** The panel cannot tell *θ* = 0 from *θ* = 1, its sign depends on
  the subset, and cuts follow periods of slow wage growth. The Hungarian gap
  in gross wages is real in size but measures the whole package. If workers
  bore all of the corporate tax cut, it would account for 2.8 of the 13.3 log
  points by 2019 at the top rate, or 1.1 on the government's costing.

