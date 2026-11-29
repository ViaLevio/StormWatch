# StormWatch architecture

Implementation snapshot · 29 November 2026 · local checkout based on `6e6333e`

The browser and iPhone app share a FastAPI backend. Most live weather requests go directly from that backend to providers. Historical road crashes take a different path: an import loads PostGIS before a driver plans a trip. Browser monitoring runs on the user’s device. The diagrams also show web and iOS crash-marker changes from the local checkout. Those client changes are pending publication as of this snapshot.

## 1. System overview

```mermaid
flowchart LR
  Driver[Driver] --> Web[React web app]
  Driver --> Phone[SwiftUI iOS app]
  Web -->|weather and trips| API[FastAPI]
  Phone -->|staging mode| API
  Web --> Maps[Google Maps or MapLibre fallback]
  Phone --> Native[MapLibre native map]
  API --> Forecast[Open-Meteo and MeteoAlarm]
  API --> Imagery[Satellite and radar services]
  API --> Routing[Valhalla routing]
  API --> DB[(PostgreSQL and PostGIS)]
  Import[Crash import command] --> DB
  Import --> Ministry[Bulgarian open-data portal]
```

Google Maps renders the primary web basemap. Valhalla calculates driving routes for both clients. The browser can follow device location and monitor two additional areas. The iOS staging app can plan a trip, draw the chosen route and open historical crash details from the map or a list.

Implementation: [backend composition](../../backend/src/stormwatch/main.py) · [web dashboard](../../apps/web/src/main.tsx) · [iOS entry point](../../apps/ios/Sources/StormWatchApp.swift).

## 2. Local deployment and service boundaries

```mermaid
flowchart TB
  Web[Browser] -->|localhost 5173| Vite[Vite development server]
  Vite -->|proxy /api/v1| API
  Phone[iPhone simulator in staging mode] -->|localhost 8000| API
  subgraph Compose[Docker Compose]
    API[Uvicorn and FastAPI] -->|SQLAlchemy| DB[(PostGIS)]
    API -.->|optional fixture cache| Redis[(Redis)]
    DB --> Disk[Persistent Docker volume]
  end
  API -.->|optional telemetry export| Collector[OpenTelemetry collector]
  Config[Compose environment] --> API
  Sentinel[Local sentinel.env] -->|explicit env-file| Config
```

Compose contains the backend, PostgreSQL and Redis. Vite and the simulator run on the host. The backend binds to loopback port 8000 and PostgreSQL to loopback port 5432. The application initializes provider clients during startup. Changing those environment variables requires recreating the backend container.

The database also supports installation credentials, a current monitoring location, alert preferences and provider-run records. The protected admin API exposes provider status; the React admin screen is a placeholder. Redis wraps eligible fixture responses when configured. The live forecast path fetches provider data independently of that cache.

Implementation: [Compose services](../../infrastructure/compose.yaml) · [installation API](../../backend/src/stormwatch/api/v1/installations.py) · [persistence models](../../backend/src/stormwatch/persistence/models.py) · [admin UI](../../apps/admin/src/main.tsx).

## 3. Weather and hazard map

```mermaid
flowchart LR
  Query[Selected point and radius] --> API[Weather API]
  API -->|fixture mode| Fixture[Bundled contract examples]
  API -->|live point forecast| Point[Open-Meteo forecast adapter]
  API -->|live hazard map| Risk[Open-Meteo risk adapter]
  API -->|live hazard map| Warning[MeteoAlarm adapter]
  Point --> Hours[Time-stamped forecast]
  Risk --> Cells[Thresholds on sampled grid cells]
  Warning --> Areas[Official warning areas and validity]
  Fixture --> Client[Client display]
  Hours --> Client
  Cells --> Client
  Areas --> Client
```

The live hazard map requires both `STORMWATCH_LIVE_FORECASTS` and `STORMWATCH_LIVE_HAZARD_MAP`. Point forecasts answer what weather is expected at the selection. The risk adapter uses hourly rain, gusts, snowfall and temperature to estimate nearby risk areas. Official Bulgarian warnings retain their own source, severity and validity window. The web client independently loads summary, paginated hazards and warnings, then applies its map filters. Partial or stale feeds can be shown alongside available data.

Implementation: [weather endpoints](../../backend/src/stormwatch/api/v1/weather.py) · [forecast risk calculation](../../backend/src/stormwatch/providers/open_meteo/risk.py) · [web feed handling](../../apps/web/src/weather.ts).

## 4. Satellite, flood and radar imagery

```mermaid
flowchart LR
  Browser[Web imagery controls] --> Scenes[Sentinel scene lookup]
  Scenes --> Catalog[Public Copernicus catalogue]
  Browser -->|location and capture time| Detail[Backend crop and metrics]
  Detail -->|client credentials| OAuth[CDSE identity service]
  Detail -->|access token| Hub[Sentinel Hub processing and statistics]
  Browser -->|date and map tile| Flood[Backend flood tile endpoint]
  Flood --> GFM[Copernicus Global Flood Monitoring WMS]
  Client[Web or iOS layer controls] --> Layers[Backend layer catalogue]
  Layers --> Radar[Optional RainViewer radar]
  Layers --> Sat[Optional EUMETSAT GeoColour]
```

