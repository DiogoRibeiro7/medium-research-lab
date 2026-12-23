# How much can changing the ranking explain?

The top 0.01% is a position in a distribution. Two estimates can assign
the same share of wealth to that position and put different adults in it.
The [annual comparison](README.md#exploring-the-gap-from-2012-to-2019)
contains group shares. It has no links between individuals' portfolios
under the two valuations.

Consider 10,000 equally weighted adults and 100 units of total wealth.
The following example is entirely synthetic. The other 9,998 adults
divide their total equally.

| Valuation | Adult A | Adult B | Other adults combined | Top share |
| --- | ---: | ---: | ---: | ---: |
| Initial | 10 | 8 | 82 | 10% |
| A stays first | 12 | 8 | 80 | 12% |
| B takes first place | 9 | 12 | 79 | 12% |

Both alternatives raise the top share by two percentage points. In the
last row the original leader loses one point. Selecting B instead of A at
the new prices adds three points. Observing only 10% and 12% leaves even
the direction of A's change unknown.

## A conditional lower bound on revaluation

For each year from 2012 through 2019, treat the DINA share $s$ and one
Realtime Inequality share $r$ as targets under two hypothetical valuations
of the **same** adults. This is a within-year comparison. Neither series
tracks those adults from 2012 to 2019.

Assume fixed population weights, exact selection of the top 0.01% by
wealth, fixed nonnegative asset quantities, positive prices and positive
individual wealth. Split any weight at the cutoff to keep the group's
population mass exact. Under the second valuation let $m$ and $M$ be the
smallest and largest multipliers applied to the prices of assets held.
For shares in percent write $O(x)=x/(100-x)$. Then

$$
\frac{M}{m} \geq \max\left(\frac{O(r)}{O(s)},\frac{O(s)}{O(r)}\right).
$$

For a fixed group, the odds of its share equal its wealth divided by
everyone else's. Each side is multiplied by a weighted average of asset
price multipliers between $m$ and $M$. The odds can therefore rise by at
most a factor of $M/m$.

When $r \ge s$, follow the **second** valuation's top group back to the
first valuation. It initially held at most $s$ because the original top
group maximised wealth at that population mass. Its odds must have
grown by at least $O(r)/O(s)$. When $r < s$, reverse the valuations.
Reciprocal price multipliers have the same maximum-to-minimum ratio.

The bound is attainable. Give the initial top group one asset and
everyone else a second asset. Multiply their prices by $r/s$ and
$(100-r)/(100-s)$ respectively. For shares above equal division the
same group can remain first, with equal balances within each group.
This construction requires no change in total wealth. The bound also
holds when the total changes.

For the [adjacent-year sensitivity check](wealth-methods.md#what-a-timing-shift-alone-could-do),
allow any starting share between the two adjacent DINA observations.
The closest feasible share to $r$ gives the smallest possible bound,
since the odds increase with the share. This varies an aggregate input.
The publisher's method works with records and components.

## Two explanations for the same change in the gap

Let $f_y$ be the original top group's share at the second valuation before
selecting the top group again. In percentage points,

$$
g_y = r_y-s_y = (f_y-s_y) + (r_y-f_y).
$$

The first term measures the change for the original group relative to
total wealth. The second measures the gain from selecting the highest
balances at the second valuation. That gain is nonnegative within each
year. Its change between years can have either sign.

[valuation_review.py](valuation_review.py) constructs two alternatives
for **every** year, separately for each annual convention.

- **Same leader.** Set $f_y=r_y$. The original group accounts for the
  entire change in the gap. This example attains the price bound.
- **Constant change for the original group.** Choose
  $a=\min_y g_y$ and set $f_y=s_y+a$. The ranking gain is $g_y-a$.
  Its change accounts for the entire change in the gap. Prices still
  move in this example. Changing the ranking is a consequence of those
  price movements.

Both alternatives start from the same balances in each year. A holds
$s_y$. Let $k=(100-r_y)/(100-s_y)$ be the multiplier on everyone else
in the first alternative. B starts halfway between the mean balance
of the other 9,999 adults and $\min(s_y,r_y/k)$. This keeps B below A
under both the initial valuation and proportional rescaling. In the
second alternative B takes first place when the ranking gain is
positive. Remaining wealth is spread equally over 9,998 adults.
Each adult can hold a separate asset with fixed quantity. The script
rejects infeasible balances and checks that both explanations reproduce
each annual gap and its endpoint change.

## Interpretation and verification

The two examples demonstrate that the aggregate shares cannot identify
the split. They are constructions, with no assigned probabilities.
Leverage, negative net wealth, transfers, different populations or
revised inputs can invalidate the price bound. The monthly mean need
not describe a single ranked portfolio. The [population checks](README.md#what-has-already-been-checked)
remain unresolved. Interpreting the bound as a realised return, an
estimate of turnover or evidence of error in either source would require
information beyond these shares.

Use the same [verified private input](README.md#reproducibility) and a
fresh output file outside Git checkouts.

```sh
python studies/economics/comparative-gilded-age/parts/us-wealth-concentration/valuation_review.py \
  --comparison-report ../private-research-data/annual-wealth-comparison.json \
  --output ../private-research-data/valuation-review.json
```

On 23 December 2026 the input and archive matched the reviewed hashes.
Two Python 3.12.16 runs produced identical private reports
(SHA-256 `353e295a81d4f92d0dcced22bb6340abdfd57b30cf08f9f9e6e2ceadc9f3de59`).
Independent decimal log-odds calculations reproduced all 48 bounds.
Expanding the synthetic profiles to 10,000 adults verified 48 pairs of
valuations, including the original leader's share and the newly ranked
share, within an absolute tolerance of 1e-12. The three earlier report
hashes also matched. Keep the report private under the existing
[publication rules](README.md#exit-criteria-and-publication-boundary).
