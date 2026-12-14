# Part 1 — Data readiness

Initial review 9 December 2026; archive acceptance updated 10 December 2026. The input inventory advances the design without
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
records verified earlier local integration. The platform's access-scenario A report on 9 December 2026 verified the
same 1,023-row Parquet identity on a canonical archive read and on a
subsequent offline cache read. The base v1 catalogue above is the pin in
this article contract, not the serving-placement catalogue. Combined
resolution of all nine inputs in the research lab remains pending.
Do not confuse its current-PPP output with constant-PPP output. Build the
fixed EU-27 population from its members; the table has no published EU
aggregate row. Do not fetch population again unless vintage or coverage
review establishes a real gap.

## Newly accepted comparative inputs

On 10 December 2026 the corrected registry ingestion job completed and
read back all six tables using least-privilege read access. Its source
registry revision is `c7383b80d9d3e904bf086567bac8455f67913d1d`.
The catalogue identity is `1656001049baec9cdc9304e40c10de47fafc3f81dfbbe5d45b1d29a52233a111`. All six Parquet objects
were reused; the corrected registry metadata produced an accepted
catalogue. The publication and read-back receipts agree on every identity.

| Contract alias | Curated rows | Bytes |
| --- | ---: | ---: |
| comparative_wdi | 5952 | 37416 |
| ppp | 2480 | 7031 |
| median_income | 335 | 3148 |
| life_expectancy | 310 | 2618 |
| healthy_life_years | 910 | 4016 |
| life_satisfaction | 211 | 3027 |

The exact selected columns, catalogue hashes and Parquet hashes are in
[article-data.json](article-data.json). The additional canonical
[income, consumption and wealth snapshot](https://github.com/DiogoRibeiro7/data/tree/main/datasets/eurostat-income-consumption-wealth-2026-12-01)
is not required for this initial comparison: it is an experimental
resource-share series, rather than a harmonised international inequality
panel. No new curation or ingestion is required for it at this stage.

### Source lineage and coverage

- [WDI comparative snapshot](https://github.com/DiogoRibeiro7/data/blob/c7383b80d9d3e904bf086567bac8455f67913d1d/datasets/world-bank-wdi-european-paradox-2026-12-09/metadata.yaml):
  all six original observation responses use release 2026-11-11.
  There are 5,660 observed cells and 292 explicit nulls, out of 5,952
  requested cells; no absent keys. GDP, employment and age composition
  have 992 observations each; consumption has 984, Gini 740 and life
  expectancy 960. The survey-based Gini has no EU aggregate.
- [Eurostat quality-of-life snapshot](https://github.com/DiogoRibeiro7/data/blob/c7383b80d9d3e904bf086567bac8455f67913d1d/datasets/eurostat-europe-quality-of-life-2026-12-01/metadata.yaml):
  five existing original JSON-stat responses; retain dimensions, units and
  status flags. The coverage of the specific analytical selections is
  not inferred from the total table row counts.

The updated contract has nine tables in four distinct catalogues. The
curated row counts describe all stored rows, including earlier years,
unused indicators, missing values and other dimensions. They are not a
balanced analysis sample.

## Reader compatibility resolved

Lab PR [35](https://github.com/DiogoRibeiro7/medium-research-lab/pull/35)
upgraded access and lakehouse to v0.3.0. Integration
[CI run 48365333165](https://github.com/DiogoRibeiro7/medium-research-lab/actions/runs/48365333165)
passed the XLSX-flat catalogue reader regression checks. The curated
Maddison workbook therefore needs no conversion to a different format.
The test is synthetic; it does not prove that the real nine-table
contract has been loaded into the research cache.

## Modern indicators and remaining measurement limits

The reviewed registry snapshot supplies the six WDI series from the
acquired `european-paradox` profile, fixed EU-27 members, the published
EU aggregate, US, China, UK and Japan over 1995–2025:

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

The candidate matches the existing WDI release date. The exact raw
bytes and redistribution terms were reviewed before registration.
Check compatible statistical definitions and coverage before joining
series.
Harmonised international median income and hours worked remain open
feasibility questions. Keep European-only comparisons when broader
comparability cannot be justified.

## Offline resolution and next analysis

Resolve the complete contract into the verified research cache through
the shared data platform's curated-read access, separately from the
analysis process. The research lab consumes only the offline cache.
The current public study-release rebuild script discovers generic
recipes in a public platform-lab revision; it does not automatically
reconstruct this mixed v1/v2 contract and the newer native control-plane
recipe. Do not give the public repository archive credentials or bypass
hash verification. Use an authorised prepared cache for the first run;
a public release requires an independently reviewed reproducible input
delivery path.

The next implementation will validate country/year keys, select explicit
indicator and unit dimensions, report missing and flagged observations,
and construct the fixed EU-27 population-weighted panels. For the WDI
GDP-per-worker decomposition, compare the independently reported GDP
per worker with the implied value using the employment-to-population
proxy; report residual inconsistency, not a forced identity.

Harmonised international median income and hours worked are not
established by these inputs. Eurostat medians, AIC and well-being remain
separate European comparisons; do not infer international medians from
household consumption. Do not average national Ginis to infer an EU Gini.

All nine pins are grounded in accepted source identities and their
selected columns were checked against catalogue/read-back descriptions.
The lab has not yet resolved the complete contract offline, and no
empirical estimate, run specification, analysis replay or publication
handoff is claimed by this commit.

## Implementation

The study now has a deterministic platform-mode analysis and declared run
specification. Synthetic tests exercise complete-member weighting, missingness,
unit and dimension checks, duplicate refusal, common endpoints, and the
independent-productivity reconciliation. Actual nine-table offline resolution,
execution and replay are still required; no results are claimed.

## Subsequent editorial status

The earlier pending-run statements above record the state at design and
implementation time. The later authorised run and matching offline replay
were reported as successful in the editorial evidence review. This public
record does not contain the private execution archive or establish an
independent public replay path. See the [Part 1 status](README.md).
