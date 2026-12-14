# Part 5: parametric and AFT models, and extrapolation, on Starlink reentries

## Question

How far can a parametric survival model fitted to the reentries seen so far be
trusted beyond its follow-up? Fitted to the first-generation (v1.0) Starlink
satellites as their history stood at the end of 2021, 2022, 2023 and 2024, what
did six standard families predict for the share reentered within five years of
launch, and what has happened since? What do accelerated failure time (AFT)
models say about later versions, and does their central assumption hold?

## Data

The Standard Satellite Catalog of GCAT, Jonathan C. McDowell's General Catalog
of Artificial Space Objects (planet4589.org/space/gcat, CC BY 4.0), release
1.8.9 with the data update of 13 December 2026. The registry dataset
`gcat-satcat-2026-12-14`, pinned in [inputs.json](inputs.json), stores both
files: `satcat.tsv` (catalog numbers below 70000) and `satcat100k.tsv`
(Space Force numbers from 100000, used for objects catalogued from mid-2026).

- Satellites: payloads named Starlink, launched from 24 May 2019 to 30 June
  2026 (12,338). The 712 launched later are left out, so that every satellite
  has at least five months of follow-up. None of them is in `satcat100k`.
- Version: from the pre-launch name and the bus. v0.9 (the first 60), v1.0
  (pre-launch names `Starlink V1.0-L…`), v1.5 here for the original bus launched
  under group names from September 2021 to July 2023, and GCAT's bus codes V2M,
  V2MD and V2MO for the later V2 Mini variants. 13 test satellites (`TSP`).
- Event: reentry, the end date of the phase with status R. Clock from launch.
  Satellites still in orbit are censored on 13 December 2026, the last full day
  before the catalogue's update stamp. 572 reentry dates carry GCAT's `?` for an
  uncertain time and are used as recorded, to the day.
- End code: byte 8 of GCAT's type string, which records a megaconstellation
  satellite's last status (R active lowering to reentry, M failed in orbit and
  decaying, F failed before reaching its operational orbit, L removed far from
  the constellation, O active in its operational orbit).

## Design

- **Fleet.** Kaplan-Meier share reentered by version and years since launch.
- **Backtest.** The 1,665 v1.0 satellites, launched from November 2019 to May
  2021, as their history was known at the end of each cutoff day (2021-12-31,
  2022-12-31, 2023-12-31, 2024-12-31): reentries after the cutoff count as
  still in orbit, censored at the cutoff. Six families fitted by maximum
  likelihood with right censoring: exponential, Weibull, Gompertz, log-normal,
  log-logistic and generalised gamma (Prentice's parametrisation). Each fit's
  share reentered by five years (1,826 days), six years and ten years, with a
  95% interval from 1,000 draws of the normal approximation to the estimates
  (seed 2026). Where that approximation fails (no usable covariance, or an
  interval that excludes the estimate), no interval is reported and the
  reason is recorded. The same fits on all follow-up to 13 December 2026.
- **Target.** Every v1.0 satellite has now been followed for more than five
  years (at least 2,027 days), so the share reentered within five years is
  observed directly, without censoring.
- **Hazard by age and by year.** Reentries per 1,000 satellite-years of v1.0 by
  half-year of age, against the hazards of the fits at the end of 2022, and by
  calendar year.
- **AFT.** v1.0, v1.5 and V2M together on all follow-up, with version as a
  covariate on the location of log time, for the Weibull, log-logistic,
  log-normal and generalised gamma: time ratios against v1.0 with Wald
  intervals. Checked against the ratios of the Kaplan-Meier times to 2%, 4%,
  6% and 8% reentered, and against the scale parameter fitted to each version
  alone (an AFT model assumes one ratio at every quantile and one scale).
- **Estimation.** Nelder-Mead from several starts, then Newton steps with a
  numerical gradient and Hessian, whose inverse gives the covariance.
  Incomplete gamma function by series and continued fraction. Standard
  library only.

## Results

`publication/results/results.json` holds every number, from the dataset at
registry commit `7198114` (main, merge of data pull request #450). Two runs give byte-identical
results.

- 12,338 Starlink satellites, 1,895 reentered by 13 December 2026: 1,609 after
  active lowering (R), 155 failed in orbit (M), 131 failed before reaching
  their operational orbit (F).
- v1.0: 1,665 satellites, 1,143 reentered. Share reentered by 1 to 6 years:
  3.7%, 8.5%, 11.0%, 25.4%, 44.3% (737 of 1,665) and 69.4%. None of the 522
  still in orbit is recorded as active in its operational orbit.
- Reentries per 1,000 satellite-years: 16.9 in the first half-year, 58.8 and
  57.0 in the second and third, falling to 22.8 at 2.5 to 3 years, then 98.0,
  251.0 and 333.0 from 3 to 4.5 years and 847.4 at 5.5 to 6.
- v1.0 reentries per 1,000 satellite-years by calendar year: 51.4 (2021), 44.6
  (2022), 37.1 (2023), 138.5 (2024), 463.2 (2025) and 456.0 (2026 to 13
  December).
- Backtest, share reentered within five years (observed 44.3%):
  - End 2021 (88 reentries, oldest 2.1 years): exponential 20.3%, Weibull
    42.3%, Gompertz 99.3% (lowest AIC), log-normal 23.5%, log-logistic 37.2%,
    generalised gamma 51.0%.
  - End 2022 (156 reentries, oldest 3.1 years): 19.9% to 26.8%. Lowest AIC
    log-logistic 23.6% (20.1% to 29.0%).
  - End 2023 (211 reentries): 18.6% to 22.0%. Lowest AIC Weibull 20.8% (18.4%
    to 24.2%) and log-logistic 20.3%.
  - End 2024 (402 reentries, oldest 5.1 years): 27.2% to 34.1%. Lowest AIC
    Gompertz 34.1% (31.3% to 37.3%). The Kaplan-Meier estimate at five years,
    from the 41 satellites already past that age, was 37.2%.
  - All follow-up: 43.6% (Gompertz, lowest AIC) to 51.3% in sample, and 76.3%
    to 100% at ten years.
- AFT time ratios against v1.0, v1.5: Weibull 1.89 (1.76 to 2.02), log-logistic
  1.88, log-normal 2.67, generalised gamma 1.86. V2M: 1.66, 1.63, 2.41 and
  1.69. Observed quantile ratios for v1.5: 2.01, 2.18, 1.86 and 1.60 at 2%, 4%,
  6% and 8%. For V2M: 0.91, 1.48, 1.57 and 1.46. Weibull scale fitted to each
  version alone: 0.38 (v1.0), 0.73 (v1.5), 0.98 (V2M).

## Files

- `analysis.py`: reads the pinned catalogue, writes `results.json`.
- `figures.py`: five figures from `results.json`, each for Medium (PNG) and
  print (PDF, 117 mm): reentered by version, hazard by age, extrapolation from
  the end of 2022, five-year share by cutoff, AFT time ratios.
- Tests: `tests/test_survival_parametric_starlink.py`, synthetic data only.

## Limitations

- The hazard of reentry is driven by the operator's decisions to lower and
  retire satellites and by the space environment, not by wear alone. The
  backtest shows what extrapolation does with such a hazard, not a physical
  model of satellite lifetimes.
- Versions differ in launch period, orbit and the solar conditions they met.
  The AFT time ratios compare versions as they were operated, not designs.
- GCAT is revised continuously. Dates and codes are those of the pinned
  snapshot.
