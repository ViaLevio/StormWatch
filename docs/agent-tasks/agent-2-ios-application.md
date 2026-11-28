# StormWatch — Agent 2: iOS Application Implementation Plan

**Role:** Native iOS Engineer (AI coding agent)\
**Branch:** `feature/ios-application`\
**Owned files:** `apps/ios/`, iOS-specific tests and iOS-specific documentation; propose rather than edit `contracts/`\
**Technology:** Swift, SwiftUI, MapLibre Native for iOS, Core Location, URLSession, async/await, XCTest/Swift Testing\
**Goal:** Deliver a native iOS weather-map app that can work against frozen fixture data during backend development, and switch to a real backend without changing its UI/business logic.

## 0. Operating contract — read first

1. Inspect `AGENTS.md`, `contracts/openapi.yaml`, contract fixtures, architecture ADRs and Phase 0 satellite feasibility findings. Use current merged `main` after Phase 0.
2. **Only own/modify `apps/ios/` and your iOS docs.** Do not change backend services, provider modules, OpenAPI or CI owned by other agents. Request contract changes via Agent 1.
3. All current weather/forecast/warnings/hazard data comes from the **StormWatch backend**. Direct image/map tile fetching is permitted only via authorized tile URLs returned by that backend; do not embed provider credentials.
4. Implement mock and live API adapters through the same `WeatherAPIClient` protocol. Fixture data must be labelled as mock/demo, never represented as current live weather.
5. Distinguish observed satellite/radar frames, forecast times and official warnings in the UI. Never invent storm arrival ETA, confidence or official warning status.
6. Request location only with user permission. The app must remain usable with denied permission and manual location entry/selection.
7. Tests and CI must be executable on supported macOS/Xcode; if the execution environment lacks Xcode, report the limitation with reproducible commands rather than claiming a build.
8. No unsupported assumptions about ongoing background GPS updates. Backend notifications in later milestones use saved/last-known monitored location.

## 1. Dependency on shared contract (Agent 1)

Required inputs at the start:

- OpenAPI 3.1 endpoints: `/weather/current`, `/weather/forecast`, `/weather/summary`, `/weather/hazards`, `/weather/warnings`, `/weather/layers`, `/weather/hazards/{id}`, and user preference/location/device routes.
- JSON fixtures for current conditions, active hazard, fog, official warning, empty states, missing/stale data and weather layers.
- Weather-layer metadata including tile template, attribution, layer type, bounds, frame timestamps, zoom range and whether it is observed or forecast.
- Error responses and supported geographical filters.

If inputs are incomplete, begin with a **local contract-compatible mock implementation** and open a precise contract change request. Do not create a competing schema.

## 2. Work packages and implementation steps

### B1 — iOS project foundation (SW-301)

1. Use the Phase 0 iOS scaffold; ensure a reproducible `.xcodeproj` or XcodeGen setup.
2. Implement app entry point, dependency injection, feature navigation and MVVM view models.
3. Define `WeatherAPIClient` protocol with async functions for weather summary, hazards, warning polygons, weather layers and hazard details; add `MockWeatherAPIClient` and `LiveWeatherAPIClient`.
4. Decode OpenAPI-conformant JSON using `Codable`; use an explicit strategy for ISO-8601 timestamps with fractional seconds.
5. Implement network retry policy for transient failures, cancellation, request timeout and user-friendly empty/error states.
6. Provide build schemes or runtime configuration for `Mock` and `Staging` without committing secrets.
7. Add unit tests for JSON decoding, mapping and state handling.

**Deliverable:** Launchable app shell connected to mock data, independent of backend readiness.

### B2 — MapLibre and geolocation (SW-302, SW-303)

1. Add MapLibre Native to the app; choose a tile provider with license-compatible terms and attribution.
2. Implement a full-screen interactive map: pan, zoom, rotation, select coordinates, center on user.
3. Integrate `CLLocationManager` via a testable `LocationService` protocol.
4. Request `When In Use` authorization when the user initiates location-based functionality; provide clear permission purpose text in `Info.plist`.
5. Show current-location dot, location accuracy state, recenter control and permission fallback.
6. Implement manual search or map-point selection if GPS is denied/unavailable; avoid requiring paid geocoding for MVP.
7. Add selectable radius 10/25/50/100 km; visually display radius without claiming that it is a weather forecast footprint.
8. Persist user preferences (selected layers, map location, radius, units) locally.

**Acceptance:** Simulator (mock coordinates) and physical-device geolocation work; denial does not crash the app.

### B3 — Weather layers and time controls (SW-304, SW-305, SW-306)

