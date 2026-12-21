# Survival analysis for data scientists

Status: active. Parts 1 to 11 have runs on pinned registry inputs.

## Programme

A new series, one survival-analysis method per part, each on public data and
written as a Medium article before it becomes a chapter of the author's book
*Survival Analysis for Data Scientists* (decided 11 December 2026). The book
also takes six existing articles whose companions stay where they are
(Medium-Blog): Kaplan-Meier with few events (frontier AI records),
piecewise-constant hazards and restricted means from published tables (new
hires), rates over exposure (franchise relocations), competing risks (market
pioneers), and two parts on mixture cure models. This study holds only the new
parts. As in the energy-chain series, each part states its question and lets
the data answer it, without a thesis.

| Part | Method | Data | Status |
| --- | --- | --- | --- |
| 1 | Right censoring, Kaplan-Meier, churn labels | Online Retail II (UCI) | Merged |
| 2 | Left truncation and delayed entry | FDIC BankFind institutions and failures | Merged |
| 3 | Cox model and proportional hazards | Backblaze drive statistics (per-drive reduction) | Merged |
| 4 | Time-varying covariates and immortal time | Stack Exchange data dump, Cross Validated (aggregate risk sets) | Merged |
| 5 | Parametric and AFT models, extrapolation | GCAT satellite catalogue, Starlink reentries | Merged |
| 6 | Recurrent events | NHTSA recalls flat file | Merged |
| 7 | Multi-state models | CPS basic monthly files (linked flow counts), Eurostat lfsi_long_q | Merged |
| 8 | Frailty | Eurostat business demography (all and employer enterprises), US BDS firm age tables | Merged |
| 9 | Survival machine learning | Backblaze SMART landmarks (1 January 2024 and 2025) with drive lifetimes | Merged |
| 10 | Evaluating survival predictions | Backblaze SMART landmarks with drive lifetimes, the Part 9 models | Merged |
| 11 | Hazard ratios and causal effects | NHANES 1999-2018 with linked mortality, smoking status | First run |

Each part records its design in its own README before results are reported,
reads pinned registry files whose SHA-256 it checks before reading, and draws
its figures twice from the same results, for Medium and for print. The figures
are drawn with UltraPlot in the lab's house style (see
[publication figures](../../../docs/architecture/publication-figures.md)). The
figures of Parts 1 to 11 were redrawn that way from their committed results on
21 December 2026, with the same values, sizes and colours as before.

- [Part 1, right censoring and churn labels](parts/censoring-churn/README.md)
- [Part 2, left truncation and delayed entry on bank ages](parts/left-truncation-banks/README.md)
- [Part 3, the Cox model and proportional hazards on 12 TB drives](parts/cox-proportional-hazards-drives/README.md)
- [Part 4, a time-varying covariate and immortal-time bias on Cross Validated](parts/time-varying-immortal-time/README.md)
- [Part 5, parametric and AFT models and extrapolation on Starlink reentries](parts/parametric-aft-starlink/README.md)
- [Part 6, recurrent events on repeated vehicle recalls](parts/recurrent-recalls/README.md)
- [Part 7, multi-state models of moves between work, unemployment and inactivity](parts/multi-state-labour-flows/README.md)
- [Part 8, frailty models on the survival of young firms in the EU and the US](parts/frailty-business-demography/README.md)
- [Part 9, survival machine learning on Backblaze SMART landmarks](parts/survival-ml-smart-landmarks/README.md)
- [Part 10, evaluating the survival curves of the Part 9 models](parts/survival-evaluation-smart-landmarks/README.md)
- [Part 11, hazard ratios against causal contrasts for smoking in NHANES](parts/hazard-ratio-causal-nhanes/README.md)
