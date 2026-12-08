# ADR 0002 — Data access and evidence boundaries

Status: accepted boundary; implementation pending, 8 December 2026.

## Decision

The canonical data registry defines source identity and provenance; the shared data platform owns ingestion, storage and verified access. New research consumes data through the versioned data-platform-access interface, or an explicitly documented compatible resolver while that migration is in progress. No duplicate acquisition layer or vendor connector belongs here.

Public-facing tests must be deterministic and credential-free. Actual hosted reads or writes are controlled by the private platform; no fallback to another data vintage or external provider is allowed without an explicit decision.

Small redistributable evidence and publication figures may be versioned. Large artifacts and caches stay outside Git; pin their verified content identity and retain enough metadata to reproduce them. Manifests must never contain credentials or private deployment information.

## Consequences

The platform integration and evidence schema must be tested before real research. The current foundation contains neither. The dependency direction is one-way: the data platform does not depend on Medium Research Lab.
