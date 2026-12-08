# ADR 0001 — Structured research monorepo

Status: accepted for foundation, 8 December 2026.

## Context

Medium-Blog contains hundreds of independent folders, environments and workflows. A repository per article would create a different maintenance problem.

## Decision

Use one research repository with a shared src-layout package and domain-grouped studies. Keep editorial manuscripts private in their existing repository and data infrastructure in the data platform. Scientific studies do not become independent repositories merely because they support different articles. An academic paper or independently distributed package may justify extraction after an explicit author decision.

## Consequences

Shared engineering standards and tests apply consistently. Preserve study-level identity and immutable evidence versions. Maintain historical Medium-Blog URLs, without migrating or deleting older research during this foundation.
