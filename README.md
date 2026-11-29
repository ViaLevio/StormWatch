# StormWatch

StormWatch is a staged road-weather and hazard-awareness platform for Bulgaria and
surrounding Europe. It is the current application foundation for the broader Vialevio
vision: help drivers understand weather-related road risk before departure and receive
timely warnings about hazards ahead during a trip.

Phase 0 established the backend, web, mobile and admin scaffolds, shared contracts,
and provider feasibility checks. The backend currently serves the v1 weather API from
synthetic demonstration fixtures. `/health` reports liveness and `/ready` checks that the
fixture services loaded.

> [!IMPORTANT]
> StormWatch is being delivered in stages. The repository currently contains a working
> browser weather-map prototype and platform foundations. Route comparison, road-segment
> risk assessment, trip monitoring and sudden-queue alerts describe planned stages and
> must not be presented as production capabilities yet.

| Directory | Contents |
| --- | --- |
| `apps/ios` | SwiftUI and XcodeGen scaffold |
| `apps/admin` | React and TypeScript scaffold |
| `apps/web` | Browser weather map and fixture dashboard |
| `backend` | FastAPI, shared models and typed provider interfaces |
| `contracts` | OpenAPI 3.1, standalone JSON Schemas and synthetic payloads |
| `infrastructure` | Local Compose with backend, PostGIS and Redis |
| `docs` | Architecture, provider evidence and workstream handoffs |

## Product functionality

### Available now

- An interactive browser map for Bulgaria, with click-to-select and browser
  geolocation controls.
- Current conditions and time-based forecasts for a selected location, including
  precipitation and visibility where the source provides them.
- Separate hazard and official-warning layers with event status, severity, validity,
  source attribution and detail views.
- Radar and satellite layer controls for browsing dated imagery frames. The bundled
  fixture catalog contains placeholder imagery; compatible live raster tiles can be
  displayed when API mode supplies them.
- Clear degraded states for stale, partial, unavailable or out-of-coverage data, and
  visible labeling of sample data.
- Backend contracts and persistence for device registration, consented current-location
  storage, alert preferences, provider status, weather observations, forecasts, hazards,
  warnings and imagery metadata.
- SwiftUI iOS and React admin foundations. Their end-user and operational workflows are
  not complete yet.

The default experience is a demonstration backed by synthetic sample data. Live
weather-provider ingestion, nationwide coverage and operational alerts are not yet
available.

### Target driver experience

| Situation | Planned application behavior | Driver outcome |
| --- | --- | --- |
| Before departure | Compare candidate routes using the forecast for the expected time of passage, active restrictions and relevant historical context. | See affected road segments, the reason for the risk, a suitable alternative when available and the estimated travel-time difference. |
| During a trip | Check the route ahead for forecast or confirmed reduced visibility and other supported hazards. | Receive a directional alert before reaching the affected segment. |
| When a sudden queue forms | Detect a sustained, unusual slowdown and estimate where approaching traffic will encounter the back of the queue. | Receive a possible-queue warning before reaching the slowdown. |

### Staged delivery roadmap

| Stage | Scope | Status |
| --- | --- | --- |
| 1. Weather awareness foundation | Weather map, selectable location, current conditions, forecasts, hazards, official warnings, imagery controls, shared contracts and runtime foundations. | Prototype delivered with synthetic fixtures; live imagery and provider feeds remain pending. |
| 2. Live weather and warning data | Independently testable adapters for forecasts, radar, satellite observations and official warnings; normalized storage; freshness, attribution and coverage reporting. | Foundations delivered; live adapters planned. |
| 3. Road-linked hazard intelligence | A directional road graph with stable segment identifiers, reduced-visibility assessment and the Zimnitsa section of the Trakia Motorway as the first validation scenario. | Planned. |
| 4. Pre-trip route assessment | Origin, destination and departure-time input; candidate-route comparison; segment arrival estimates; closures, detours, forecast horizon and coverage handling. | Planned. |
| 5. Trip mode and queue prevention | Consent-based telemetry or a verified partner feed, map matching by segment and direction, slowdown detection, moving back-of-queue estimates, duplicate suppression and approaching-driver alerts. | Planned. |

