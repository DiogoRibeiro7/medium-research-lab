# Profit margins and returns on capital: Portuguese food retail, Europe and Jeronimo Martins

Reproduces every number, table and figure of the chapter *Profit Margins and Returns on Capital* of the book *A
Balanced Economy for Portugal*.

## Question and design

A business can keep a thin margin on what it sells and still earn a high return on the capital it ties up,
because return = margin on sales x sales per unit of capital. Three descriptive questions, accounting only, no
estimation and no imputation:

- **Sector margins.** Gross operating surplus (value added minus personnel costs) as a percentage of turnover and
  of value added, for supermarkets and hypermarkets (NACE G4711), retail (G47), food wholesale (G463), food
  manufacturing (C10) and the total business economy, in Portugal, Spain, France, Italy, Germany, Poland and the
  EU27, 2021-2024 (Eurostat `sbs_ovw_act`), and Portugal's supermarkets in 2008-2020 (`sbs_na_dt_r2`, which
  breaks with the later table). The cross-country comparison uses 2023, the latest year in which the EU27
  aggregate publishes turnover and surplus for G4711. Rates are computed from levels.
- **Segment margins and returns.** From the audited segment note of Jeronimo Martins, for Portugal Retail (Pingo
  Doce) and Portugal Cash and Carry (Recheio), 2022-2025: EBIT and EBITDA over net sales, net assets (segment
  assets minus segment liabilities) and EBIT over average net assets, with the identity return = margin x sales
  over average net assets checked exactly.
- **Supplier credit and dividends.** For the group, 2021-2025: total working capital in days of net sales,
  inventories and trade creditors in days of cost of sales (2024-2025), net margin, return on average equity
  attributable to shareholders, EBIT over average invested capital, and dividends paid (dividend per share x
  outstanding shares, checked against the 371 million euro the 2025 report states).

## Results

| Gross operating surplus, 2023 | % of turnover | % of value added |
| --- | ---: | ---: |
| Supermarkets (G4711), Portugal | 3.3 | 25.0 |
| Supermarkets, EU27 | 4.4 | 29.4 |
| Supermarkets, range of the six countries | 2.7 (France) to 7.8 (Poland) | 21.2 to 47.5 |
| Business economy, Portugal | 12.9 | 45.4 |
| Business economy, EU27 | 11.7 | 43.1 |

| Jeronimo Martins segment | Year | EBIT, % of net sales | Net assets, EUR m | EBIT, % of average net assets |
| --- | --- | ---: | ---: | ---: |
| Pingo Doce | 2023 | 1.85 | 517 | 19.5 |
| Pingo Doce | 2024 | 1.56 | 497 | 17.6 |
| Pingo Doce | 2025 | 1.63 | 485 | 20.0 |
| Recheio | 2023 | 3.68 | 26 | 217.8 |
| Recheio | 2024 | 3.17 | 18 | 195.5 |
| Recheio | 2025 | 3.22 | 20 | 236.8 |

- **Portuguese supermarkets** kept 3.3 per cent of turnover as gross operating surplus in 2023 and 2024, below
  the EU27 (4.4 per cent in 2023), Spain, Italy, Germany and Poland and above France. Their gross margin on goods
  for resale was 21.4 per cent of turnover and personnel costs took 75.0 per cent of value added. The rate fell
  from 4.4 per cent in 2008 to 3.3 to 3.5 per cent since 2019 (the two tables break in 2021).
- **Pingo Doce** earned EBIT of EUR 98 million on net sales of EUR 5,995 million in 2025 (1.6 per cent), while its
  segment liabilities were 82.5 per cent of its segment assets, leaving net assets of EUR 485 million; EBIT was
  20.0 per cent of average net assets. Net sales were about 12 times average net assets. **Recheio** earned EBIT of
  EUR 45 million on EUR 1,399 million of net sales (3.2 per cent) with net assets of EUR 20 million.
- **The group.** Net margin 1.8 to 2.5 per cent of net sales in 2021-2025; return on average equity attributable
  20.5 to 29.4 per cent in 2022-2025. Total working capital was between -44 and -58 days of net sales. In 2025,
  inventories were 29 days of cost of sales and trade creditors (including accrued costs and deferred income) 97
  days, 3.4 times inventories. Dividends paid in 2021-2025 were EUR 1,810 million, 59 per cent of net income
  attributable over the same years. Biedronka (Poland) made 70 per cent of 2025 net sales and 1,305 of the
  1,338 million euro of EBIT; Pingo Doce 17 and 7 per cent, Recheio 4 and 3 per cent.

Full results: `results/results.json` and the CSV tables in the publication handoff.

## Limitations

- Gross operating surplus is not profit: it is before depreciation, interest, rents on property not recorded as
  purchases, and tax, and in retail it includes the income of unpaid owners of small shops.
- Segment liabilities include trade creditors and lease liabilities as allocated by the company. Net assets are
  a capital base of each segment, not the equity of a subsidiary, and EBIT over net assets is before tax.
- Trade creditors in the consolidated balance sheet include accrued costs and deferred income, so creditor days
  overstate the days owed to suppliers alone. Total working capital and invested capital are management measures.
- Dividends paid in a year come from the previous year's profit, so the five-year payout ratio is approximate.
- Group ratios describe a group that is mostly Polish. Company figures are as printed (2022-2023 segment rows
  from the 2023 report, not restated) and transcribed by hand with internal sum checks (registry dataset
  `jeronimo-martins-accounts-2021-2025`).

## Inputs

| Alias | Dataset | Catalogue | Parquet |
| --- | --- | --- | --- |
| `sbs` | `balanced-economy-margins.sbs_ovw_act` | `a3849417…` | `3663f7fe…` |
| `sbs_old` | `balanced-economy-margins.sbs_na_dt_r2` | `a3849417…` | `750afd79…` |
| `accounts` | `balanced-economy-margins.jm_accounts` | `a3849417…` | `b08b9ede…` |

Registry snapshots `eurostat-retail-margins-2026-12-25` and `jeronimo-martins-accounts-2021-2025` at registry
commit `ea354a5`, curated by the data platform's `balanced-economy-margins` job (platform merge `afaee21`). The
archive catalogue was reproduced locally with the locked platform; hosted publication is attested only by the
control plane's acceptance record. Cite Eurostat and the Jeronimo Martins annual reports.

## Evidence

The runner's run and its byte-identical replay (with a different hash seed) are at source commit
`33b5c015710d5315dc59eacad2708470d268dbb6`, with the locked dependencies, the platform inputs resolved offline
from the verified cache. [publication/run-manifest.json](publication/run-manifest.json) (SHA-256
`97022fc055c6cf8384ec122d3e97c252a740f2392e3f53b99a50e764b4f3bb86`) records every input and output fingerprint,
and [publication/publication.json](publication/publication.json) (SHA-256
`7afb1d648d3fbf7862ae0fb54b7440f7ee4d0debfcdce719cc150285f9f54078`) the selected assets. The figures are in
[publication/figures/](publication/figures/): `<id>.png` for Medium, `<id>.pdf` for print (117 mm) and `<id>.json`
for caption, alt text and source. No release has been made.

## Reproduce

```bash
poetry sync --extras platform --extras figures
poetry run medium-research run --spec studies/economics/balanced-economy-portugal/parts/margins-returns/run.json --destination ../balanced-economy-margins-run
poetry run medium-research reproduce --spec studies/economics/balanced-economy-portugal/parts/margins-returns/run.json --destination ../balanced-economy-margins-replay --expected ../balanced-economy-margins-run/manifest.json
```

Tests with synthetic rows: `tests/test_balanced_economy_margins.py`.
