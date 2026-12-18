# Tax legislation and narrative identification

Gate 03/08; planned PR 4/10. The historical data PR #65 passed CI and
was merged. This gate establishes source-based score and provision
records. It does not estimate counterfactual debt or macroeconomic
responses.

## Evidence files

- `legislative-scores-ota.csv`: transcription of 21 laws (84 annual
  entries) in rows 8-28 of Table 2, nominal dollars and percentages of
  forecast calendar-year GDP. The original source is Jerry Tempalski,
  US Treasury Office of Tax Analysis Working Paper 81, revised September
  2006, printed pages 16-17:
  https://home.treasury.gov/system/files/131/WP-81.pdf .
  The transcription uses the displayed numbers, not annual averages.
  Positive amounts increase revenue; negative amounts reduce it.
- `provision-ledger.csv`: selected provision groups, legal links,
  effective dates when sufficiently specific, policy timing,
  scenario relevance and predecessor dependencies. Dates or exact
  phase-outs not established are blank or qualified; do not infer them.
- `legislative-scores-jct.csv`: selected provision scores and reference
  aggregate totals, kept in original fiscal years and original units.
  The rows are not a complete tax-provision decomposition.

## Score vintages, units and interpretation

OTA uses the first post-enactment January budget where available,
internal Treasury estimates for many later laws, a second budget
for COBRA and midsession estimates for TIPRA. See WP81 pp. 5-7.
The reference-year column follows the named law/year convention
(with TIPRA in its actual 2006 enactment year). In particular,
COBRA 1985 and Highway Revenue Act 1982 have timing exceptions.
The printed year-after-enactment index is retained, not automatically
converted to a fiscal year. Review actual fiscal years against the
budget sources before using these observations. ERTA year 1 is FY1982;
its score contains only nine months of the individual rate reduction.
Do not use projected GDP ratios as if they were realized GDP ratios.
The post-window revenue path and enactment-year amounts are unknown.
No tail is extrapolated by this ledger.

JCT sources (as printed, sign convention negative = budget/revenue
loss):

| ID | Vintage | Exact source | Scope |
| --- | --- | --- | --- |
| jcx-54-10 | 2010-12-10 | https://www.jct.gov/publications/2010/jcx-54-10/ | Senate-scheduled bill; selected 2001-rate extensions, p. 1. Not the unemployment spending total. |
| jcx-1-13 | 2013-01-01 | https://www.jct.gov/publications/2013/jcx-1-13/ | Senate-passed ATRA, selected 10% bracket extension, p. 1. Not the whole bill. |
| jcx-67-17 | 2017-12-18 | https://www.jct.gov/publications/2017/jcx-67-17/ | Conference agreement, present-law baseline, FY2018-27, pp. 1, 3, 8. |
| jcx-35-25 | 2025-07-01 | https://www.jct.gov/publications/2025/jcx-35-25/ | Senate-passed Title VII, present-law baseline, FY2025-34, p. 7; outlay effects in footnotes. Not the current-policy estimate JCX-34-25. |

2017 and 2025 net totals are mixed budget-effect reference rows.
Some entries include refundable-credit outlays or other outlay
interactions. They cannot be treated as pure receipts, added to
their component rows, or combined with dynamic scores (which
contain GDP feedback or debt service). For a primary-balance
benchmark a mixed score may be used only in an explicitly
labelled, consistent alternative estimand. The final enacted
2025 law and the Senate score must be reconciled before use.
The JCT 2010 footnote [2] represents a small nonzero/rounded
effect; only the explicitly numeric FY2011-13 values are recorded.
Similarly the 2017 rate row ends at FY2026 where FY2027 is
reported as a small loss. Omitted entries are unknown here,
not zero. The displayed annual 2017 net scores sum to -1,453.9 billion USD
versus the published ten-year total of -1,456.0 billion; the displayed
2025 annual scores sum to -4,474,961 million USD versus the published
-4,474,972 million. Preserve both reported totals and the annual
values. The differences (2.1 billion and 11 million, respectively)
are flagged for source reconciliation, not forced into one fiscal year
or dismissed as rounding. Do not mix the printed window total with
the annual series.