The detailed engineering checklist below tracks implementation at a finer level. A later
stage is not considered operational merely because its contracts, mock data or UI shell
exist.

### Functional and data-quality rules

- Forecasts, observations, historical records and active events must retain their source,
  acquisition or observation time, validity period, freshness and actual geographic
  coverage. `Insufficient data` is a valid coverage result, not a safe-road conclusion.
- The road model will use stable segment identifiers and travel directions. Regional
  inputs must remain regional and display their uncertainty instead of implying
  segment-level precision.
- Historical crashes and adverse-weather episodes provide context only. A historical
  record must not trigger an active alert, and the application must not claim that weather
  caused a crash unless the source establishes that relationship.
- A trip-specific risk assessment must use conditions valid when the driver is expected
  to reach each segment. If that time is outside the forecast horizon, the application
  must say that the forecast is unavailable.
- Route alternatives must pass the same risk and coverage checks as the primary route.
  Confirmed closures are excluded, and the application must state when no suitable
  alternative is available.
- Active events include their type, confirmation status, affected segments and direction,
  supporting sources, latest observation time and expiry. Unsupported or expired
  estimates must be withdrawn.
- Trip telemetry requires user consent. Processing should retain aggregate speeds and
  counts of independent observations by segment and direction rather than unnecessary
  raw location histories.
- A sudden slowdown is labeled `Possible queue` only after enough independent observations
  support it. `Confirmed incident` requires an independent official or operator-verified
  source. Alerts are directional, updated as the queue moves and suppressed when duplicate
  or no longer relevant.
- Real and simulated data must remain visibly distinguishable. Nationwide operational
  coverage cannot be claimed until the required road, crash, weather and traffic feeds
  have been verified for access, quality and licensing.

### Planned demonstration acceptance

The first road-hazard demonstration will use the Trakia Motorway near Zimnitsa and should:

1. Show actual data coverage and uncertainty on a Bulgaria map.
2. Compare two prepared routes for a selected departure time, identify the affected
   segment and explain the travel-time and risk difference. Changing the departure time
   must change the result when a different forecast applies.
3. Replay simulated GPS tracks, detect a sustained speed drop and warn an approaching
   vehicle before it reaches the estimated back of the queue. Vehicles on another route
   or traveling in the unaffected direction must not receive the alert.
4. Keep the event labeled `Possible queue` until an independent source confirms it, and
   clearly label all real and simulated observations.

