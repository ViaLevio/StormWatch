# StormWatch — Agent 3: Weather Data & Intelligence Implementation Plan

**Role:** Meteorological Data / Geospatial Engineer (AI coding agent)\
**Branch:** `feature/weather-intelligence`\
**Owned files:** `backend/src/stormwatch/providers/`, `backend/src/stormwatch/ingestion/`, `backend/src/stormwatch/normalization/`, `backend/src/stormwatch/intelligence/`, `backend/src/stormwatch/geo/`, `docs/providers/`, tests for these modules\
**Technology:** Python 3.12+, HTTPX, Pydantic v2 shared contracts, Rasterio/GDAL where justified, Shapely/pyproj, pytest\
**Goal:** Build independently testable weather provider adapters, satellite/radar map layer support and a deterministic geospatial hazard evaluation engine for Agent 1's backend and Agent 2's map UI.

## 0. Operating contract — read first

1. Read Phase 0 provider feasibility documents, licensing matrix, `AGENTS.md`, architecture ADRs, `contracts/openapi.yaml`, typed domain models and Agent 1's adapter protocols.
2. Do not reimplement, replace or modify shared API routes, Pydantic domain schema, database migrations or iOS source. Request required changes from Agent 1 via a small, concrete contract proposal.
3. Preserve provider-specific fields inside adapters; return only normalized shared models through public interfaces.
4. Never invent source data, API capability, geospatial alignment, real-time status, arrival ETA, confidence or licensing permission.
5. Data providers may be unavailable or require credentials. Live tests are opt-in, explicit and rate-limit-safe; all normal CI tests use sanitized fixture responses.
6. Record original data provenance and times: observation, publication/issuance, forecast model run, validity and retrieval. Distinguish observed radar/satellite imagery from forecasts.
7. Weather provider access must occur server-side. Satellite/radar tile delivery must adhere to approved license and attribution conditions.
8. No work on advanced machine-learning weather nowcasting in MVP; keep future interfaces extensible.

## 1. External provider scope and gates

| Provider | Responsibility | MVP gate |
|---|---|---|
| EUMETSAT | Genuine georeferenced satellite imagery over Bulgaria/Europe | Product selection, auth, coverage, timestamps, image/map format, license verified |
| Open-Meteo | Forecast precipitation, wind, snow, visibility and fog conditions | Supported variables/units, availability and usage terms verified |
| MeteoAlarm | Official European hazards | Warning geometry, severity, update semantics, license/attribution verified |
| Radar provider (RainViewer candidate) | Observed precipitation frames | Time/coverage/tiles/licensing validated; do **not** assume free future nowcasting |

A blocked provider must produce an explicit feasibility status and fallback behavior. Do not label an unverified provider APPROVED.

## 2. Dependencies from Agent 1 and handoff to Agent 2

- Implement Agent 1-defined `ForecastProvider`, `SatelliteProvider`, `RadarProvider`, `WarningProvider` protocols without changing their signatures unilaterally.
- Return common `WeatherHazard`, `WeatherLayer`, `SourceMetadata` and forecast/warning types from the contract layer.
- Provide mock map tile fixtures and canonical layer descriptors for Agent 2 at the first available milestone.
- Supply typed service factories or dependency injection registrations for Agent 1 to compose into the backend.
- If coordinate representation, frame timestamps, layer URLs or risk fields are inadequate, open a precise contract-change issue with example JSON and tests before editing shared contracts.

## 3. Work packages and implementation steps

### C1 — Confirm feasibility with actual provider evidence (SW-003, SW-004)

1. Read and update Phase 0's EUMETSAT validation report and provider licensing matrix; check current official docs before productionizing integrations.
2. EUMETSAT: verify selected Meteosat product ID, authentication flow (including API version changes), region, projected CRS, actual frame timestamp, spatial resolution, renderable access and commercial redistribution/storage terms.
3. Open-Meteo: verify supported hourly variables `precipitation`, `precipitation_probability`, `wind_gusts_10m`, `visibility`, `relative_humidity_2m`, `dew_point_2m`, `cloud_cover_low`, `weather_code`, plus documented model/source metadata and usage limits.
4. MeteoAlarm: verify current official OGC EDR/CAP/GeoJSON access, original severity, official warning identifier, geographic geometry, update/expiry lifecycle and attribution.
5. Radar: inspect available historical frames, geographic coverage and tile access; determine whether any no-cost commercial use is actually permitted. Evaluate alternatives if necessary.
6. Document every tested endpoint, request parameters, timestamp and redacted results. Mark providers APPROVED / CONDITIONAL / BLOCKED / REJECTED.
7. Do not place large or licensed binary data in Git; store only permitted fixture snippets and retrieval instructions.

