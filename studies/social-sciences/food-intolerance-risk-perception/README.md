# Food intolerance, dietary avoidance and online risk perception

**Status:** published aggregate benchmark and targeted clinical evidence audit implemented; participant-level reproduction pending. No new empirical survey estimates yet.

## Objective

Investigate whether dietary avoidance and perceived food-related risk have evolved differently from measured clinical conditions, and assess the quality of public nutrition claims. Distinguish legitimate medical needs from unsupported universal recommendations. The study does not assume that avoidance is unjustified, that disease prevalence is constant, or that social media causes symptoms.

The primary deliverable is evidence for one essay. No new repository, provider-specific acquisition code, commercial data subscription, dedicated workflow or public manuscript is required.

## Definitions and scope

- Coeliac disease: an autoimmune condition; retain each study's exact case definition (serology, biopsy, or reported clinical diagnosis).
- Non-coeliac gluten/wheat sensitivity and wheat allergy: separate entities; do not infer them from gluten avoidance alone.
- Lactase non-persistence, lactose malabsorption, symptomatic lactose intolerance and milk allergy: distinct outcomes, not interchangeable prevalence measures.
- Dietary avoidance: reported behaviour, not a diagnosis and not necessarily unnecessary.
- Online attention: search interest or observed posts, not individual exposure, beliefs or disease prevalence.
- Misinformation: a specific factual claim contradicted by applicable evidence; separately classify unsupported, exaggerated, context-dependent, accurate and indeterminate claims. Do not infer intent to deceive.

## Research design

| Component | Population and window | Outcome and estimand | Design |
| --- | --- | --- | --- |
| A. Clinical and behavioural baseline | US population aged six or older, NHANES 2009–2014; extend only if compatible measures exist | Survey-weighted prevalence of the published coeliac disease definition and gluten-free diet without identified coeliac disease, in percentage points; differences by cycle | Reproduce published complex-survey estimates and uncertainty, then assess comparability |
| B. Evidence on lactose intolerance and other food reactions | Populations specified by eligible reviews and primary studies | Prevalence stratified by diagnostic definition, geography, age, dose and study period; distinguish symptomatic from physiological endpoints | Structured evidence review; no pooling across incompatible definitions |
| C. Online attention | US first, 2004–2026 or maximum verified common coverage; Portugal optional after feasibility review | Relative search interest in prespecified disease, avoidance and wellness terms | Descriptive time-series analysis with common query windows, anchor checks and sampling sensitivity |
| D. Online claims | Public nutrition-related posts in a fixed, documented sampling frame, if lawful and accessible | Fraction of sampled factual claims in each evidence category, with denominators and inter-rater agreement if independent coding is feasible | Claim-level content analysis; otherwise report existing published audits separately |
| E. Commercial context (optional) | Comparable public product data, market and observation window as available | Availability, price per standard unit, and matched product price differences | Descriptive matched-product comparison; no assumptions about seller intent |

Components A and B are the core. C is conditional on reproducible data access. D and E must not delay the essay if credible open data are unavailable. Do not purchase data or bypass access restrictions.

## Hypotheses and estimands

1. Test whether gluten-free dietary avoidance without identified coeliac disease changed across survey cycles, and report the change in identified coeliac disease prevalence independently. The difference is not an estimate of unnecessary avoidance.
2. Assess whether intolerance estimates depend materially on measurement and diagnostic definitions; report uncertainty and heterogeneity.
3. Examine whether relative online attention to avoidance and dietary risk changes over time. Do not compare separately normalized series as absolute search volumes.
4. Evaluate common claims against the evidence appropriate to each population, dose and outcome.

Consider increasing diagnosis and awareness, changes in testing, access to care, medical dietary guidance, symptom burden, demographics, dietary composition, product availability, pricing, marketing, secular trends and platform composition as alternative explanations. A lack of statistically significant change is not proof of equivalence or stable prevalence.

## Candidate sources and registered inputs

