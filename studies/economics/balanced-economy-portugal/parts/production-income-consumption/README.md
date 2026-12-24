# Production, national income, consumption and household income: Portugal, Ireland and the EU27

Reproduces every number, table and figure of the chapter *GDP per Capita, National Income and Household
Consumption* of the book *A Balanced Economy for Portugal*.

## Question and design

Where does Portugal stand relative to Ireland and the EU27 on five measures of prosperity, and why do they
diverge? Descriptive accounting only: ratios of published aggregates, conversion with purchasing power parities,
and a recalculation per head with another population. No estimation, no imputation, no causal claim.

- **Measures per head (EU27 = 100):** volume per head in PPS, (X / PPP / N) / (X_EU27 / N_EU27), for GDP
  (`B1GQ` with the GDP parity) and actual individual consumption (`P41` with the `A01` parity), 1995-2025. The
  recomputed indices agree with Eurostat's published rounded `VI_PPS_EU27_2020_HAB` for 2025 (PT 82 and 88,
  IE 219 and 94).
- **National income per head:** Portugal's gross national income (`B5G`, total economy) and Ireland's modified
  gross national income (GNI*, CSO), each deflated with the GDP parity, against the EU27's gross national income
  per head.
- **Household income:** EU-SILC mean and median equivalised net income in PPS (`ilc_di03`), survey 2025
  (incomes of 2024).
- **Income paid abroad:** received minus paid by the total economy for compensation of employees (`D1`),
  property income (`D4`) and distributed income of corporations (`D42`).
- **Household shares:** compensation of employees received and gross disposable income (`B6G`) of households
  (`S14_S15`) as a percentage of GDP, 2000, 2015 and 2025.
- **Population revision:** Portugal's 2025 measures per head recomputed with the revised average population
  (Eurostat `demo_gind`, 11,405,627) instead of the national-accounts population (10,804,160), holding every
  aggregate fixed. This is the mechanical bound of the revision, not a forecast of the rebenchmarked accounts
  due in March 2027.

## Results

| Measure, 2025 | Portugal | Portugal, revised population | Ireland |
| --- | ---: | ---: | ---: |
| GDP per head | 82.2 | 77.8 | 218.7 |
| National income per head | 81.3 | 77.0 | 121.7 (GNI*) |
| Actual individual consumption per head | 87.6 | 83.0 | 93.6 |
| Mean equivalised household income | 76.5 | | 112.3 |
| Median equivalised household income | 73.5 | | 112.4 |

- Portugal's gross national income was 98.5% of GDP in 2025. Net property income paid abroad was EUR 8,367
  million (2.7% of GDP), of which net distributed income of corporations EUR 6,341 million (2.1%), the largest
  net outflow in the series from 1995. Net compensation of employees from abroad was EUR 2,025 million.
- Portugal's consumption per head was 90.4 in 2000, peaked at 91.8 in 2006, fell to 80.0 in 2012 and was 87.6 in
  2025.
- Households received disposable income equal to 31.4% of GDP in Ireland in 2025 (47.1% in 2000), against 60.8%
  in the EU27 and 69.5% in Portugal.
- Portugal's median household income was between 63.8% and 68.8% of the EU27 median in the surveys of 2011 to
  2024 and 73.5% in the survey of 2025. A single-wave jump to be confirmed by later waves.

Full results: `results/results.json` and the four CSV tables, in the verified publication handoff.

## Limitations

- Purchasing power parities are estimates, and Eurostat calls the 2024 and 2025 parities preliminary. Close
  index values should not be ranked.
- The national accounts still use the population before INE's revision of 22 June 2026. The revised-population
  column holds the aggregates fixed and is therefore the largest mechanical fall.
- GNI* (CSO) and gross national income (Eurostat) are not the same concept; the comparison shows orders of
  magnitude.
- EU-SILC is a survey with sampling error and a one-year income lag.

## Inputs

| Alias | Dataset | Catalogue | Parquet |
| --- | --- | --- | --- |
| `gdp` | `balanced-economy.nama_10_gdp` | `958e6531…` | `8f9a3e69…` |
| `population` | `balanced-economy.nama_10_pe` | `958e6531…` | `b4ff58ac…` |
| `ppp` | `balanced-economy.prc_ppp_ind_1` | `958e6531…` | `e9c36753…` |
| `sectors` | `balanced-economy.nasa_10_nf_tr` | `958e6531…` | `f9002c09…` |
| `silc` | `balanced-economy.ilc_di03` | `958e6531…` | `7eef2ec6…` |

Registry snapshot `eurostat-balanced-economy-measures-2026-12-24` at registry commit `4c78ae5`, curated by the
data platform's `balanced-economy` job. The archive catalogue was reproduced locally with the locked platform;
hosted publication is attested only by the control plane's acceptance record. The two constants in
`config.json` cite their sources: Eurostat `demo_gind` (registered in `eurostat-portugal-population-revision-2026-12-05`)
and CSO Annual National Accounts 2025 (external record `cso-ireland-annual-national-accounts`).

Cite Eurostat and the Central Statistics Office (Ireland, CC BY 4.0).

## Evidence

The runner's run and its byte-identical replay are at source commit
`85a95f9f876744f13ae97356d94a8fc08b443bdc`, with the locked dependencies, the platform inputs resolved offline
from the verified cache. [publication/run-manifest.json](publication/run-manifest.json) (SHA-256
`c98eb41d9594dc7c3af438192fc88567f62abfad073ee3b8f6d939bfb78bb32a`) records every input and output fingerprint, and
[publication/publication.json](publication/publication.json) (SHA-256 `1ed0bd55d08614c1979618e3c73fc5a176ae71591395143637fe695fa399a590`) the selected
assets. The figures are in [publication/figures/](publication/figures/): `<id>.png` for Medium, `<id>.pdf` for
print (117 mm) and `<id>.json` for caption, alt text and source. No release has been made.

## Reproduce

```bash
poetry sync --extras platform --extras figures
poetry run medium-research run --spec studies/economics/balanced-economy-portugal/parts/production-income-consumption/run.json --destination ../balanced-economy-run
poetry run medium-research reproduce --spec studies/economics/balanced-economy-portugal/parts/production-income-consumption/run.json --destination ../balanced-economy-replay --expected ../balanced-economy-run/manifest.json
```

The pinned catalogue and Parquet files must be in the SDK's verified cache. Tests with synthetic rows:
`tests/test_balanced_economy_measures.py`.
