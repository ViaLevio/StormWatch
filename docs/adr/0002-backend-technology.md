# ADR 0002 · Python backend and dependency management

## Status

Accepted for the Phase 0 baseline.

## Context

Weather analysis needs a Python ecosystem and typed interfaces.

## Decision

Use Python 3.12, FastAPI, Pydantic v2 and uv with a committed lockfile.

## Alternatives

A JavaScript backend or independently maintained pip requirements were considered.

## Consequences

Regenerate and review the lockfile when dependencies change.
