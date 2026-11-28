# ADR 0004 · Typed weather provider interfaces

## Status

Accepted for the Phase 0 baseline.

## Context

Providers differ in availability, formats and temporal semantics.

## Decision

Use asynchronous protocols and typed normalized responses with provider-specific error subclasses.

## Alternatives

Direct provider calls from HTTP handlers were considered.

## Consequences

Keep normal tests offline and use opt-in feasibility probes for live behavior.