Background references for this planned functionality include the
[FHWA traffic-data guidance](https://www.fhwa.dot.gov/policyinformation/pubs/traffic-data-applications-highlights/traffic-data-for-operations.cfm),
[Copernicus Sentinel-2 collection](https://dataspace.copernicus.eu/data-collections/copernicus-sentinel-missions/sentinel-2),
and [EUMETSAT fog-assessment training](https://training.tools.eumetsat.int/asmet/Asmet-7/ASMET7FogKenya_EN/navmenu.php_tab_1_page_4.0.0.htm).

## Project checklist

Updated 28 November 2026. Checked items have been delivered at the scope
described. The [three agent plans](docs/agent-tasks) retain the detailed
implementation and acceptance criteria.

### Phase 0 foundation

- [x] **SW-001** Set up the monorepo, Compose development stack, and iOS and admin scaffolds.
- [x] **SW-002** Establish OpenAPI 3.1, shared schemas and fixtures, typed provider interfaces, and architecture decisions.
- [x] **SW-003 and SW-004 initial probes** Retrieve an EUMETView Bulgaria frame, Open-Meteo forecasts, and RainViewer historical tiles. Check the MeteoAlarm public catalog and confirm that Bulgaria warnings require authorization. [Provider evidence](docs/providers/feasibility-matrix.md)
- [x] **SW-005** Set up Backend, Contracts, iOS, Admin, and Security CI. All five workflows passed on the [web starter baseline](https://github.com/ViaLevio/StormWatch/tree/fce5298a30c040345d013855d377d003c7a2e400).

### Agent 1 · Backend and platform

[Agent 1 plan](docs/agent-tasks/agent-1-backend-platform.md)

- [x] **A1 · Platform scaffold.** Serve the seven v1 weather routes from synthetic fixtures, with health and readiness checks, request IDs, and structured errors.
- [x] **A2 · PostGIS persistence.** Add the nine-table migration, typed repositories, and spatial queries for point coverage, distance in meters, and antimeridian bounds.
- [x] **A3 · Fixture API and installation services.** Add hazard pagination, device registration, consented location management, alert preferences, and protected provider status. Verify installation credential isolation.
- [x] **A4 · Runtime foundation.** Add optional Redis caching and OpenTelemetry export, structured logs, and ingestion locks and run reporting. The delivery suite passed 27 backend tests against PostGIS and Redis.
- [ ] **A5 · Live adapter integration and staging.** Wire in Agent 3 services, validate recorded and live responses against v1, and publish the staging handoff.
  - [x] Register Open-Meteo with the opt-in v1 forecast API and verify partial coverage and an out-of-Sofia location.

### Agent 2 · iOS application

[Agent 2 plan](docs/agent-tasks/agent-2-ios-application.md)

- [x] **Phase 0 iOS scaffold.** Add the SwiftUI entry point, XcodeGen configuration, and CI build.
- [x] **B1 · App foundation.** Build feature navigation, view models, typed weather decoding, mock and staging clients, and their tests.
- [x] **B2 · MapLibre and geolocation.** Add the native map, location permission flow, manual location selection, radius controls, and saved map preferences.
- [x] **B3 · Weather layers and time controls.** Render hazard and warning geometry, radar and satellite frames, attribution, and freshness states.
- [x] **B4 · Weather dashboard and settings.** Add conditions, forecasts, hazard details, saved locations, alert preferences, and accessibility.
- [ ] **B5 · Staging integration and delivery.** Verify the live API, imagery, degraded states, and simulator and device behavior.
  - [x] Exercise the iOS integration against the local v1 fixture API and synthetic XYZ tiles.
  - [x] Preview live RainViewer and Meteosat imagery through the local backend.
  - [ ] Verify the hosted staging deployment and run on a physical iPhone when available.

### Agent 3 · Weather intelligence

[Agent 3 plan](docs/agent-tasks/agent-3-weather-intelligence.md)

- [ ] **C1 · Provider feasibility sign-off.** Finish authorized MeteoAlarm validation, coverage checks, and production license and storage decisions. Initial access probes are complete.
- [ ] **C2 · Provider adapters and normalization.** Implement typed, independently testable adapters for satellite, forecast, radar, and warning data.
  - [x] Open-Meteo hourly forecast adapter, offline contract tests, and one Sofia live smoke test. [Provider handoff](docs/providers/open-meteo.md#c2-forecast-adapter)
  - [ ] EUMETSAT satellite product and frame adapter.
  - [ ] RainViewer or an approved radar provider adapter.
  - [ ] MeteoAlarm official-warning adapter after authorized access is available.
- [ ] **C3 · EUMETSAT tile delivery.** Supply georeferenced satellite frames, validate map alignment, and document attribution and usage limits. The initial Bulgaria WMS frame was retrieved.
- [ ] **C4 · Radar, forecasts, and warning delivery.** Supply historical radar descriptors, normalized forecasts, and official warning geometry and severity.
- [ ] **C5 · Geospatial hazard intelligence.** Implement and test deterministic hazard rules, spatial matching, and quality checks.
- [ ] **C6 · Scheduled ingestion and resilience.** Add provider jobs, retries, idempotent writes, replay fixtures, and the integration handoff. The backend scheduling interfaces are available.

### Web client and admin

- [x] **Browser weather map starter.** Add the Bulgaria weather map, location selection, current conditions, forecasts, and hazard and warning controls. Verify desktop and mobile behavior in Chrome and pass the four web tests and production build. [Web setup](apps/web/README.md)
- [x] **Local web API mode.** Verify that the browser displays summary and warning responses from the local FastAPI fixture backend.
- [x] **Live web hazard map.** Add selectable weather categories, official Bulgarian warning districts, and 24-hour forecast risk areas.
- [x] **Web radar and satellite controls.** Read the v1 layer catalog, select dated frames, and display timestamps, attribution, and availability. Supported raster tiles render below hazards and warnings.
- [ ] **Live web imagery.** Connect approved radar and satellite frames from provider ingestion. The current shared fixture catalog contains placeholders.
- [ ] **Web CI and hosting.** Add dedicated web checks and verify a hosted deployment.
- [ ] **Admin provider dashboard.** Connect the existing scaffold to the protected provider-status endpoint.

## Local development

For device-local forecasts, use the [web client and live forecast setup](apps/web/README.md).

Use Python 3.12 with uv, Node.js 22 or newer and Docker Compose v2. See the
[iOS setup](apps/ios/README.md) for Xcode and simulator requirements.

```sh
uv sync --project backend --locked
uv run --project backend uvicorn stormwatch.main:app --reload --no-access-log
```

The backend listens on `http://127.0.0.1:8000`. Verify repository checks and the
admin production build with `scripts/verify_repo.sh`. For the admin dev server,
use `npm --prefix apps/admin run dev` after installing dependencies.

```sh
docker compose -f infrastructure/compose.yaml up -d --build --wait
docker compose -f infrastructure/compose.yaml down
```

Compose exposes only loopback host ports. The upstream PostGIS image runs
under Docker's amd64 emulation on Apple Silicon. `POSTGRES_PASSWORD` is a local-only
development setting. Use `.env.example` as the local template. Fixture mode starts without provider credentials, a database, or Redis.

Try the fixture API with `curl 'http://127.0.0.1:8000/api/v1/weather/summary?latitude=42.6977&longitude=23.3219'`.
Queries outside the synthetic fixture coverage return empty weather data.
Fixture timestamps are fixed and radius is validated but does not perform
a spatial search in fixture mode. Layer URL templates are placeholders. Set
`STORMWATCH_FIXTURE_DIR` to load another set of contract examples.

For the end-user browser app, see the [web client setup](apps/web/README.md).

### Trip planner and Sentinel imagery

If the trip planner says “The route provider is not configured,” set
`STORMWATCH_VALHALLA_URL` on the backend. For light local testing, you can use
the public Valhalla instance. Run this from the repository root.

```sh
STORMWATCH_VALHALLA_URL=https://valhalla1.openstreetmap.de \
  docker compose -f infrastructure/compose.yaml up -d --build --force-recreate backend
```

`--force-recreate` applies the new environment to the backend container.
The trip planner uses Valhalla and does not require a Google Routes API key.

Detailed Sentinel Hub imagery and cloud and snow estimates need Copernicus
Data Space OAuth client credentials. Create the local configuration directory
and add these settings to `~/.config/stormwatch/sentinel.env`.

```sh
mkdir -p ~/.config/stormwatch
```

```dotenv
STORMWATCH_SENTINEL_CLIENT_ID=your_client_id
STORMWATCH_SENTINEL_CLIENT_SECRET=your_client_secret
```

Replace the placeholders with your own credentials and keep the file outside
Git. Restrict access to the file and pass it to Compose to enable both features.

```sh
chmod 600 ~/.config/stormwatch/sentinel.env
STORMWATCH_VALHALLA_URL=https://valhalla1.openstreetmap.de \
  docker compose --env-file "$HOME/.config/stormwatch/sentinel.env" \
  -f infrastructure/compose.yaml up -d --build --force-recreate backend
```

Routing and public Sentinel-2 thumbnails work without the Sentinel credentials
file.

## Persistence

The weather API still runs from fixtures without a database. Installation and
provider-status routes require PostGIS. To provision it for a host-run backend, run:

```sh
docker compose -f infrastructure/compose.yaml up -d --wait postgres
export STORMWATCH_DATABASE_URL='postgresql+psycopg://stormwatch:stormwatch-local@127.0.0.1:5432/stormwatch'
uv run --project backend alembic -c backend/alembic.ini upgrade head
```

See [database integration tests](backend/tests/integration/README.md) and the
[persistence notes](infrastructure/postgres/README.md) for spatial behavior,
retention, and rollback.

### Road-crash history

The trip planner adds the hotspots of the last two years of Ministry of the Interior
road crashes (CC0 data) to each route, when the database holds them. Load them after the
migration, and repeat the job daily:

```sh
uv run --project backend python -m stormwatch.ingestion.crash_history
```

The download takes about 90 seconds. Without a loaded database the trip response omits
the history (`crashHistory` is `null`). See [the crash-history notes](docs/providers/mvr-crashes.md)
for the data, the hotspot definition and its limits.

## Installation and provider status API

Start the backend with `STORMWATCH_DATABASE_URL` set after applying migrations.
For a Compose-run backend, use the Compose hostname `postgres` instead of
`127.0.0.1` in that URL and run the migration in a one-off backend container:

```sh
docker compose -f infrastructure/compose.yaml up -d --wait postgres
export STORMWATCH_DATABASE_URL='postgresql+psycopg://stormwatch:stormwatch-local@postgres:5432/stormwatch'
docker compose -f infrastructure/compose.yaml build backend
docker compose -f infrastructure/compose.yaml run --rm --no-deps backend alembic upgrade head
docker compose -f infrastructure/compose.yaml up -d --wait backend
```

- `POST /api/v1/devices` accepts the platform and an optional push token. A new
  installation receives a bearer credential once. Repeat the call with the
  bearer credential to update that installation's push token.
- `GET`, `PUT` and `DELETE /api/v1/locations/current` operate on the calling
  installation. `PUT` requires `consent: true`. `DELETE` withdraws monitoring
  consent and removes the stored location.
- `GET` and `PUT /api/v1/preferences` read or replace the calling
  installation's alert preferences.
- `GET /api/v1/admin/providers/status` requires `STORMWATCH_ADMIN_TOKEN` as
  a separate bearer credential. Status comes from persisted ingestion runs.
  A product is stale if its latest successful run is missing or is over an
  hour old. An empty installation has no provider runs to report.

The [installation ADR](docs/adr/0006-installation-authorization.md) describes
credential handling. Configure HTTPS before serving credentials outside
loopback. Disable or redact access logs at any reverse proxy.

The fixture hazard list accepts `limit` (1–100, default 50) and `offset`, and
returns `nextOffset` when another page is available. Its point and radius
parameters follow the v1 contract. In fixture mode they use the synthetic
fixture coverage described above. The PostGIS spatial repositories are available
for the later provider-backed weather integration.

## Runtime options

For a live web hazard map, run the backend with both
`STORMWATCH_LIVE_FORECASTS=1` and `STORMWATCH_LIVE_HAZARD_MAP=1` and build the
web app with `VITE_STORMWATCH_MODE=api`. The legend filters both sources by
weather type. Official warnings use the public EUMETNET–MeteoAlarm Bulgaria
feed and district boundaries. StormWatch forecast risk uses sampled
Open-Meteo grid cells for the next 24 hours. The grid cells show approximate
areas for heavy rain, wind gusts, snow, and high heat.

Redis caching and OpenTelemetry export are optional. See the
[runtime and monitoring guide](infrastructure/monitoring/README.md) for
environment variables, ingestion scheduling interfaces, cache behavior and
deployment settings.

## Shared contracts

Use `uv run --project backend python scripts/validate_contracts.py` to validate
the specification, serialized schemas, and fixtures. Add `--write` to regenerate
the contract files after changing models, route definitions or examples.
`openapi.yaml` uses JSON syntax, which is valid YAML 1.2. Phase 0 defines
`latitude` and `longitude` in the query string. GeoJSON and bounds use longitude
first. See the [geospatial ADR](docs/adr/0005-geospatial-data.md).

Provider feasibility is opt-in. Run
`uv run --project backend python scripts/probe_providers.py all`.
Pass `--satellite-output .weather-data/frame.png` to save imagery locally.
Supply `METEOALARM_TOKEN` through the local environment for authorized warning
queries. See the [provider matrix](docs/providers/feasibility-matrix.md).
