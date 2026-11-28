# StormWatch — Agent 1: Backend & Platform Implementation Plan

**Role:** Backend / Platform Engineer (AI coding agent)\
**Branch:** `feature/backend-platform`\
**Primary owner:** `backend/src/stormwatch/api/`, `backend/src/stormwatch/domain/`, `backend/src/stormwatch/persistence/`, `backend/migrations/`, `contracts/`, `infrastructure/`, shared CI and composition root\
**Technology:** Python 3.12+, FastAPI, Pydantic v2, PostgreSQL/PostGIS, Redis, Alembic, `uv`, Docker, pytest\
**Goal:** Deliver a testable, versioned backend platform that works initially with fixtures and later integrates Agent 3's weather adapters; support the independently developed iOS client.

## 0. Operating contract — read first

1. Inspect the existing repository, `AGENTS.md`, architecture ADRs, OpenAPI and Phase 0 findings before changing anything. **Do not overwrite Phase 0 artifacts.**
2. Start from the latest merged `main` after Phase 0. If Phase 0 has not merged, limit work to planning and coordination; do not invent or unilaterally change public contracts.
3. Own shared API contracts, but **propose and review contract updates with Agents 2 and 3 before committing breaking changes**. Prefer backward-compatible additions.
4. No direct edits in `apps/ios/` or Agent 3-owned `providers/`, `ingestion/`, `normalization/`, `geo/`, `intelligence/` modules; collaborate through interfaces and PR review.
5. Do not implement EUMETSAT/Open-Meteo/MeteoAlarm/RainViewer HTTP adapters: Agent 3 owns them.
6. Make each PR small and independently buildable. No blanket rewrites of existing CI, dependencies or code.
7. Never commit secrets, tokens, actual user GPS history or unlicensed downloaded satellite imagery. Use mocks for offline tests.
8. Every user-facing weather datum must have source provenance and temporal freshness. Distinguish observation, forecast, and official warning.
9. Report actual command/test results. Never claim a successful cloud, iOS or provider integration without running it.

## 1. Coordination milestones

- **Contract handoff (first):** Agree v1 schemas, error semantics, units, geographical coordinate ordering, layer metadata and fixtures. Commit to `main` through a reviewed contract PR so Agents 2 and 3 can implement independently.
- **Backend mock milestone:** Deploy API that responds using fixture-backed services even when Agent 3 code is absent.
- **Adapter integration:** Register Agent 3 service implementations through dependency injection after independent tests pass.
- **Integrated staging milestone:** Serve real normalized weather and layers to Agent 2 via staging.

### Common contract requirements

- API prefix `/api/v1`; OpenAPI 3.1 as the authoritative interface; generated artifacts kept in sync.
- GeoJSON WGS84/EPSG:4326, coordinate order `[longitude, latitude]`; use `lat`/`lon` clearly for point query parameters; enforce valid ranges.
- UTC ISO-8601 timestamps with explicit offsets; distinguish `observedAt`, `issuedAt`, `modelRunAt`, `validAt`/`startsAt`, `endsAt`, `retrievedAt`; no naive timestamps.
- All meteorological units declared in contract: e.g. °C, mm/h, km/h, m; avoid ambiguous unit conversions.
- Risk severity (`INFO`, `MODERATE`, `HIGH`, `CRITICAL`, `UNKNOWN`) is distinct from original authority severity. Preserve official warning IDs, issuer and original severity.
- `WeatherHazard` has ID, hazard type, status, origin, geometry, time interval, source metadata, and optional uncertainty/arrival fields. Do not manufacture confidence or ETA.
- `WeatherLayer` includes type, layer/frame IDs, tile URL template or authorized endpoint, raster/vector type, timestamps, coverage, attribution, min/max zoom (if known), and freshness.
- Standard errors: `code`, `message`, `requestId`, optional `details`; support partial availability and stale data explicitly.
- Notify Agents 2 and 3 of additive changes via a versioned contract PR with regenerated fixtures.

## 2. Work packages and implementation steps

### A1 — Platform scaffold and application composition (SW-001, SW-101)

1. Confirm Phase 0 directory layout. Install backend package with pinned versions and lockfile (`uv`).
2. Implement `create_app()` with FastAPI lifecycle, centralized configuration, request ID, structured error handling and `/health`/`/ready` endpoints.
3. Set up routers under `api/v1/` and dependency injection for weather summaries, hazard queries, layer catalog, locations and devices.
4. Provide `FixtureWeatherService` and `FixtureLayerCatalog` using contract-compliant JSON fixtures; run without external providers.
5. Enforce defensive input validation (lat/lon bounds, radius 1–100 km, valid date ranges, maximum response sizes).
6. Add deterministic unit tests, API smoke tests and error-response tests.

**Deliverable:** Runnable backend with mock endpoints and reproducible environment.

### A2 — Persistence and geospatial foundation (SW-102)

1. Configure PostgreSQL + PostGIS via SQLAlchemy 2.x and Alembic.
2. Implement migrations and repositories for `Device`, `MonitoringLocation`, `AlertPreference`, `WeatherHazard`, `OfficialWarning`, `WeatherObservation`/forecast references, `WeatherLayerFrame`, `ProviderIngestionRun`, `NotificationDelivery` (minimal schema; notification sending later).
3. Use spatial indexes (GiST), temporal indexes and unique source+provider identifiers for deduplication. Define retention policies for locations and raw weather metadata.
4. Implement point-to-polygon, polygon-to-radius and bounding-box search using PostGIS; avoid degree distances for kilometers.
5. Add integration tests on real PostGIS for geometry intersections, UTC timestamps, migration up/down and repository constraints.

**Deliverable:** Versioned database schema, typed repositories and spatial query tests.