**Deliverable:** Evidence-backed provider integration decision record.

### C2 — Provider adapters and normalization (SW-103, SW-104, SW-105, SW-203)

1. Implement one module per provider behind shared interfaces. Use HTTPX async client with bounded timeouts and status-aware error handling.
2. Handle 401/403, rate limiting (including `Retry-After`), 5xx, DNS failures, timeouts, malformed JSON and schema drift through typed exceptions.
3. Implement normalize functions and fixtures for weather variables with explicit units and times; use centralized unit conversion helpers.
4. Normalize MeteoAlarm warning geometries (Point/Polygon/MultiPolygon as actually supported), official severity, issuer, start/end dates and update/retraction identity.
5. Expose Open-Meteo forecast conditions with provenance and **do not treat model-derived visibility as observed fog**.
6. Expose radar frames as observed precipitation imagery with frame timestamps, license/attribution and coverage metadata.
7. Avoid provider-specific field names leaking into API domain models.

**Deliverable:** Independently testable adapters with robust error classification and normalized output.

### C3 — EUMETSAT satellite layer proof and tile delivery (SW-201, SW-202, SW-204, SW-205)

1. Start from one EUMETSAT cloud-visualization product with Bulgaria/European coverage and permitted access.
2. Implement product/frame discovery and retrieval or geospatial service request per selected source.
3. Extract product timestamp, bounds, native CRS, resolution, source metadata and licensing attribution.
4. If downloaded as raster, transform to a MapLibre-compatible representation (e.g. tile pyramid or approved remote WMS/XYZ bridge) using appropriate reprojection to EPSG:3857 for web-map tiles. **Validate raster alignment** and avoid merely assigning bounds to an ungeoreferenced bitmap.
5. Maintain imagery in S3-compatible object store or authorized remote service, not PostgreSQL; store metadata and identifiers in the database through Agent 1 repositories.
6. Build layer descriptors for frames with actual time, coverage, zoom constraints, attribution, expiration and any access restrictions. Avoid exposing server-side provider credentials in tile URLs.
7. Implement bounded image size, cache retention, storage cleanup, freshness checks and missing coverage semantics.
8. Provide a fixture tile and a real validated frame integration report for the iOS map developer.

**Deliverable:** A georeferenced satellite map layer that can be rendered by Agent 2, with documented product source and validation evidence.

### C4 — Radar, forecasts and official warning layer delivery (SW-203, SW-204)

1. Create an observed radar frame catalog with timestamps, geographic bounds, tile URL descriptors and attribution. Do not label historical frame data a nowcast.
2. Map current and forecast weather fields to location/time queries, retaining model-run metadata when available.
3. Map official warning polygons to GeoJSON without losing original issuer/identifier/severity.
4. Define supported coverage and expose explicit `not_available` states for a region with no provider data.
5. Work with Agent 1 to expose normalized provider services through `/api/v1/weather/...` but do not edit API routes yourself.

### C5 — Geospatial hazard intelligence and quality rules (SW-401 subset, SW-405)

1. Implement pure, deterministic rules for candidate hazards: heavy rain, thunderstorms, strong winds, snow, fog/low visibility and official warnings. Hail/flood only where supported by authoritative input.
2. Make thresholds configurable and document that internal rules are app-defined, not official alerts.
3. Use Shapely/pyproj/PostGIS-backed domain services as appropriate for buffer/intersection/distance computations; explicitly use metric/geodesic distances, not raw geographic degrees.
4. Match a user's point/radius to active and forecast hazard geometries; handle holes, multipolygons and invalid geometry gracefully.
5. Keep official severity unchanged and separate from derived severity.
6. Handle missing/stale data conservatively: lack of data is **unknown**, never automatically "safe".
7. Do not calculate storm movement/ETA without a validated nowcasting method; leave fields null.
8. Add deterministic fixture replay and boundary tests (just below/above thresholds, exactly on polygon boundary, overlapping providers, updates and expired warnings).

