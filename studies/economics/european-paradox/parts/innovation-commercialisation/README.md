# Part 2 — Europe invents, America commercialises, China scales: myth or reality?

Status: prospective measurement design. No new input contracts, estimates,
rankings or causal findings are established by this document.

## Research question and scope

Test the familiar three-part assertion as separate empirical propositions,
not as a premise. Distinguish scientific discovery, invention, commercial
deployment and industrial scaling. Their units, time lags and geographic
attribution differ. The aim is to identify where the evidence supports or
contradicts the assertion and where it is insufficient to evaluate it.

Primary comparison: fixed EU-27 (2020 membership), United States and China;
Portugal separately. UK and Japan are contextual comparators. Use annual
data from 1995 where comparable, with 2000, 2007 and 2019 reference years
and the latest common observed year for each measure. Do not require an
artificially balanced panel across unrelated indicators. More recent
sources with shorter time series retain their own windows.

## Testable propositions

| Proposition | Primary evidence to seek | Limits and contrary evidence |
| --- | --- | --- |
| Europe leads scientific discovery | Fractionally attributed scientific publications and field/year-normalised citation impact; R&D personnel and intensity as inputs | High research expenditure alone cannot establish discovery leadership; results may differ by discipline |
| Europe leads invention | International patent families or PCT applications by inventor/applicant origin, with explicit counting rule; per capita and per comparable R&D input as descriptive sensitivities | Domestic office filings, patent quality, ownership and multinational attribution may change the result |
| America leads commercialisation | Comparable business R&D, innovation sales or adoption, and technology licensing/venture financing where definitions permit | Business-performed R&D and finance are inputs, not realised commercial success; cross-border IP receipts need not reflect local invention |
| China leads industrial scaling | Real manufacturing value added, global production shares and sector-specific output measures; contextual high-tech export shares | Gross exports include imported inputs and trade routing; output growth need not establish technology leadership |

A proposition is supported only in the explicitly measured sense, with
comparable units, origin rules, geography and coverage. Report absolute
levels and intensity measures separately. A contrary ranking or divergent
indicators must be retained. No composite innovation index, arbitrary
stage weights or unconditional winner will be constructed. If direct
commercialisation outcomes cannot be harmonised, the proposition remains
unresolved rather than being inferred from R&D or patents.

## Measurement and aggregation

- GERD and BERD are gross domestic and business-enterprise expenditure on
  R&D performed within an economy. BERD is not business-financed GERD.
  For EU intensity, prefer a compatible published fixed-membership aggregate;
  otherwise compute sum of expenditures divided by sum of GDP, or the
  equivalent GDP-weighted ratio only if underlying valuations and vintages
  match. Do not weight R&D/GDP using constant-PPP GDP as a substitute for
  the appropriate expenditure denominator.
- Aggregate additive patent or publication counts only under a common
  origin and fractional counting convention. Patent office residence is
  not a substitute for inventor residence; intra-EU multi-country families
  must not be double counted. Prefer internationally comparable families
  or PCT measures for cross-region comparisons, preserving their selection
  bias and publication lags.
- Report totals and per-million-population measures separately. Calculate
  R&D-to-patent or publication ratios only with comparable denominator
  definitions and explicit lag windows (0, 3 and 5 years as descriptive
  sensitivities); do not label them conversion probabilities or productivity
  effects. Missing, zero and non-positive denominators are distinct.
- For manufacturing growth use compatible real volume or constant-price
  measures within economies; global production shares require a common
  contemporaneous valuation. Do not sum national constant-local-currency
  levels. Gross high-tech exports are contextual, not domestic value added.
- Compare complete fixed-membership EU aggregates with the provider's
  published EU measure when compatible. Partial member coverage is
  reported as partial, never silently relabelled EU-27. Do not average
  national ratios or patent quality measures without defensible weights.
- Preserve source release, units, SDMX dimensions, patent definition,
  observed/null/absent distinction, flags, and reporting delays. Do not
  extrapolate, interpolate or silently combine incompatible sources.
- Examine common endpoints, alternative denominators, sector and field
  composition, Germany/France and Portugal separately where available,
  and 1995–2007, 2007–2019 and post-2019 windows as coverage permits.
  Descriptive leads/lags and cross-country associations cannot identify
  causal effects of regulation, taxation or industrial policy; those
  questions remain in later parts.

## Execution sequence and deliverables

1. Reuse accepted curated inputs discovered through the shared data
   platform, including compatible Part 1 denominators. Review
   [data readiness](data-readiness.md), verify archive identities and
   source definitions, and resolve only material data gaps upstream.
2. Pin exact catalogue/Parquet identities in an article data contract
   after verifying coverage, unit and licence compatibility. Establish
   a separate authorised offline resolution path. No direct source
   downloader or provider credentials in this study.
3. Implement a typed and tested analysis using the common research
   runner; include fixed-membership aggregation, missingness, duplicate
   checks, denominator validation and explicit geography/definition
   separation. Add a run spec only when the contract is grounded.
4. Execute and replay using the verified cache. Stage coverage and
   source/unit audits, annual indicator panels, common-year comparisons,
   sensitivity tables, and reviewed figures. Make each conclusion traceable
   to its indicator and report unavailable direct measures.
5. Write the standalone Medium manuscript after reviewing the evidence.
   Keep the editorial manuscript and later book outside this public
   research repository.

No empirical conclusion or complete run contract is implied by this
design. The next milestone is data readiness, not manuscript writing.
