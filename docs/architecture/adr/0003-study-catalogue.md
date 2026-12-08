# ADR 0003 — Study identity and catalogue

Status: accepted for foundation, 8 December 2026.

## Decision

A study has a globally unique lowercase slug and lives in studies/<domain>/<id>/. Its study.json is the authoritative metadata. JSON is selected for the initial contract because it has an unambiguous schema and is readable by multiple runtimes. The packaged Draft 2020-12 schema defines v1. The catalogue is deterministic and generated; do not hand-edit a duplicate index.

A research programme may support multiple essays. Parts, input contracts, execution configuration and evidence schemas will be introduced when implemented rather than represented as unvalidated placeholders.

## Consequences

The CLI can discover and validate metadata without imports from individual studies or cloud access. Missing manifests, duplicate IDs and path/identity mismatches are errors.
