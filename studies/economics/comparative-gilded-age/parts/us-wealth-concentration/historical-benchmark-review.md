# Historical benchmark review — US wealth concentration

The initial review took place on 13 December 2026. The private annual
comparison and independent checks finished on 17 December 2026.

## Annual comparison results

The 2022 DINA wealth series and Realtime Inequality have **44 common
years with observed shares (1976–2019)**. All three modern annual
conventions use those same years. The 2016 series uses family tax units,
so the overlap calculation excludes it.

| Source | Available annual shares | Treatment |
| --- | --- | --- |
| Saez–Zucman 2016 | 100 years, 1913–2012 | Keep the family tax unit estimates as a separate historical comparison. |
| DINA, February 2022 | 107 years, 1913–2019 | Use the wealth-ranked series for equal-split adults aged 20 and over. |
| Realtime Inequality | 50 years, 1976–2025 | Use complete calendar years for equal-split adults. The snapshot ends in September 2026. |

DINA lists 108 years from 1913 through 2020. The selected column has no
stored share for 2020. The extraction preserves that missing observation,
so 2019 is the last year available for a paired comparison.

Each difference is the modern share minus the DINA share for the same
year, in percentage points. The boundary check covers 1976, 1977 and
1978. Comparing 1975 in one source with 1976 in another would combine a
change over time with a change of source.

The DINA estimates match the 1916 and 1929 chart labels. The mean of
monthly shares matches the 1978 and 2025 labels. The ratio of annual
sums also matches both modern labels at one decimal place, so those
labels alone cannot distinguish the two conventions. The population
checks still fail. Retain the mean of monthly shares as the primary
modern measure and report the sources separately.

### Verification record