**Deliverable:** Testable rule-based hazard evaluator with documented limitations and source tracing.

### C6 — Ingestion jobs, resilience and integration (SW-107 ingestion subset)

1. Implement incremental ingestion workers through Agent 1's scheduler/lock interfaces; do not build a competing scheduler runtime.
2. Deduplicate source records by provider/product/source ID/valid time.
3. Make ingestion idempotent; store last successful timestamp, failures and freshness.
4. Implement bounded retries, jitter, timeout, circuit-breaker behavior when justified and backoff respecting provider policies.
5. Report structured metrics and support replayable local fixtures for offline acceptance.
6. Supply Agent 1 with integration wiring instructions and Agent 2 with final layer example payloads.

## 4. File structure (owned files)

```text
backend/src/stormwatch/
  providers/
    base.py                    # If Agent 1 owns canonical base, extend implementation only
    eumetsat/{client.py,adapter.py,products.py}
    open_meteo/{client.py,adapter.py,normalizer.py}
    meteoalarm/{client.py,adapter.py,normalizer.py}
    radar/{client.py,adapter.py,normalizer.py}
  ingestion/{jobs.py,freshness.py,replay.py}
  normalization/{units.py,times.py,geometries.py}
  intelligence/{rules.py,evaluator.py,thresholds.py}
  geo/{distance.py,intersections.py}
backend/tests/
  providers/
  intelligence/
  fixtures/providers/
docs/providers/{eumetsat.md,open-meteo.md,meteoalarm.md,radar.md,feasibility-matrix.md}
```

Do not duplicate base provider interface definitions; coordinate with Agent 1 if their path differs.

## 5. Tests — minimum required

- Every provider: valid fixture, malformed input, timeout, 401/403, 429, 500/503, unsupported coverage and missing timestamps.
- EUMETSAT: authentic product metadata, timestamp extraction, region coverage, CRS/reprojection correctness, fixture-to-map tile bounding and attribution.
- Radar: frame order, time accuracy, tile metadata, no unsupported forecast frames.
- Open-Meteo: units and conversion checks, forecast time zone, fog visibility interpretation, nulls and model provenance.
- MeteoAlarm: official severity preserved, geometry round-trip, updates/expiry, empty warnings and multipolygons.
- Geometry: distance in km is not computed in geographic degrees; inclusion/exclusion at radius boundary, polygon edge, multipolygon and holes.
- Rule engine: deterministic thresholds, missing data = unknown, official warning not conflated with app severity, no fabricated ETA/confidence.
- Scheduler: idempotence, retries, deduplication, freshness status, source outage recovery.
- Normal CI is network-independent; opt-in live provider checks documented with usage limits.

## 6. Acceptance criteria / definition of done

- [ ] EUMETSAT source selected and live validated or explicitly BLOCKED with evidence (a mock tile alone does not count as real validation).
- [ ] Satellite layer is correctly georeferenced, time-stamped and compatible with MapLibre tile delivery.
- [ ] Forecast, warnings and radar provider adapters conform to Agent 1's interfaces.
- [ ] Provider licenses, limits, attribution and redistribution constraints are documented; no unapproved commercial use.
- [ ] Validated fixtures and failure-mode tests pass without network access.
- [ ] Weather conditions and fog/visibility forecasts are normalized accurately.
- [ ] Official warnings preserve issuer, ID, original severity and geometry.
- [ ] Risk engine is deterministic, source-aware and refuses to imply certainty when data is insufficient.
- [ ] Ingestion jobs can run within Agent 1's worker framework.
- [ ] Agent 1 receives wiring instructions; Agent 2 receives map-layer fixtures and rendering constraints.
- [ ] All module lint/type/test checks pass; ownership rules respected.

## 7. PR and handoff protocol

Prefer small PRs: `provider-validation`, `provider-adapters`, `satellite-layer`, `hazard-rules`, `ingestion-jobs`. Provide a short evidence-backed report with actual API results (redacted), licensing decision, data timestamp/coverage, tests run and blockers. Coordinate any shared schema or dependency change with Agent 1. Provide Agent 2 with reproducible layer fixture JSON and an actual approved tile path, never a guessed URL.

**Out of scope:** iOS implementation, database migrations/API routes, production APNs, unsupported radar nowcasts, advanced satellite-derived AI prediction and Android.
