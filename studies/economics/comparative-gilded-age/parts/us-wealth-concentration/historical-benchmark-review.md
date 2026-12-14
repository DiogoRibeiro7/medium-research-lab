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

## Private workbook mapping remains blocked on input access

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

The next decision is whether the stored updated workbook provides
a compatible equal-split historical series. If not, stop the exact
chart-reproduction branch and retain the independent historical and
modern estimates with their respective caveats, unless the owner
separately approves a targeted acquisition of the exact WID vintage.
