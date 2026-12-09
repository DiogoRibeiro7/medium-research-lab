# Part 1 — Data readiness

Reviewed 9 December 2026. The input inventory advances the design without
creating a second copy of any source dataset. Publication receipts confirm
specific curated versions, not the current contents of every provider or
the completeness of the eventual analysis panel.

## Accepted archive inputs

The shared platform's ingestion artifacts for the Maddison and pay-gap
datasets contain accepted publication records and matching read-back
receipts. Both jobs succeeded on 9 December 2026. The following are the
exact verified archive identities. These are provenance identifiers, not
a grant to access private infrastructure.

| Field | Maddison historical output | WDI productivity and deflators |
| --- | --- | --- |
| Dataset ID | `historical-economics.gdp_population` | `pay-gap-decomposition.world_bank_wdi` |
| Registry commit | `08e51ec633d79577852962ed1989b991617bc931` | `abaa83444eb848ac54f8abd2ab8ac7d39e673a96` |
| Catalogue SHA-256 | `2993f3356dd405dc638f9cdcf48552da1fa632228f0fcac2813e6a3a15b51e42` | `6d76e689ae12a455af32d58619e63d43c4e0e65ff9236c24a3d9a517437599f0` |
| Parquet SHA-256 | `377f8dca9ccfdbcd008ca67b23b4b1bceae13d2560499a428d1ea1514779fc47` | `8a3d9861d297bcbea8fc1d01b4e52984d4b892b69cccaa4795b1268a973e4e41` |
| Rows | 131144 | 47880 |
| Bytes | 282652 | 240963 |
| Source format | xlsx-flat | worldbank-json |

Canonical source records:

- [Maddison Project Database 2023](https://github.com/DiogoRibeiro7/data/blob/08e51ec633d79577852962ed1989b991617bc931/datasets/maddison-project-database-2023/metadata.yaml).
  Source workbook SHA-256:
  `ecc5916ca12789b983fc4be437f8a354bbf4291323605324ac3e0aea4c57cbb6`.
  Preserve source attribution and the release's GDP and population units;
  verify the selected countries and years against the actual data.
- [WDI deflators, CPI and productivity](https://github.com/DiogoRibeiro7/data/blob/abaa83444eb848ac54f8abd2ab8ac7d39e673a96/datasets/world-bank-wdi-deflators-cpi-productivity-2026-12-07/metadata.yaml).
  The productivity observation file `SL.GDP.PCAP.EM.KD.json` has SHA-256
  `2e367a1a99a38437084edb6a399afb49100b6a2d071c18b118420bdfd9600d1c`.
  The curated table holds five indicators, not 47880 non-null productivity
  values. Select the indicator explicitly; count usable cells and preserve
  nulls and status flags. The recorded WDI source release is 2026-11-11.

A successful prior read-back is not a successful local resolution by this
lab's current SDK. Verify both byte identities again when filling the
local research cache.

## Existing population and national accounts

The retained v1 GDP-resilience catalogue identifies
`gdp-resilience.country_economy_year`:

- Catalogue SHA-256:
  `a015be95b133b5e9015c6add818d174011d5e9da0535a1816c18839895b2382a`.
- Parquet SHA-256:
  `0c70515b85fc1d1535afeeae452cc4f67bf649c73b93c942c63453b085e7d1a4`.
- 1023 rows, 154158 bytes; country/year grain, 33 economies, 1995–2025.
- Columns of interest: `country_iso3`, `year`, `population`,
  `population_presence`, `real_gdp_2015_usd`,
  `gdp_ppp_intl_dollars` and corresponding per-capita measures.

Its canonical [WDI source record](https://github.com/DiogoRibeiro7/data/blob/ce3cc0995411c124534408e2086772275ee2c7c8/datasets/world-bank-wdi-gdp-resilience-2026-11-26/metadata.yaml)
contains the population and GDP snapshots at WDI release 2026-11-11.
The [existing consumer record](https://github.com/DiogoRibeiro7/data/blob/main/consumers/data-platform-lab/world-bank-wdi-gdp-resilience-2026-11-26.yaml)
records verified earlier local integration. This catalogue is a reuse
candidate: fresh archive read-back in the lab is not yet demonstrated.
Do not confuse its current-PPP output with constant-PPP output. Build the
fixed EU-27 population from its members; the table has no published EU
aggregate row. Do not fetch population again unless vintage or coverage
review establishes a real gap.

The Eurostat quality-of-life and income/consumption/wealth snapshots are
canonical raw inputs already in the registry. Compatible curated archive
pins have not yet been established in this review. Curate the required
tables upstream if they are absent.

## Reader compatibility blocker

The lab currently locks data-platform-access and data-platform-lakehouse
at v0.2.0. The v0.2.0 generic catalogue parser does not accept
`xlsx-flat`. The [lakehouse v0.3.0 parser](https://github.com/DiogoRibeiro7/data-platform-lakehouse/blob/v0.3.0/src/data_platform_lakehouse/archive/generic.py)
accepts it. Upgrade the compatible access/lakehouse pair to the release
used to publish the workbook, preserve core/connectors compatibility, and
validate the committed lock and offline cache retrieval. Do not recurate
the workbook to avoid this reader mismatch, bypass verification or
hand-edit a catalogue. No SDK upgrade is claimed by this record.

## Missing modern indicators

Use the existing registry acquisition workflow's reviewed
`european-paradox` profile (pending merge and execution). The candidate
requests only the missing named WDI series, using fixed EU-27 members,
the published EU aggregate, US, China, UK and Japan over 1995–2025:

- `NY.GDP.MKTP.PP.KD`: real total GDP, constant 2021 PPP dollars.
- `NE.CON.PRVT.PP.KD`: real household and NPISH final consumption, constant
  2021 PPP dollars. Distinguish it from actual individual consumption and
  median disposable income.
- `SL.EMP.TOTL.SP.ZS` and `SP.POP.0014.TO.ZS`: employment ages 15+ and
  population age composition. Their combination provides an approximate
  employment-to-total-population ratio, not independent proof of a
  consistent productivity accounting identity.
- `SI.POV.GINI` and `SP.DYN.LE00.IN`: survey inequality and life expectancy.
  Retain survey coverage and income-versus-consumption comparability
  limitations; do not aggregate country Ginis into an EU Gini.

Check the candidate's actual source release against 2026-11-11 before
joining existing series. Verify source definitions, file integrity,
coverage and redistribution terms before promoting exact bytes.
Harmonised international median income and hours worked remain open
feasibility questions. Keep European-only comparisons when broader
comparability cannot be justified.

## Acceptance

1. Review the acquired candidate; register only verified new snapshots.
2. Resolve the SDK compatibility issue and verify the accepted archive
   pins through the updated reader.
3. Reuse existing curated national accounts and curate any missing
   necessary tables through the shared platform.
4. Finalise compatible geography, unit, vintage and missingness rules;
   create the complete article-data contract and run specification only
   when their inputs are verified.

Do not infer observations from row counts. No complete observation
coverage audit, empirical estimate or runner replay has been performed.
