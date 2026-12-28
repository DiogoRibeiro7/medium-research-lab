# How the two sources estimate wealth at the top

The [2012–2019 comparison](README.md#exploring-the-gap-from-2012-to-2019)
raises two questions. How do the methods differ? Could mixing adjacent
years of published annual shares alone account for the difference in
changes? The second question can be tested using the existing private
comparison. Identifying the effect of each production step would require
more detail than the exported shares contain.

## What the sources measure

The [February 2022 DINA release](https://gabriel-zucman.eu/usdina/)
provides annual distributional tables. Our [workbook review](historical-benchmark-review.md#private-inspection-completed-14-december-2026)
selects the top 0.01% ranked by wealth among equal-split adults aged 20
and over. The [codebook, sections 2 and 4](https://gabriel-zucman.eu/files/PSZCodebook.pdf#page=2)
defines net personal wealth using equity, fixed-income claims, housing,
business assets, pension wealth and debts.

The [February update, section 1.1](https://gabriel-zucman.eu/files/PSZUpdates.pdf#page=1)
uses the 2021 Q3 Financial Accounts release. The authors match the
aggregate wealth of the 400 wealthiest tax units to the annual Forbes
400. They removed the earlier extra adjustment for billionaires outside
that list. **The 400 tax units and the top 0.01% of adults are different
groups.** Matching the first leaves the holdings and ranks of many
members of the second undetermined.

The [Realtime Inequality paper, appendix B](https://eml.berkeley.edu/~saez/BSZ2022-rev1.pdf#page=52)
also describes a Forbes adjustment. It starts with DINA microfiles,
updates asset and liability totals using the Financial Accounts and
uses price indices to estimate housing and equity values between
quarters. Relative price changes can move a concentrated portfolio
differently from national wealth. A common origin limits how much
agreement between the estimates can tell us.

## What the newer replication code adds

The [publisher's methodology page](https://realtimeinequality.org/methodology/)
links to [this implementation](https://github.com/leonmouillet/real-time-inequality/tree/977f2192adf28f5bd75c3e507b8705b664bbf54f).
We inspected the 29 October 2026 commit. Its [settings](https://github.com/leonmouillet/real-time-inequality/blob/977f2192adf28f5bd75c3e507b8705b664bbf54f/programs/00-setup.do#L33-L47)
allow DINA inputs through 2024 and end the run in June 2026. The paper
describes February 2022 microfiles. The archived November release covers
September 2026. The [registry review](https://github.com/DiogoRibeiro7/data/pull/473)
documents the schema match. The exact build, historical input revisions
and settings behind the archived observations remain unverified.

| Step | Evidence in the pinned implementation | Why it matters for 2012–2019 |
| --- | --- | --- |
| Construct a monthly population | [Normalise components](https://github.com/leonmouillet/real-time-inequality/blob/977f2192adf28f5bd75c3e507b8705b664bbf54f/programs/02-prepare-dina.do#L235-L262) and [combine records](https://github.com/leonmouillet/real-time-inequality/blob/977f2192adf28f5bd75c3e507b8705b664bbf54f/programs/03-build-monthly-microfiles.do#L58-L90) from the current and preceding years. | The month factors apply to record weights before further adjustments. Applying them to the published shares is a simpler hypothesis we can test. |
| Update balance sheets | [Rescale each component and rebuild net wealth](https://github.com/leonmouillet/real-time-inequality/blob/977f2192adf28f5bd75c3e507b8705b664bbf54f/programs/03-build-monthly-microfiles.do#L823-L867). | Shares can move because the value of one asset class changes relative to others. |
| Estimate monthly Forbes wealth | [Construct public and private holdings](https://github.com/leonmouillet/real-time-inequality/blob/977f2192adf28f5bd75c3e507b8705b664bbf54f/programs/03-build-monthly-forbes.do#L379-L396) and [select the production series](https://github.com/leonmouillet/real-time-inequality/blob/977f2192adf28f5bd75c3e507b8705b664bbf54f/programs/03-build-monthly-forbes.do#L456-L475). | For years before 2020, the code interpolates private holdings and uses individual stock prices or a broad market index for public holdings. It selects the monthly top 400. |
| Adjust and rank | [Scale the two groups](https://github.com/leonmouillet/real-time-inequality/blob/977f2192adf28f5bd75c3e507b8705b664bbf54f/programs/03-tabulate-wealth.do#L69-L87) and [rank by adjusted wealth](https://github.com/leonmouillet/real-time-inequality/blob/977f2192adf28f5bd75c3e507b8705b664bbf54f/programs/03-tabulate-wealth.do#L118-L135). | For the adult population the adjustment reallocates wealth between the flagged top 400 and everyone else while preserving the total. Group membership can change. |
| Publish the top 0.01% | [Combine wealth bands](https://github.com/leonmouillet/real-time-inequality/blob/977f2192adf28f5bd75c3e507b8705b664bbf54f/programs/03-build-online-database.do#L42-L104) before [averaging group populations across concepts](https://github.com/leonmouillet/real-time-inequality/blob/977f2192adf28f5bd75c3e507b8705b664bbf54f/programs/03-build-online-database.do#L310-L348). | The numerator is already a wealth aggregate. A shared population count cannot independently validate who was ranked in that group. |

The later code for the top 0.0001% and 0.00001% constructs narrower
series. It does not construct the top 0.01% by summing those two
overlapping groups. Retain the labelled aggregate share and the failed
population checks. The registry evidence concerns how the count can be
formed. It does not establish a bias in the wealth share.

## What a timing shift alone could do

Let $D_y$ be the published annual DINA share in percent. Consider every
weighted average of the preceding and current annual shares,

$$
B_y = (1-w_y) D_{y-1} + w_y D_y, \qquad 0 \le w_y \le 1.
$$

Allow a different weight in each year. As a reference, applying the
record-weight factors $m/12$ directly to shares for months $m=1,\ldots,12$
gives an annual mean of $(11 D_{y-1} + 13 D_y)/24$. This reference
ignores changes in the underlying portfolios, population weights and
ranks.

Write $L_y$ and $U_y$ for the smaller and larger of the two annual
shares. The full range of possible changes between 2012 and 2019 is

$$
[L_{2019} - U_{2012},\ U_{2019} - L_{2012}].
$$

The upper limit pairs the highest feasible end share with the lowest
feasible start share. An observed change beyond either limit rules out
this whole family of annual-share mixtures as a complete explanation.
A change inside the interval can still mask errors at both endpoints.
Check levels separately for all 43 adjacent pairs ending in 1977–2019.
The first common observation in 1976 has no preceding common year.

[timing_review.py](timing_review.py) measures signed distance from each
closed interval in percentage points, returning zero inside, a negative
value below and a positive value above. It repeats the checks for all
three annual conventions. The range is algebraic. It supplies neither
sampling uncertainty nor a bound on the full microdata method.

## Reproduce the private test

Use the [verified comparison](README.md#reproducibility) outside all Git
checkouts. Supply a fresh output path.

```sh
python studies/economics/comparative-gilded-age/parts/us-wealth-concentration/timing_review.py \
  --comparison-report ../private-research-data/annual-wealth-comparison.json \
  --output ../private-research-data/timing-review.json
```

On 21 December 2026 the input matched the original archive and report
digests. Two Python 3.12.16 runs produced identical private reports
(SHA-256 `14d5794e0dd95b3b99077f8e5f5c6798d4de542cfc85e7f76733d8c5e13f27dc`).
An independent decimal calculation enumerated all four endpoint
combinations and all twelve month weights. It reproduced the reference
change, three convention checks and 129 level checks within 1e-12
percentage points. The earlier descriptive and divergence reports also
reproduced their recorded hashes.

## What would identify the source of the difference

The [valuation and ranking test](valuation-and-ranking.md) shows how
two valuations of the same initial portfolios can produce the same top
share with different people in the top group.

A matched build would need to retain the wealth totals and weights before
and after each adjustment. Compare the same adults first with fixed ranks,
then rank again to isolate changes in membership. The tabulation saves
`hweal_raw` before the final Forbes adjustment but groups it by **adjusted**
rank. Reading that column alone would miss the effect of re-ranking.
A separate comparison of annual input vintages would require the exact
historical DINA files used for the build. Until those links are established,
keep causal attribution, a series splice and public release of these
estimates outside the scope of this analysis.
