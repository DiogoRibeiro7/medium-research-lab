# Britain: wages and industrial prosperity

## Part 3 — research protocol, 28 December 2026

**Working title:** Britain's Industrial Prosperity: Did Workers Share in the Gains?

Part 1 established that GDP per capita and wealth concentration could rise
together. Part 2 examined the US upper tail. This part asks a distinct
question: did the wage rates recorded for comparable British occupations
and places rise together, or did the gains differ systematically?

The primary estimand is the change in recorded occupational wage rates,
not household incomes, annual earnings, or a national labour share.
Real purchasing power is a secondary question conditional on a compatible
price index. The analysis is descriptive, not a causal estimate of
industrialisation.

## Source and acquisition gate

The UK Data Service's [study 4564](https://doi.org/10.5255/UKDA-SN-4564-1),
Gilbert and Southall (2022), reports 26,953 rows, 87 towns, 24 occupations
and coverage of 1845–1906. Its [catalogue](https://datacatalogue.ukdataservice.ac.uk/studies/study/4564?id=4564)
and [conditions](https://doc.ukdataservice.ac.uk/doc/4564/read4564.htm)
declare CC BY-SA 4.0 and open access. Its
[table documentation](https://doc.ukdataservice.ac.uk/doc/4564/mrdoc/pdf/wages.pdf)
describes the fields YEAR, TOWN, OCCUP, WEEKLY_W, HOURLY_W and TEXT_W.

The original transcription emphasizes artisan trades and is not a
probability sample of British workers. The source converts shillings
and pence to old pence and assigns the converted rate to an hourly or
weekly field using a threshold of 100 pence. For multiple quoted rates
it usually uses the first, which often is the lowest. Preserve the
original text and the two separate units; never treat the resulting
values as a single comparable wage column.

The [registry proposal](https://github.com/DiogoRibeiro7/data/issues/486)
is the authoritative acquisition gate. Reuse an existing verified
snapshot if one is found. Otherwise inspect the publisher archive,
document file-level rights, hash and preserve the original bytes and
register the curated data through the shared data platform. Adapted
data must retain the appropriate share-alike licence. The study has
not downloaded or validated the original archive. Catalogue counts
are not verified sample sizes. No private records or dataset bytes
belong in this protocol.

## Fixed analysis before data inspection

1. Produce a coverage audit by year, town, occupation and rate unit.
   Compare documented counts with parsed rows. Validate the candidate
   (town, occupation, year) key rather than assuming it is unique.
   Report missing, nonpositive and conflicting rates separately.
   Preserve multiple-rate flags and identify records with both units
   or neither. Do not select among conflicting duplicates silently.
2. Within each town–occupation–unit combination, match observed
   positive endpoint rates. Primary period: 1870–1900. Historical
   context: 1850–1870. Sensitivity: 1870–1906 and 1880–1900.
   Exact endpoints only; missing endpoints remain missing. Report
   the eligible and matched counts by town and occupation, and the
   attrition rate relative to the union of endpoint keys. If there
   is insufficient support, explicitly report that result rather
   than changing the primary interval after seeing the estimates.
3. Compute the matched log change ln(w_end / w_start), its annualized
   equivalent exp(log_change / elapsed_years) - 1, and its cumulative
   percentage equivalent 100 * expm1(log_change). Summarize the
   median and interquartile range, fraction increasing and fraction
   decreasing. These are unweighted summaries of observed cells,
   not estimates for workers. Report hourly and weekly separately.
4. Quantify composition sensitivity by comparing the unweighted
   matched-cell median log change with medians of town-specific and
   occupation-specific matched-cell medians. Compute the difference
   of endpoint medians on the unmatched sample as a diagnostic only.
   Report support for each statistic. No worker weights are available
   from the wage table; do not describe these as worker-weighted.
5. For a within-town occupational contrast, compare bricklayers
   (brick) with bricklayers' labourers (brlab) in the same year and
   rate unit, retaining only towns observed for both occupations at
   both endpoints. Define the log premium as ln(w_brick/w_brlab)
   and the change as end minus start. The equivalent percentage
   change in the ratio is 100 * expm1(change). Provide results by
   town and an unweighted median. Do not choose a different pair
   solely because its results are larger. A national deflator
   cancels from each same-year ratio, but local living costs and
   hours worked do not necessarily cancel from actual earnings.
6. Re-run the primary analysis excluding multi-rate source entries
   and observations flagged by a source-text/unit consistency audit.
   Report how much support changes, even when the estimate is similar.
   If a parsed unit is ambiguous, do not manufacture a corrected
   rate without documented evidence.

### Real-wage and GDP context

Reuse the pinned Maddison 2023 GDP-per-capita and Alfani–Schifano
top-decile inputs from the [Part 1 release](https://github.com/DiogoRibeiro7/medium-research-lab/releases/tag/comparative-gilded-age-growth-wealth-v1)
when relevant. Obtain actual annual GDP estimates at the matched wage
endpoints, retaining original source citations and acknowledging the
possible difference between British towns and national territories.
Do not infer a 1906 wealth share from 1900 and 1910 by interpolation.

The [Bank of England millennium dataset](https://www.bankofengland.co.uk/statistics/research-datasets)
is a candidate for historical consumer prices. Its exact source sheet,
territorial definitions, price basis, version, rights and bytes have
not yet been verified. A national historical price index is a common
deflator, not a town-specific cost-of-living measure. Do not use a
third-party repackaging as a substitute for source review. With a
verified compatible price index P, real log change is nominal log
change minus ln(P_end/P_start). Compare real and nominal outcomes;
otherwise omit real-wage results and narrow the manuscript accordingly.
Do not compare wage rates directly with GDP per capita as though the
difference measured labour's share of output.

## Evidence and delivery

The next implementation is contingent on verified canonical inputs.
Keep a single research part in this existing study, use the standard
platform runner, and preserve the Part 1 release. Required evidence:
coverage and quality table, matched change table, occupational premium
table, sensitivity table and a small set of original figures with
observed support. A figure comparing wage changes with national GDP
growth is conditional on matching units, dates and price definitions.
Every output needs a reproducible manifest and independent arithmetic
checks. The manuscript remains in the private editorial repository
and is not started until evidence has been reviewed.

No acquisition, computation, empirical result, figure, publication
approval, or new release is asserted by this protocol.
