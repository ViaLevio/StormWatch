# ADR 0005 · GeoJSON, time and spatial storage

## Status

Accepted for the Phase 0 baseline.

## Context

The API must exchange portable geometry and support distance queries.

## Decision

Use WGS84 GeoJSON with longitude first. Specify EPSG:3857 for map tiles where used, UTC for serialized timestamps, and PostGIS geography for meter-based queries. Parse offset-aware ISO 8601 timestamps and serialize in UTC.

## Alternatives

Provider-specific CRS, local timestamps and planar degree distances were considered.

## Consequences

Point ordering is validated where coordinate ranges expose errors. Phase 0 hazard geometry supports Point, Polygon and MultiPolygon. Bounding boxes crossing the antimeridian may have west greater than east.