1. Implement a `WeatherLayerRepository` mapped from `/api/v1/weather/layers`.
2. Layer types to handle: satellite, radar, official warnings, application hazards, forecast grid/visibility (where provided).
3. Render raster tile layers with correct XYZ bounds, opacity, and attribution; handle incompatible/missing coverage and absent tiles.
4. Render warning polygons/multipolygons and hazard point/polygon features from GeoJSON, ensuring `[longitude, latitude]` ordering.
5. Provide a layer picker, dynamic legend, enable/disable controls, and a frame timeline selecting available timestamps; no invented intermediate frames.
6. Show the actual frame observation timestamp and a visible `stale`/`data unavailable` state.
7. Use mock georeferenced tiles during development; switch to real approved EUMETSAT/radar layers through backend descriptors.
8. Add an accessible hazard detail sheet with hazard type, source, authority (if official), time validity, severity, explanation and proximity only if backend supplied.
9. Be mindful of map performance: avoid unbounded simultaneous layers, unbounded frame prefetch and unnecessary redraws.

**Acceptance:** Satellite/radar overlays align geographically in test fixtures; selecting a warning shows correct metadata; frames advance according to real available timestamps.

### B4 — Weather dashboard and settings (SW-307)

1. Display current conditions and short-term forecast for selected location.
2. Show nearby active hazards and future risks, clearly distinguishing official warnings from app-calculated signals.
3. Add fog/visibility details with units in meters and last updated time.
4. Provide saved locations, measurement units and search-radius settings.
5. Add alert-preferences UI, but clearly indicate push notifications are a later milestone unless backend APNs integration is available.
6. Add loading skeletons, localized text architecture, dynamic type, VoiceOver labels and contrast-safe map legends.

### B5 — Staging integration, testing and delivery

1. Replace mock client with `LiveWeatherAPIClient` using runtime environment configuration.
2. Test every endpoint against Agent 1's staging API and compare decoding to fixtures.
3. Verify Agent 3's real layer metadata and imagery are rendered without code changes to UI state management.
4. Handle expired tile URLs, `429`, `503`, no coverage, partial source failures, network offline and stale cache.
5. Build and run in simulator; test physical device when available.
6. Document required permissions, Xcode version, build command, setup and troubleshooting.

## 3. File structure (owned files)

```text
apps/ios/
  README.md
  project.yml                  # if XcodeGen is used
  StormWatch/
    App/{StormWatchApp.swift,AppContainer.swift}
    Core/
      Networking/{WeatherAPIClient.swift,LiveWeatherAPIClient.swift,MockWeatherAPIClient.swift}
      Location/{LocationService.swift,CoreLocationService.swift}
      Persistence/
      DesignSystem/
    Domain/
      Models/
      Repositories/
    Features/
      WeatherMap/{WeatherMapView.swift,WeatherMapViewModel.swift,MapLayerCoordinator.swift}
      WeatherDetails/
      Alerts/
      Locations/
      Settings/
    Resources/{Assets.xcassets,Fixtures/}
  StormWatchTests/
  StormWatchUITests/
```

Adjust file names only when justified by project conventions. Do not duplicate API schemas in ad hoc view-specific models.

## 4. Tests — minimum required

- Decode all contract fixture variants into Swift types; failure is explicit for malformed required fields.
- Mock and live API clients conform to one protocol; dependency injection switches mode without view edits.
- CLLocation authorization flows: allowed, denied, restricted, not determined, location timeout, simulator fallback.
- GPS position and manually chosen position are visually distinct when appropriate.
- Map overlays: correct coordinate bounds and layer ordering; multipolygon and point hazards render; toggles and opacity work.
- Frame timeline: only available timestamps, correct time display and stale-source labeling.
- Fog visibility details have unit formatting, handling of nil visibility and empty forecasts.
- Network errors: offline, 401/403 (if applicable), 429, 503, malformed responses, expired tile access, empty data.
- UI accessibility: controls labelled, large text and voice-over navigation for critical hazard summaries.
- Simulator build and tests run in `ios-ci`; document real-device tests separately.

## 5. Acceptance criteria / definition of done

- [ ] SwiftUI app launches on supported iOS simulator.
- [ ] Core Location and manual selection both work; permission denial is handled gracefully.
- [ ] MapLibre map displays basemap, center marker, radius and weather layer controls.
- [ ] Satellite, radar and warning overlays render with contract-compliant test data.
- [ ] Timeline shows actual frame timestamps; missing, stale and unsupported data is explicitly labelled.
- [ ] Hazard details preserve source and official severity.
- [ ] Weather summary and fog/visibility view work in mock and staging modes.
- [ ] API integration requires no weather-provider credentials in the app.
- [ ] Unit/UI tests and Xcode simulator build pass; errors and setup are documented.
- [ ] No changes made in Agent 1/3-owned source directories.

## 6. PR and handoff protocol

Deliver reviewed increments: `ios-scaffold`, `map-location`, `weather-layers`, `weather-dashboard`, `staging-integration`. Each PR includes build/test evidence, screenshots of actual simulator UI (if accessible), contract version, and known data/provider limitations. Raise contract changes via Agent 1; raise imagery/format questions via Agent 3.

**Out of scope:** Android, backend development, direct weather source integration, production push infrastructure, continuous GPS monitoring, real-time nowcasting or invented weather predictions.