[Private run 50076592145](https://github.com/DiogoRibeiro7/data-platform/actions/runs/50076592145)
restored five files from the three existing backups. It produced identical
reports on two executions and removed the temporary inputs. The run used
the [corrected extractor](https://github.com/DiogoRibeiro7/medium-research-lab/commit/6b8d34cd3da1241a723e661a59414ddd8881c687),
the [private workflow](https://github.com/DiogoRibeiro7/data-platform/commit/b286647aaef009c9cb531326297dd8fcc90e40c6)
and [registry revision 0c031cc](https://github.com/DiogoRibeiro7/data/tree/0c031cc2187ab8fabf7a99f80481d8bef3949d63).
The JSON report in private artifact `17126447979` has SHA-256
`fa7a7a51006b5ca6c3ac0f379280083e2cc0552b339ddf014658f5704c6429e7`.

An independent check of the report matched all five file identities to
the registry contracts and six observations per workbook to the earlier
inspection. It reproduced every paired difference, the signed
boundary checks, the median and maximum absolute differences and the
root mean squared difference for each convention. The annual values and
discrepancies remain private. Reproducing the calculations leaves the
statistical comparability and redistribution questions open.

## Published evidence for the 2016 vintage

Saez and Zucman's 2016 QJE paper, Table I (printed page 552),
defines its baseline ranking unit as the family/tax unit. The
wealth denominator is aggregate net household wealth. The paper
distinguishes tax units from survey households and includes funded
pensions while excluding Social Security and unfunded pensions.

- [Published article, DOI 10.1093/qje/qjw004](https://doi.org/10.1093/qje/qjw004).
- [Author-hosted article PDF](https://gabriel-zucman.eu/files/SaezZucman2016QJE.pdf#page=34),
  Table I and section II.A.
- [Online appendix, Table B1](https://gabriel-zucman.eu/files/SaezZucman2016QJEAppendix.pdf#page=241),
  column 7 (top 0.01% wealth share), rows 1916 and 1929.
- [Individual-level variant of Table B1](https://gabriel-zucman.eu/files/SaezZucman2016QJEAppendix.pdf#page=244).
  Its published early-year entries have the same reported values;
  this does not establish an independently reconstructed early individual
  distribution. The baseline appendix labels estimates as mid-year.
- [Authors' current-series page](https://gabriel-zucman.eu/uswealth/)
  points to the updated DINA Tables II-E and WID, not just the original
  workbook.

A targeted review of the publisher-hosted appendix's indexed tabular
text gives the following two rounded benchmarks (not an XLSX extraction).
The large appendix could not be visually rendered in the review
environment; the paper's Table I was visually checked separately.

| Year | Chart (%) | 2016 appendix B1 (%) | Appendix minus chart (pp) |
| --- | ---: | ---: | ---: |
| 1916 | 11.8 | 11.4 | -0.4 |
| 1929 | 10.4 | 10.2 | -0.2 |

The values differ at the chart's displayed precision. Both sources
describe a highly concentrated upper tail, but this older published
vintage is not a successful exact reconstruction. The differences
cannot yet be attributed to one particular revision or population
conversion. Keep them separate from the conditional modern matches
documented in the registry. Do not splice them.

## More appropriate historical candidate

The [DINA release page](https://gabriel-zucman.eu/usdina/) identifies the
February 2022 Tables II workbook already stored privately. The annual
comparison uses the updated wealth section (Tables II-E).

The [WID codes dictionary](https://wid.world/codes-dictionary/) gives the
current identifier order (series type, concept, age, population unit).
For equal-split adults the candidate request is country US, share
`shweal992j`, group `p99.99p100`. The WID download documentation
identifies this percentile interval as the richest 0.01%. This is a
candidate key, not verification of Rattner's specific WID release or
a correction of a historical export's schema. Check the actual vintage
and its metadata before use. No new bulk download or storage request
is made here.

## Initial private workbook access limitation

The initial review used the published appendix because the two private
workbooks were unavailable in that environment. The private inspection
on 14 December resolved the access limitation.

In inspection mode, [historical_audit.py](historical_audit.py) uses the two
original contracts at the pinned registry commit, verifies exact length
and SHA-256 and inspects candidate data/wealth sheets. It records
one-based candidate header/year coordinates and unscaled possible
intersections in a private report. It deliberately does not choose a
column, interpret Excel percentage formats, harmonise statistical
units or approve a mapping. The scan limits (600 rows, 200 columns,
first 24 rows for header text) and output cap must be checked against
the actual workbook's dimensions; candidates may be absent, incomplete
or ambiguous. Formula cells use stored cached values; formulas are
not evaluated. Inspect the workbook itself for final units, notes and
the exact population definition.

Use a separate local Python environment with openpyxl 3.1.5 installed
(the research lab's dependency lock is unchanged). After restoring the
two workbooks via the existing registry mechanism, run from the research
repository root, choosing an output outside both Git checkouts:

```sh
python studies/economics/comparative-gilded-age/parts/us-wealth-concentration/historical_audit.py --registry-checkout ../data --restore-root ../private-research-data --output ../private-research-data/historical-wealth-review.json
```

The inspection uses local Git objects. Keep the report private because
it can contain restricted source cells. Public tests use synthetic rows
and do not require openpyxl.

## Private inspection completed, 14 December 2026

The [private data-platform run](https://github.com/DiogoRibeiro7/data-platform/actions/runs/49303808586)
restored both original workbook objects, verified their byte identities and
repeated the inspection byte-for-byte. The private report (artifact
`16759919140`) was inspected; its JSON SHA-256 is
`a96906791b28d42fa7b2860186ec313398ed91a52c94d6e6d90c299a5deeebab`.
No private report, source-cell excerpt or derived annual series is committed
here.

The 2016 vintage agrees with the already recorded published appendix
benchmarks. Its baseline population is family tax units. The February 2022
DINA workbook has a wealth-ranked table for equal-split individuals aged 20
and over; the income-ranked variant is not the selected series. The
2022 values reproduce the two historical chart annotations at one decimal
place (1916 and 1929). A second wealth-composition table gives the same
two benchmark values. The modern registry review likewise reproduces the
two modern annotations conditionally.

These are matches at displayed precision, not proof of the chart's exact
WID vintage, a common annual reference date, or identical wealth definitions.
The original 2016 and updated DINA statistical units must not be conflated.
The modern receipt still records failed group-population checks. No
harmonized percentile series or calibrated splice has been approved.

## Reviewed annual comparison

The existing script now supports `--mode compare` in the same private
environment. It reads the two reviewed historical columns and checks
headers, population labels, annual year keys and source identities. It
retains separate source series and missing shares. The modern source uses
the already reviewed registry accounting receipt and all three exact
modern file hashes; only complete calendar years enter the three annual
conventions. The primary convention remains the mean of monthly shares.

For the nominally corresponding DINA and modern labels, the output reports
conditional overlap differences (modern minus historical, in percentage
points) and the coverage and discrepancy statistics for each annual
convention. This is a diagnostic of agreement between independently
published estimates, not evidence that the underlying population or
wealth definitions are harmonized. There is no adjustment, splice, source
selection based on fit, or causal estimate. The population gate remains false.

For repeat execution, use the [private workflow](https://github.com/DiogoRibeiro7/data-platform/actions/workflows/us-wealth-historical-audit.yml)
with the revisions above. Keep real inputs and reports out of public CI.

## Annual execution correction

The [private comparison run 49328927018](https://github.com/DiogoRibeiro7/data-platform/actions/runs/49328927018)
restored and verified all five files, but failed during historical extraction
before reaching the modern comparison. The error was a noncontiguous or
unexpected historical year; the original error did not identify the dataset
or row. No annual comparison result was produced.

The prior byte-verified inspection established the common 1913--2012 table
geometry: both sources have matching year anchors at 1916, 1929, 1975, 1976,
1978 and 2012. The original workbook's worksheet extends beyond its reviewed
2012 data endpoint. The extractor now bounds the reviewed core by its
physical rows, refuses incorrect keys and retains unkeyed empty rows as
absent rather than manufacturing observations. The later DINA extension
is read only within the reviewed layout and allowed release-year bound;
non-data footer material cannot create additional observations. Exact
integral numeric year cells are accepted, without rounding fractional years.
A missing anchor or ambiguous row remains an error with dataset and row
context. The private output also reports actual year coverage and missing keys
and shares. These changes do not alter any source pin, population definition,
annual convention or overlap estimand.

Synthetic regression tests cover footer dates, missing keys, later DINA
years, integral numeric years and rejected ambiguous rows. The corrected
run succeeded. The original error still does not identify which row
triggered the failure.
