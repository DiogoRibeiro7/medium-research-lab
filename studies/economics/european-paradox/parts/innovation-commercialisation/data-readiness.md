# Part 2 — Initial data readiness

Registry metadata inspected on 14 December 2026. The records below are
existing source snapshots, not confirmed curated platform inputs. Do not
repeat acquisition for matching observations. Resolve archive catalogue
and Parquet identities separately before creating an input contract.

## Registry discovery

| Existing snapshot | Recorded scope | Potential reuse and limits |
| --- | --- | --- |
| [OECD MSTI innovation convergence](https://github.com/DiogoRibeiro7/data/blob/d0bfa5a2aa0d17a4ea651754dd020c4f9887cf69/datasets/oecd-msti-innovation-convergence-2026-12-07/metadata.yaml) | CZE, DEU, ESP, JPN, POL, PRT, USA; GERD and BERD as % GDP; 1995–2024; 420 observed cells; SDMX v1.3 | Reuse existing intensity observations after verifying definitions and archive lineage. China and complete EU-27 coverage are absent. |
| [WDI innovation convergence](https://github.com/DiogoRibeiro7/data/blob/d0bfa5a2aa0d17a4ea651754dd020c4f9887cf69/datasets/world-bank-wdi-innovation-convergence-2026-12-07/metadata.yaml) | Same seven economies and years; 811 observed of 840 cells, 29 explicit nulls; R&D expenditure, researchers, resident and nonresident patent applications; release 2026-11-11 | Reuse observations, source metadata and flags. No China or complete EU-27. Office-based patent statistics cannot establish internationally comparable invention by origin. |
| [Part 1 input contract](../comparative-performance/article-data.json) | Nine accepted tables across four catalogues, including GDP, population, employment and productivity measures | Candidate denominators and context only. Verify denominator concept, valuation, vintage and coverage for each Part 2 indicator. No new GDP acquisition merely to reuse existing data. |

The WDI innovation snapshot contains GB.XPD.RSDV.GD.ZS,
SP.POP.SCIE.RD.P6, IP.PAT.RESD and IP.PAT.NRES. OECD MSTI distinguishes
business-performed and total domestic R&D. The registry metadata and raw
checksums establish source identities; they do not certify curated
availability or a complete analytical sample.

The registry consumer listing and platform code searches did not identify
an innovation-specific consumer record at review time. This is a discovery
gap, not proof the archive lacks a compatible table. Consult the platform's
catalogue and retained read-back receipts before ordering any acquisition.

## Remaining gaps, ordered by priority

| Priority | Measurement | Candidate providers / discovery target |
| --- | --- | --- |
| 1 | GERD, BERD, R&D personnel and compatible nominal expenditure/GDP and population denominators, including China and fixed EU-27 | OECD MSTI, Eurostat R&D, UNESCO UIS, WDI; verify China/member coverage and exact dimensions, reuse overlapping snapshots |
| 2 | Cross-economy scientific production and field/year-normalised influence; international patent families or PCT applications by origin | OpenAlex or other open bibliometrics aggregates; WIPO IP statistics, OECD patent indicators; verify origin, count rule, access, licensing and release lag |
| 3 | Comparable manufacturing real growth and global shares; high-tech exports only as context | WDI national accounts and trade indicators, UNIDO or UN national accounts; discover existing snapshots first |
| 4 | Comparable realised commercialisation, innovation sales/adoption, licensing and financing | OECD/Eurostat innovation surveys, WDI or balance-of-payments IP receipts, open venture/firm datasets; check country coverage and definitions before inclusion |

These are candidate sources, not verified claims of current coverage,
redistribution rights or access. No paid dataset is required by this design.
If comparable realised commercialisation measures cannot be sourced
within the research constraints, mark that proposition unresolved.
Keep provider-specific evidence separate rather than manufacturing a
synthetic cross-country ranking.

## Acceptance gate

Record each candidate's source revision, exact original byte hash,
licence/attribution, geography, period, dimensions, units and missingness.
Discover accepted catalogue and Parquet identities and verify read-back
receipts; curate or acquire only the outstanding material gaps in the
shared data platform. Keep private caches and access material out of this
repository. Reconcile duplicate observations using source/vintage rules,
not averaging. Only then create a real article-data contract, followed
by analysis, replay and editorial handoff.

No raw source bytes, curated objects, placeholders for hashes, execution
results or manuscript have been added in this step.