### A3 — Public API and application services (SW-106)

Implement OpenAPI-conformant endpoints:

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/v1/weather/current` | Current conditions for coordinates |
| GET | `/api/v1/weather/forecast` | Time-window forecast |
| GET | `/api/v1/weather/summary` | Combined mobile initial-load response |
| GET | `/api/v1/weather/hazards` | Nearby active/forecast hazards; filter radius and time |
| GET | `/api/v1/weather/hazards/{id}` | Hazard details and provenance |
| GET | `/api/v1/weather/warnings` | Official warning geometries and issuer severity |
| GET | `/api/v1/weather/layers` | Map layer catalog and valid frame information |
| POST | `/api/v1/devices` | Register device and push token; do not send APNs yet |
| PUT | `/api/v1/locations/current` | Update consented monitored location |
| GET/PUT | `/api/v1/preferences` | Read/update alert settings |
| GET | `/api/v1/admin/providers/status` | Protected provider health/freshness summary |

1. Add pagination/limits for large hazard collections; specify GeoJSON geometry and bounding behavior.
2. Implement location/device access control: never allow clients to read another installation's location. Use an anonymous install credential or authenticated principal strategy defined in ADR; **do not treat a public device identifier as authorization**.
3. Include clear `stale`/`partial` indicators and a serviceability response for missing provider data.
4. Validate API examples against shared schemas and run negative tests for malformed requests, excessive radius and unauthorized access.
5. Produce a staging-ready API without requiring live providers.

### A4 — Runtime, scheduling interfaces, observability and security (SW-005, SW-107, SW-502)

1. Maintain Dockerfiles, `infrastructure/compose.yaml` with backend, PostGIS and Redis; use health checks, non-root users and bounded volumes.
2. Provide interfaces for scheduled ingestion execution, locking and run reporting; **Agent 3 owns the actual ingestion jobs**.
3. Integrate Redis caching by geography/time bucket with TTL selected according to underlying product freshness; never silently serve stale results.
4. Add OpenTelemetry-compatible tracing hooks, structured logs, metrics for provider freshness and API latency; redact location precision and secrets from logs.
5. Establish backend CI: `ruff check`, `ruff format --check`, `mypy`, `pytest`, migrations/contract validation, Docker build, dependency audit and secret scanning.
6. Document secrets, environment variables, CI permissions, rollback and deployment setup.

### A5 — Integration with Agent 3 and staging handoff

1. Register Agent 3's provider implementations through the agreed adapter contracts; no direct provider imports inside API routers.
2. Run integrated tests using recorded sanitized provider fixtures, then opt-in live-provider smoke tests in a controlled environment.
3. Compare real endpoint output to `contracts/openapi.yaml` and iOS fixtures.
4. Publish staging URL, test credentials mechanism (if applicable), sample curl requests and an integration report to Agent 2.
5. Resolve contract adjustments in a separate PR reviewed by all affected owners.

## 3. File structure (owned files)

```text
backend/
  pyproject.toml
  src/stormwatch/
    main.py
    config/
    api/v1/
    domain/
    persistence/
    services/
    notifications/            # registration/models only, no APNs delivery in MVP
  migrations/
  tests/{unit,contract,integration}/
contracts/{openapi.yaml,schemas/,examples/}
infrastructure/{compose.yaml,postgres/,monitoring/}
docs/{adr/,architecture/,agent-tasks/}
.github/workflows/{backend-ci.yml,contracts-ci.yml,security-ci.yml}
```

## 4. Tests — minimum required

- Contract examples validate; schema-drift detection fails on mismatches.
- `GET /health` returns 200 without providers; `/ready` detects failed critical dependencies.
- Latitude `91`, longitude `181`, negative/too-large radius, naive datetimes and invalid hazard enum are rejected.
- Empty, stale, partially unavailable and provider-error fixture paths are correctly surfaced to API clients.
- Official severity and application severity remain separate on serialization.
- PostGIS tests: inside/outside/multipolygon/antimeridian-adjacent cases as relevant; meter/km conversions verified.
- Migrations succeed on clean DB; indexes and constraints exist; fixtures round-trip to DB.
- Device-scoped preferences and monitored locations cannot be read or modified by unrelated clients.
- Docker Compose starts; production image builds; lint, type check and unit/integration tests pass.
- CI scans dependencies and committed secrets; no blocking unapproved findings.

## 5. Acceptance criteria / definition of done

- [ ] All documented backend commands work from a clean checkout.
- [ ] APIs match frozen v1 OpenAPI contracts; example payloads are executable fixtures.
- [ ] Mock/stub mode works with no external weather credentials.
- [ ] PostGIS migrations and spatial tests pass.
- [ ] Weather service and layer catalog can be supplied through DI from Agent 3 modules.
- [ ] Cache/worker interfaces and provider freshness reporting are working.
- [ ] Security boundaries exist for device/location data.
- [ ] CI, Docker build, tests and contract checks pass.
- [ ] Documentation includes local development, environment variables, integration guide and outstanding limitations.
- [ ] PR is reviewed; no uncoordinated edits to Agent 2/3-owned files.

## 6. PR and handoff protocol

Create small PRs rather than one giant branch: `backend-scaffold`, `persistence`, `fixture-api`, `runtime-ci`, `adapter-integration`. Base each new PR on the current `main` and avoid long-lived divergence; branch names may be extended with feature suffixes.

For each PR provide: task IDs, files touched, contract impacts, migrations, commands executed and results, screenshots/logs where useful, risk notes, rollback plan, and dependencies. If blocked, mark it **BLOCKED** with evidence rather than fabricating success.

**Out of scope:** Real provider HTTP integrations, iOS UI, production push sending, bespoke nowcasting and machine-learning weather prediction.
