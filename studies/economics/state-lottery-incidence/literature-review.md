# Evidence on distributional incidence

This is a technical evidence register, not an original household survey
estimate or an exhaustive systematic review. The independently reproduced
Census fiscal results identify the amount retained, not its distribution
by income. The following publications test related but distinct empirical
questions.

| Source | Population, design and outcome | Finding and interpretation |
|---|---|---|
| Lockwood, Allcott, Taubinsky and Sial (2025), *Review of Economic Studies*, 92(4), 2578–2623, [doi:10.1093/restud/rdae086](https://doi.org/10.1093/restud/rdae086), section 5.2 and figure 4 | Nationally weighted AmeriSpeak survey fielded in 2020, asking about 2019 spending, with 2021 reinterviews; cross-sectional income and spending association. | Monthly spending was modestly lower at higher household income; the cross-sectional elasticity reported for figure 4 is −0.111. More than 40% reported no spending, and the highest-spending tenth accounted for 56% of reported spending. These are survey outcomes, not a causal income elasticity or a 2024 estimate. Self-report totals were below contemporary administrative sales. |
| Same authors, abstract and sections 5–6 | Demand variation from lottery natural experiments, survey measurements of behavioural-bias proxies, and structural welfare analysis. | The authors' regression counterfactual predicts 43% less lottery expenditure in the absence of the measured biases. This is a model-dependent prediction, not a randomized treatment effect or a percentage of financially desperate players. Their welfare analysis also allows entertainment/anticipation benefits; aggregate welfare gains can coexist with harm among heavy spenders. |
| Kearney (2005), *Journal of Public Economics*, 89(11–12), 2269–2299, [doi:10.1016/j.jpubeco.2004.07.004](https://doi.org/10.1016/j.jpubeco.2004.07.004) | Historical US household expenditures and variation in the timing of state lottery introduction, including the 1982–1998 CE Interview panel. | The final published study estimates 2.4% lower non-gambling household expenditure on average after lottery introduction, 2.5% for the lowest income third and 3.1% for low-income households when instant games were offered. The analysis does not identify which particular households bought tickets; do not extend these historical estimates to today's households. |
| Price and Novak (1999), *National Tax Journal*, 52(4), 741–751, [doi:10.1086/NTJ41789427](https://doi.org/10.1086/NTJ41789427) | Texas ZIP-code aggregated sales of three lottery games, using Suits indices and regressions. | All three games were estimated to have regressive incidence; the degree differed by game. Geographic aggregation prevents inference that each buyer lived in the ZIP of sale or had that area's median income. |
| Oster (2004), *National Tax Journal*, 57(2.1), 179–187, [doi:10.17310/ntj.2004.2.02](https://doi.org/10.17310/ntj.2004.2.02) | Powerball sales and variation in advertised jackpot size. | Estimated regressivity declined for larger jackpots. This result is an important qualification: the incidence of one game need not describe every lottery design. Extrapolations beyond observed jackpots are not validated observations. |
| Capital News Service, University of Maryland (2014), [Maryland lottery investigation](https://www.cnsmaryland.org/gambling/lottery/lottery.html) | Journalistic analysis of Maryland calendar-2012 administrative sales by ZIP code, with ZIPs grouped by median household income into approximate equal-population fifths. | The lowest-income fifth accounted for 27% of sales and the highest fifth 12%. The ratio of their sales per area resident is approximately 27/12 = 2.25, because the groups have equal population. This is a calculation from published rounded aggregates, not new Maryland microdata. It measures **location of sales**, not buyer residence or household income. It neither proves nationwide ZIP targeting nor measures net losses. |

The full published Lockwood et al. paper and supplementary appendix are
[available from the author](https://benlockwood.com/papers/Lockwood_Allcott_Taubinsky_Sial_2024_RES_Lotteries.pdf).
Only reported empirical findings are cited. Their underlying survey files
were reviewed in the data registry and have a noncommercial restriction.
No respondent records or restricted lottery sales data are used or
redistributed here.

## What regressivity means

Let S be lottery expenditure, Y positive household income and L net
lottery loss (expenditure less winnings). Gross expenditure incidence at
income y can be expressed as E[S | Y=y]/y. If the spending curve is positive
and differentiable and its income elasticity is less than one, its income
share declines as income rises. Net incidence instead depends on
E[L | Y=y]/y; it cannot be identified from the spending curve alone if
payout profiles differ by income, game or time. Zero or negative income
requires separate handling. A ratio of income-group sums is not the same
estimand as a mean of individual ratios.

The household survey findings, historical consumption response and
area-level patterns are consistent with a regressive burden. They do
**not** establish that the government deliberately chose the poorest ZIP
codes to maximize losses, that every game is regressive, or that all
spending represents harm. To test targeting would require geocoded
retailer openings and closures, marketing exposure, game-level stakes,
local demographics and a credible identification strategy for the
placement/marketing process. To measure net fiscal redistribution would
also require the beneficiaries of the uses of proceeds.

## Failed original income-group acquisition

The registry's [BLS CE Interview record](https://github.com/DiogoRibeiro7/data/blob/6143daa9a8f0275870d5b94f1f69078a138e6e0c/external/bls-consumer-expenditure-interview-2024/README.md)
describes the attempted calendar-year 2024 weighted aggregation of UCC 620926.
[Hosted run 53273321112](https://github.com/DiogoRibeiro7/data/actions/runs/53273321112)
returned HTTP 403 before archive acquisition. No current income-group
estimates, replicate variance estimates or state/ZIP associations from
that survey have been produced. The item includes pari-mutuel losses
and is not restricted to state-administered lotteries. This evidence
limitation must accompany any article claims.
