# ADR 0001 · Modular monolith

## Status

Accepted for the Phase 0 baseline.

## Context

Three workstreams share deployment and data boundaries.

## Decision

Use a modular backend with a separately runnable worker when ingestion is added.

## Alternatives

Independent services for each integration would require more operational infrastructure.

## Consequences

Keep module boundaries explicit and avoid provider calls in request handlers.
