# Historical baseline readiness

Gate 02/08; planned PR 3/10. No counterfactual estimates or causal
claims. The acquisition PR was [data#436](https://github.com/DiogoRibeiro7/data/pull/436);
the canonical snapshot is [pinned at its merged commit](https://github.com/DiogoRibeiro7/data/tree/57c29dbacb8ffd6c8fbd0d7eeb98b84d4a222b2e/datasets/us-federal-fiscal-macro-baseline-2026-12-12).
[baseline-inputs.json](baseline-inputs.json) pins all 19 files with
their exact sizes and SHA-256 identities from the registry metadata.
No new provider fetch, data copy in Git, dependency, workflow or
platform package is required.

## Observed source inspection

The merged archive has 57 XLSX members; Tables 1.1, 7.1, 3.1 and 10.1
contain the historical receipts/outlays, debt held by the public,
net interest (nominal USD millions), and nominal fiscal-year GDP
(nominal USD billions), respectively. Table 3.1 repeats the interest
label in percentage sections, so the extractor selects the first
nominal-dollar section only. The selected OMB vintage is internally
coherent through FY2025; estimate rows are excluded. The initial
FY1980 stock and FY1981 onward flows are distinct. Fiscal years after
the 1976 transition end on September 30.

All 13 FRED CSV headers and date ranges were inspected from the
merged registry commit. Each has zero explicit missing observations
within its native published interval.

| Series | Native period | Rows | Units / concept |
| --- | --- | ---: | --- |
| FYGFDPUB | 1939–2025 fiscal years | 87 | CEA debt held by the public, USD billions |
| FYFR | FY1947–2026 | 80 | OMB federal receipts, USD millions |
| FYONET | FY1947–2026 | 80 | OMB federal net outlays, USD millions |
| GDP | 1947Q1–2026Q3 | 319 | BEA nominal USD billions, SAAR |
| GDPC1 | same | 319 | BEA real GDP, chained 2017 USD billions, SAAR |
| GPDIC1 | same | 319 | BEA real private investment, chained 2017 USD billions, SAAR |
| PCECC96 | same | 319 | BEA real consumption, chained 2017 USD billions, SAAR |
| GDPDEF | same | 319 | BEA implicit price deflator, index 2017=100, SA |
| W006RC1Q027SBEA | same | 319 | BEA federal current tax receipts, USD billions, SAAR |
| A074RC1Q027SBEA | same | 319 | BEA federal personal current taxes, USD billions, SAAR |
| B075RC1Q027SBEA | same | 319 | BEA federal taxes on corporate income, USD billions, SAAR |
| PAYEMS | Jan 1947–Sep 2026 | 957 | BLS nonfarm payroll employment, thousands, SA |
| FEDFUNDS | Jul 1954–Sep 2026 | 867 | Federal Reserve effective federal funds rate, percent |

SAAR means seasonally adjusted annual rate, not the cash flow for a
single quarter. NIPA taxes are distinct from cash-budget receipts.
All series retain their native units; in the fiscal output, use
nominal USD billions throughout. Do not sum real chained-dollar
components. Complete monthly quarters use three monthly observations
with equal weights; no early policy rate is imputed. The potential
complete macro window begins 1954Q3 (289 quarters through 2026Q3);
the actual estimation sample must also intersect the future shock
series, controls and lag/horizon requirements.

The Treasury API responses are complete single pages: debt-to-penny
1 record; MTS tables 2, 3, 5 and 6 have 15, 57, 811 and 49 records.
All refer to September 30, 2026. **Actual Treasury amount fields are
in dollars, not millions.** Table 2 totals reconcile with Table 3 and
Table 5 outlays. Current FYTD amounts are not budget estimates.
Gross interest on Treasury securities in Table 3 is not unified-budget
net interest, and no uniquely identified net-interest total was found
in the acquired MTS tables. FY2026 receipts, outlays, debt and FY GDP
can be reported separately, but the complete accounting baseline
ends at FY2025 until net interest is independently reconciled.
Do not fill this gap with an OMB projection.

The FRED FYFR/FYONET snapshot and OMB archive differ in recent years:
FY2025 receipts are 5,234,616.386 million in FRED versus 5,236,421
million in OMB Table 1.1. Preserve the vintages; use OMB Table 1.1
with Table 7.1 and Table 3.1 for M0. The BEA latest-vintage quarterly
GDP-derived fiscal denominator is an independent cross-check against
OMB Table 10.1, not a silent replacement. Differences between fiscal
deficits and debt changes remain an explicit stock-flow residual.

## Reproduce the baseline

The existing platform's generic recipe does not flatten this OMB ZIP
or the nested Treasury API responses. Rather than expand shared
infrastructure, use the already released raw-contract interface of
data-platform-access v0.4.0, installed by this repository's locked
platform extra. Its explicit canonical registry transport retrieves
only the exact merged registry bytes, never the upstream sources.
The study-specific extraction is deterministic and offline.

From the research repository root, using an existing workspace outside
the checkout (create it if necessary) and a fresh output directory:

```bash
poetry sync --extras platform
mkdir -p ../us-tax-baseline-work
poetry run python -c "from pathlib import Path; from data_platform_access.cache import Cache; from data_platform_access.raw import RawFiles, RawTransportFactory; RawFiles(Cache.from_env(), transport=RawTransportFactory.registry()).materialise([Path('studies/economics/us-tax-policy-counterfactuals/baseline-inputs.json')], Path('../us-tax-baseline-work'))"
poetry run python studies/economics/us-tax-policy-counterfactuals/prepare_baseline.py --workspace ../us-tax-baseline-work --destination ../us-tax-baseline-output
poetry run pytest -q tests/test_us_tax_policy_baseline.py
```

For offline-only materialisation use RawFiles with policy
Policy.OFFLINE from data_platform_access.policy and an already verified
cache. No fallback or network call is made by prepare_baseline.py.
The existing runner's curated article-data mode does not yet support
raw contracts: do not fabricate article-data catalogue or Parquet pins.
The separate raw materialisation and preparation commands form this
study's bounded baseline preparation path. No new generic adapter or
archive publication is claimed.

Outputs:

- fiscal-actuals.csv: 46 OMB rows (FY1980–2025), nominal billions,
  fiscal-year debt/GDP and stock-flow residual.
- quarterly-macro.csv: 319 native-quarter rows, monthly averages when
  complete, with original series identifiers.
- vintage-crosschecks.csv: OMB/FRED/BEA overlap in clearly named units.
- coverage.json: raw contract identity, row counts, missingness,
  complete quarters and the separate partial FY2026 observation.

All input bytes are rechecked before computation. An incomplete
Treasury page, duplicate date, unsupported workbook layout, accounting
identity failure or corrupt input stops preparation. The synthetic
tests exercise the unit and fiscal-calendar transformations,
missingness, ZIP workbook selection, exact totals and pinned hashes.

## Remaining acceptance evidence

Actual source structure, date ranges and registry metadata were
inspected in this PR. Full Python materialisation and execution on the
canonical files, and CI results, are not asserted until a real run
succeeds. The resulting local evidence should be retained for M0 and
M1. The raw pins satisfy immutable source identity without introducing
a separate curation service. Future analysis must record both the
contract SHA-256 and the exact code commit and output hashes. If full
execution exposes a mismatch, correct it in this PR before counting
the gate as complete.

Next planned gate: legislative provision ledger and narrative tax
shocks (PR 4/10); no further data-platform development is in scope.