## Scenario admissibility

S1 distinguishes ERTA from inflation indexing, TEFRA's dependent
offsets and unrelated Social Security/highway revenue increases.
The nearly revenue-neutral 1986 package is not a pure cut. Report
whole-law approximations separately from the preferred
provision-level intervention. Removing only ERTA and retaining
all dependent offsets is a different counterfactual from removing
the net package; neither is an identified statutory simulation.

S2 uses the 2001 and 2003 laws as incremental changes relative
to their original prior-law baselines. Track accelerated schedules
and temporary extensions in 2004/2006, 2010 and 2013. Do not
stack a permanent extrapolation of EGTRRA on the extension score.
The remaining JCT rows for 2001/2003 and ATRA/2010 and provision
attribution are not yet transcribed. ARRA credits and temporary
payroll cuts are not automatically Bush extensions.

S3 retains corporate base-broadening and international offsets in
the original package; 2020 CARES and 2022 IRA modify the actual
path. S4 is incremental to the 2017 sunset and phase-down path;
do not count the same extension in S3 and S4. Do not include
non-tax spending or borrowing-limit changes in a tax-only score.
S5 requires a common provision baseline; no summation of scenario
totals as a substitute. S6 requires an independently specified
replacement tax mix.

The ledger is a selected mapping, not exhaustive coverage of every
tax law from 1981-2026. Unclassified laws, unscored provisions,
interaction effects, unverified legal effective dates and unknown
post-window amounts must remain explicit gaps. Gate 04 may compute
conditional, score-window-only accounting benchmarks with source
vintages and explicit assumptions. It must not publish a complete
S1-S5 estimate when the relevant schedules are unresolved.

## Separate narrative tax-shock evidence

Romer and Romer (2010), AER 100(3), 763-801,
https://doi.org/10.1257/aer.100.3.763 . Author's data page:
https://eml.berkeley.edu/~dromer/ ; linked replication archive:
https://eml.berkeley.edu/~dromer/papers/DataSet.zip .
The published methodology distinguishes long-run-growth and
inherited-deficit motivations (candidate exogenous shocks)
from countercyclical and spending-driven changes (endogenous
for the output equation). Timing is the authors' coding of
implementation/legislative changes, not OTA's fiscal score index.
The article's native series and original macro vintages are needed
for replication before a current-vintage extension.

The archive link was located but bytes could not be retrieved
through the available source inspection tool. No file digest,
quarterly values, coverage endpoints or redistribution permission
are asserted. Do not replace missing shocks with zeros or use
the bill scores as instruments. Preserve the package separately
through the existing data registry/platform after verifying
license and exact file identities. AEA replication package:
https://pubs.aeaweb.org/doi/10.1257/aer.100.3.763 .
For separate corporate/personal shocks use Mertens and Ravn
(2013), https://doi.org/10.1257/aer.103.4.1212 , subject to
the same acquisition and identification checks. The M1 replication
gate is conditional on access to these actual data.

## Validation and remaining work

Synthetic tests check the source ledger keys, unit labels, score
windows, duplicate prevention, the ERTA anchor, 2017 and 2025
annual-sum discrepancies against the published totals and provision predecessor integrity.
They do not certify legal completeness, independent transcription
verification or causal identification. Original source documents
are linked with document IDs and table locators rather than
claimed as new canonical snapshots.

The remaining blockers are full legislative score coverage,
reconciliation of mixed budget/receipt effects, exact source
archive pins and the narrative replication package. Within the
ten-PR budget, the next gate can implement M0 against available
score windows and disclose unresolved scenarios. If complete
upstream acquisition requires extra PRs, obtain owner approval
before increasing the budget. No new infrastructure or provider
downloads are implemented here.

Update, 18 December 2026. See [M1 conditional responses](m1-responses.md)
for the independently cross-checked narrative Table 1 transcription and
current-vintage estimates. The original replication archive remains
unverified.
