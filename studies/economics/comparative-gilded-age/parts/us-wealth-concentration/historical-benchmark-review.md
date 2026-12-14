# Historical benchmark review — US wealth concentration

Review date: 13 December 2026.

## Published evidence: the original 2016 vintage is not the chart's exact series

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
February 2022 Tables II workbook already stored privately. The updated
wealth section (Tables II-E) is the next comparison candidate, not an
established matching series.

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

The exact two workbook files are already preserved in private R2.
They were not accessible in the current review environment: no private
R2 credentials or restored XLSX files were available, and direct access
to the pinned author workbook did not succeed. The published appendix
review is therefore separate from the pending byte-verified workbook
mapping. No worksheet, column, cell range or observation has been
claimed as verified from the stored workbook itself.

The accompanying [historical_audit.py](historical_audit.py) is a bounded
offline review aid for the existing restore procedure. It uses the two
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

This command uses local Git objects only; it performs no network access,
ingestion, or public artifact upload. The report can contain restricted
source cells; do not commit it or publish it in CI. The public tests
use synthetic rows only and do not require openpyxl. No real-data
execution or validated extraction is claimed.

The initial access limitation was resolved by the private run below.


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

Use the same existing private workflow and restoration mechanism after
updating its reviewed research commit and restore scope to the three
already preserved sources. Do not send a real-data report to public CI.
The private JSON may contain annual values and is not approved for
redistribution. The new comparison mode has synthetic tests; it has not
yet executed against the restored workbooks and modern snapshot.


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
years, integral numeric years and rejected ambiguous rows. The real annual
comparison must be rerun using the corrected merged research revision.
