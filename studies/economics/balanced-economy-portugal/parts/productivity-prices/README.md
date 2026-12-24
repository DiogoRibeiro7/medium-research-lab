# Productivity measured in prices: Portugal against the EU27, Spain, Italy, Germany and Poland

Reproduces every number, table and figure of the chapter *Productivity Measured in Prices* of the book *A
Balanced Economy for Portugal*.

## Question and design

Labour productivity is value added per hour, and value added is measured at the prices products fetch. Three
descriptive questions, accounting only, no estimation and no imputation:

- **Price and volume, 2000-2024.** Growth of value added per hour at current prices, split exactly into
  volume per hour (chain-linked 2020 prices) and the implicit price of value added: nominal = volume x price,
  whole economy and each NACE section, for Portugal, Spain, Italy, Germany, Poland and the EU27. Hours are
  hours worked by all workers. Chain-linked industry volumes are never summed across industries.
- **The gap in 2024.** Portugal's value added per hour in euro against the EU27 by industry, the whole-economy
  ratio at the EU27's mix of hours across industries, and the ratio in purchasing power standards with the GDP
  parity. No industry price levels exist, so the industry ratios mix prices and volumes.
- **Export unit values, 2010-2024.** Euro per kg of exports of bottled wine (HS 220421) and leather footwear
  (HS 6403) to all countries, Portugal, Italy, Spain and France, with 2025 as provisional. Net masses break
  before 2010 (see the registry dataset), so the series starts in 2010. An arithmetic illustration values
  Portugal's 2024 export mass at Italy's unit value.

The whole-economy volume growth for Portugal, 21.9 per cent, equals the total in the sector decomposition of
Medium-Blog's `portugal-low-wage-trap` study (PR #926), which uses the same registry snapshot. That study
decomposes the growth into within-industry and reallocation effects; this part does not repeat it.

## Results

| 2000-2024, value added per hour | Nominal | Volume | Price | Price share of log growth |
| --- | ---: | ---: | ---: | ---: |
| Portugal | +114.8% | +21.9% | +76.2% | 74% |
| Spain | +99.7% | +18.5% | +68.5% | 75% |
| Italy | +62.3% | +3.8% | +56.3% | 92% |
| Germany | +96.8% | +24.5% | +58.0% | 68% |
| Poland | +294.8% | +100.7% | +96.8% | 49% |
| EU27 | +109.2% | +27.8% | +63.6% | 67% |

- **Gap in 2024.** Portugal's value added per hour was EUR 25.0 against EUR 46.1 in the EU27 (54.1%). At the
  EU27's mix of hours across industries it would be 56.6%, so the mix explains about 2.5 points of the gap. In
  purchasing power standards (GDP price level 81.7% of the EU27) it is 66.2%. Every industry but energy and
  finance is below the EU27 level in euro per hour: agriculture 82%, accommodation and food 75%, manufacturing
  47%, administrative and support services 37%.
- **Bottled wine.** Portugal EUR 2.90 per kg in 2010 and 3.39 in 2024 (+16.7%), Italy 2.48 and 4.47 (+80.0%),
  France 4.09 and 7.70 (+88.1%), Spain 1.76 and 2.85 (+61.6%). Portugal was at 76% of Italy's unit value in
  2024. At Italy's unit value Portugal's 2024 export mass would have earned EUR 276 million more than its EUR
  864 million.
- **Leather footwear.** Portugal EUR 28.93 per kg in 2010 and 40.04 in 2024 (+38.4%), Italy 47.12 and 95.92
  (+103.6%), France 44.43 and 104.07 (+134.3%), Spain 34.55 and 34.75 (+0.6%). Portugal was at 42% of Italy's
  unit value. At Italy's unit value Portugal's 2024 export mass would have earned EUR 1,968 million more than its
  EUR 1,410 million.

Full results: `results/results.json` and the three CSV tables in the publication handoff.

## Limitations

- The implicit price of value added is a deflator of the whole industry's output net of inputs, not the price
  of a product. Growth in it includes better quality and different products as well as dearer ones.
- Industry ratios in euro mix price levels and volumes. Only the whole economy is converted with a parity.
- A unit value mixes price and product mix. Italy's and France's shoes include luxury brands. The illustration
  at Italy's unit value is arithmetic, not a forecast or an achievable target.
- France's footwear unit value falls from about 104 to 64 euro per kg in 2025, which is provisional.

## Inputs

| Alias | Dataset | Catalogue | Parquet |
| --- | --- | --- | --- |
| `exports` | `balanced-economy-prices.comext_exports` | `80a56376…` | `b1285207…` |
| `value_added` | `balanced-economy-prices.nama_10_a64` | `80a56376…` | `dbf5e0eb…` |
| `hours` | `balanced-economy-prices.nama_10_a64_e` | `80a56376…` | `de70f9aa…` |
| `ppp` | `balanced-economy.prc_ppp_ind_1` | `958e6531…` | `e9c36753…` |

Registry snapshots `eurostat-comext-wine-footwear-exports-2026-12-24` and `eurostat-services-relative-prices`
at registry commit `c65f37f`, curated by the data platform's `balanced-economy-prices` job, and the PPP table of
the `balanced-economy` job. The archive catalogues were reproduced locally with the locked platform; hosted
publication is attested only by the control plane's acceptance record. Cite Eurostat.

## Evidence

The runner's run and its byte-identical replay are at source commit `9ea86ce0333727929647df6275201827031182eb`, with the locked
dependencies, the platform inputs resolved offline from the verified cache.
[publication/run-manifest.json](publication/run-manifest.json) (SHA-256 `26ab0c192b77538aba277dd17b240d17fbb4d9389ec30aa15d94341e7cd2b611`) records every input
and output fingerprint, and [publication/publication.json](publication/publication.json) (SHA-256
`97e8c11005f9310e4d7959136d3b6d69688b2efca1d14cebc6344a108e3e2d8d`) the selected assets. The figures are in [publication/figures/](publication/figures/):
`<id>.png` for Medium, `<id>.pdf` for print (117 mm) and `<id>.json` for caption, alt text and source. No release
has been made.

## Reproduce

```bash
poetry sync --extras platform --extras figures
poetry run medium-research run --spec studies/economics/balanced-economy-portugal/parts/productivity-prices/run.json --destination ../balanced-economy-prices-run
poetry run medium-research reproduce --spec studies/economics/balanced-economy-portugal/parts/productivity-prices/run.json --destination ../balanced-economy-prices-replay --expected ../balanced-economy-prices-run/manifest.json
```

Tests with synthetic rows: `tests/test_balanced_economy_prices.py`.