The catalogue supplies scene metadata and preview links. Detailed Sentinel imagery and local cloud/snow metrics require server-side OAuth credentials. The backend obtains and reuses a short-lived access token. Flood observations are a separate dated map layer. Radar and GeoColour use time-indexed frame catalogues; clients draw the applicable frames using their tile templates. Source timestamps let users judge how recent an observation is.

Implementation: [Sentinel scenes](../../backend/src/stormwatch/providers/sentinel_scenes.py) · [authenticated imagery](../../backend/src/stormwatch/providers/sentinel_detail.py) · [flood tiles](../../backend/src/stormwatch/providers/flood_monitoring.py) · [live layer catalogue](../../backend/src/stormwatch/services/live_layers.py).

## 5. Crash database ingestion and spatial analysis

```mermaid
flowchart TB
  Start[Operator starts crash import] --> Lock[Postgres advisory lock and run reporting]
  Lock --> Lookup[Look up current Ministry CSV resource]
  Lookup --> Parse[Download and parse snapshot]
  Parse --> Check[Validate coordinates and times and deduplicate]
  Check --> Guard[Check snapshot size against previous import]
  Guard -->|accepted| Store[(Transactional road_crashes replacement)]
  Guard -->|rejected| Old[Retain previous snapshot]
  Store --> Nearby[PostGIS search along each candidate route]
  Nearby --> Group[Group nearby crashes into grid cells]
  Group --> Result[Counts and latest crash date per hotspot]
```

The import is a runnable backend command. A daily run is recommended in the provider guide; the Compose stack has no scheduler service. The trip service accepts a snapshot up to **72 hours** old, searches a **250 m corridor** over **730 days**, groups results into **500 m cells**, and returns up to **20 hotspots per route** with at least **5 crashes per cell**. A count of 20 can therefore be a capped result.

Implementation: [import command](../../backend/src/stormwatch/ingestion/crash_history.py) · [spatial repository](../../backend/src/stormwatch/persistence/repositories.py) · [grouping policy](../../backend/src/stormwatch/intelligence/crash_hotspots.py).

## 6. Trip planning from request to map

```mermaid
sequenceDiagram
  participant C as Web or iOS
  participant A as Trip API
  participant R as Valhalla adapter
  participant V as Valhalla service
  participant M as MeteoAlarm
  participant H as Crash history service
  C->>A: POST /api/v1/routes/plan
  A->>R: Origin, destination and departure time
  R->>V: Request candidate driving routes
  V-->>R: Geometry, distance and duration
  R->>M: Get official warning coverage
  R->>R: Compare sampled passage times with warning areas
  R-->>A: Routes and suggested alternative when applicable
  A->>H: Enrich routes when database is configured
  H->>H: Check snapshot freshness and query PostGIS
  H-->>A: Historical clusters and source metadata
  A-->>C: Candidate routes and available crash history
  C->>C: Select route and inspect a crash marker
```

A severe warning on the fastest route can trigger a suggestion when an alternative has no severe warning at sampled locations and times. A failed or stale crash lookup leaves the route usable with history unavailable. An empty hotspot list means the lookup succeeded and found no qualifying cluster. Red car signs indicate a cluster with recorded deaths; amber signs indicate other clusters. Counts describe historical concentrations. Estimating a per-driver risk rate would also require traffic exposure.

Implementation: [trip endpoint](../../backend/src/stormwatch/api/v1/routes.py) · [route comparison](../../backend/src/stormwatch/providers/valhalla.py) · [history enrichment](../../backend/src/stormwatch/services/crash_history.py).

## 7. Browser monitoring and notification delivery

```mermaid
flowchart TB
  Enable[User enables monitoring] --> Areas[Current location and selected map areas]
  Areas --> Settings[Browser localStorage for settings and fixed areas]
  Areas --> Poll[Check each area while page is open]
  Poll --> W[Official warnings]
  Poll --> F[Forecast hazards]
  W --> Evaluate[Evaluate each feed and hazard type]
  F --> Evaluate
  Evaluate -->|rising severity| Raise[Update regional status immediately]
  Evaluate -->|lower severity| Confirm[Require two fresh lower checks]
  Evaluate -->|stale or incomplete| Hold[Hold previous higher severity]
  Raise -->|high or critical escalation| Dedupe[Suppress repeat event notifications]
  Dedupe --> Panel[In-app message]
  Dedupe -->|permission granted| OS[Browser notification]
  Confirm --> PanelState[Updated area status]
```

Each area schedules its next check five minutes after the previous check completes. The evaluator tracks a 24-hour horizon. Settings survive reloads; current severity and notification deduplication are held in page memory. Closing the page ends polling. Background web push, APNs delivery and a continuously running regional alert worker are future capabilities.

Implementation: [browser monitoring lifecycle](../../apps/web/src/WeatherMonitoring.tsx) · [severity transitions](../../apps/web/src/monitoring.ts) · [notification diagnostics](../../apps/web/src/notification.ts).
