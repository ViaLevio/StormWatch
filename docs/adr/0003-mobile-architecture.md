# ADR 0003 · Native mobile application

## Status

Accepted for the Phase 0 baseline.

## Context

iOS is the first release and needs native location and map controls.

## Decision

Use SwiftUI, Core Location and MapLibre Native, with an iOS 17 minimum.

## Alternatives

A cross-platform application or MapKit-only overlays were considered.

## Consequences

Agent 2 adds map dependencies and verifies fixtures with typed Swift models.