- Kim et al. (2016), *JAMA Internal Medicine*, DOI [10.1001/jamainternmed.2016.5254](https://doi.org/10.1001/jamainternmed.2016.5254): published NHANES benchmark, exact case definitions, prevalence and uncertainty. Use original [CDC NHANES documentation](https://wwwn.cdc.gov/nchs/nhanes/) to confirm data files, eligibility, weights and survey design.
- Gupta et al. (2019), *JAMA Network Open*, DOI [10.1001/jamanetworkopen.2018.5630](https://doi.org/10.1001/jamanetworkopen.2018.5630): cross-sectional contrast between self-reported food allergy and survey-based convincing symptoms. Neither is equivalent to laboratory-confirmed allergy.
- [Google Trends data methodology](https://support.google.com/trends/answer/4365533): normalized sampled relative search interest; record query text/topic, geography, time range, search property, extraction date, normalization and replicate exports if feasible. Search data are not social-media exposure.
- [NIDDK lactose intolerance](https://www.niddk.nih.gov/health-information/digestive-diseases/lactose-intolerance): clinical distinctions and guidance.
- Skodje et al. (2018), [PMID 29102613](https://pubmed.ncbi.nlm.nih.gov/29102613/): blinded gluten/fructan challenge, selected population; avoid generalizing to all patients.
- De Graaf et al. (2024), [PMID 38040019](https://pubmed.ncbi.nlm.nih.gov/38040019/): expectations and gluten-related symptoms; does not establish a social-media effect.
- [2025 retraction notice](https://pubmed.ncbi.nlm.nih.gov/39674208/) for the 2017 global lactose malabsorption meta-analysis: exclude the retracted estimate from quantitative evidence and record its status.
- [AAAAI food IgG testing guidance](https://www.aaaai.org/tools-for-the-public/conditions-library/allergies/igg-food-test): clinical claim evaluation.

Literature citations are candidate evidence, not dataset identifiers or verified input vintages. Review corrections, retractions, study design, eligibility, outcome definitions, uncertainty and applicability before extraction.

## Published NHANES benchmark

The [2016 research letter](https://doi.org/10.1001/jamainternmed.2016.5254) reports
overall estimates for three two-year cycles. The six estimates, original 95%
intervals, cycle sample counts and reported comparison P values are transcribed
into `config.json`. This small citation-backed configuration is not a mirrored
microdata dataset. The run specification uses `data_mode: none` because all inputs
are committed configuration values, not an external platform data contract.

Install the existing figures extra and run the shared evidence pipeline from a clean checkout:

```bash
poetry install --extras figures
poetry run medium-research run --spec studies/social-sciences/food-intolerance-risk-perception/run.json --destination ../food-intolerance-benchmark
```

The analysis computes first-to-last percentage-point and relative changes.
It preserves the original study's hypothesis-test results rather than
constructing new tests from marginal confidence intervals. The original paper
used survey weights and direct standardization. The published results alone
do not fully specify the standard population or all implementation details.

The nine raw files are registered at
[registry commit 50609c5](https://github.com/DiogoRibeiro7/data/tree/50609c5a9124e0906dabe060ded8e9096fbda7fa/external/nhanes-celiac-diet-2009-2014).
The private capture implementation was merged in
[data-platform-pipelines PR #23](https://github.com/DiogoRibeiro7/data-platform-pipelines/pull/23).
The attempted CDC binary retrieval from the analysis environment on 2026-12-14
failed; no source receipt or microdata result is available yet. An actual
capture and independent survey-design reproduction remain separate tasks.
Do not present the aggregate calculation as replication of the primary analysis.

## Scientific claim audit

The [claim audit](claim-audit.md) records clinical definitions, explicit claim
verdicts, quantitative source results, counterevidence, publication status and
limitations. It includes a published social-media content audit, not a new
sample of online posts. The review is targeted and narrative, not systematic;
it is sufficient for a bounded essay but not an exhaustive clinical review.

## Publication figures

The same run exports three paired figures under the study's output path:

| Figure ID | Evidence | Interpretation boundary |
| --- | --- | --- |
| `nhanes-prevalence` | Kim et al. (2016), national survey estimates and 95% CIs | No new microdata analysis or inference about the effect of social media. |
| `food-allergy-survey` | Gupta et al. (2019), self-report versus symptom-based allergy classification | Allergy is not intolerance; classifications are not clinical confirmation. |
| `influencer-content-audit` | Shine et al. (2026), 785 of 1,000 selected posts classified as misinformation | Study rubric and purposively selected accounts; no platform-wide inference. |

Each figure includes `medium.png`, `print.pdf` and `figure.json` with caption,
alt text and citation. The context aggregates are recorded in `config.json` and
correspond to S16 and S18 in the claim audit. They use distinct denominators and
are not combined or treated as equivalent outcomes. No global lactose prevalence
chart is included: the audit documents a retraction and the difference between
lactose malabsorption and symptomatic intolerance.

The run declares all eleven outputs and the shared evidence manifest fingerprints
them. The integration test executes and replays the full specification.
Keep captions and limitations with the figures when transferring them to the
private manuscript.

## Part: challenge evidence (`parts/challenge-evidence`)

Added on 18 December 2026 for the revised manuscript. It recomputes what the
published aggregates of the challenge trials, serology reviews, NHANES papers
and the content audit support, with its own configuration, run specification and
tests. The original benchmark above is unchanged.

| Question | Inputs | Calculation |
| --- | --- | --- |
| What separates 1.5% from 0.8% for coeliac disease? | Karimzadhagh et al. (2026) | Split of positives into confirmed, biopsied without confirming damage and never biopsied; prevalence under three assumptions on the unbiopsied |
| Can clinic accuracy be used for screening? | Sheppard et al. (2022) | Predicted share of positives against the observed 1.5%, implied specificity and predictive value |
| What did the avoidance trend include? | Choung et al. (2017), Kim et al. (2016) | Raw counts against weighted estimates; the largest share of the rise that undiagnosed coeliac disease could explain |
| Do blinded challenges separate gluten from noise? | Skodje et al. (2018), Di Sabatino et al. (2015) | Exact test of highest-score counts against an equal split; expected count above a two-SD threshold under normal noise |
| Expectation or gluten? | de Graaf et al. (2024) | Main effects and interaction from the four arm means and intervals |
| What do the audit margins force? | Shine et al. (2026) | Bounds on misinformation by qualification; interval width under clustering |
| What does an ineffective diet look like? | None, assumed values | Regression to the mean, posting selection, blinded pairs, multiple markers |

```bash
poetry run medium-research run --spec studies/social-sciences/food-intolerance-risk-perception/parts/challenge-evidence/run.json --destination ../challenge-evidence-run
```

Limits: no participant data. The coeliac proportions are pooled over different
sets of studies, so their product (0.66%) does not equal the pooled 0.8%. The
factorial effects come from rounded means and intervals, and the trial has an
indexed correction whose text was not read. The wider audit intervals apply only
when generalising to similar accounts, not to the 100 accounts sampled. The audit bounds use published
margins only. Results and figures from the run are in
`parts/challenge-evidence/publication`.

## Analysis and limitations

For A, confirm the complex survey design, cycle-specific variables, appropriate weights, inclusion criteria and handling of missing observations against source documentation. Reproduce published figures using design-based estimation and confidence intervals. Compare absolute percentage-point changes and relative changes with explicit denominators. Do not combine incompatible populations, and do not treat survey weights as ordinary frequency weights.

For B, define inclusion and exclusion rules before extraction; record diagnostic criteria, dose, geography, age, sample size, uncertainty, bias and conflicts of interest. Avoid comparing different clinical endpoints as if they were the same event.

For C, use a small prespecified set of terms and negative/comparison controls where justified. Check trends, seasonal structure, normalization and sampling sensitivity. Cross-correlation and structural breaks are descriptive; they cannot identify social-media causation. Avoid treating low-volume zeros as literal absence of searches.

For D, preserve a clear sampling denominator, claim-level coding rules, evidence links and uncertainty. Do not present convenience samples or engagement-ranked samples as representative of all social-media content. Use publicly shareable aggregate outputs, respect platform terms and avoid unnecessary personal data.

For E, match package sizes and relevant product characteristics, account for promotions and retailer/location/time, and report selection limitations. Product availability or a price premium does not establish deceptive marketing.

## Reproducibility and next steps

1. Search the shared data registry and data platform for existing compatible inputs. Verify original source coverage, licences, schema and provenance; register genuine gaps upstream.
2. Lock the feasible input vintages and extraction specifications before writing analysis.
3. Implement a small deterministic analysis with typed code and synthetic tests; use the shared study runner and evidence contracts. Do not add a separate workflow or direct provider downloads to this repository.
4. Verify the survey reproduction, review candidate literature and produce publication-ready figures, uncertainty and limitations. Add online or commercial analysis only when access and measurement are sound.
5. Hand off verified evidence to the private editorial repository. Keep the public companion free of manuscript text and unapproved raw data.

## Completion criteria

A reproducible survey benchmark (or an explicit documented data-access/measurement limitation), an evidence table distinguishing clinical conditions from dietary behaviours, and a reviewed set of claims suitable for a single essay. Report contradictory evidence and unsuccessful analyses. No claim that social media caused the rise in food intolerance or dietary avoidance is permitted without a credible identification design.

