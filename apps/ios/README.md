# StormWatch iOS

Open **Map** to pan, zoom, or rotate the MapLibre basemap. Touch and hold to
select a point, or move the crosshair and tap **Use Map Center**. The map
preferences menu also offers **Enter Coordinates**. The location button
requests access or recenters on the device. A blue dot marks the device
location and an orange dot marks a manually selected point.

Choose **Use Current Location** on first launch to grant foreground access.
When authorized, StormWatch requests a device fix on launch unless a manual
point is saved. Overview and Layers use the same selected coordinates. A
device fix and its accuracy remain in memory.

The map shows a 10, 25, 50, or 100 km search radius around the selected point.
The radius filters supported weather requests. It represents the search
area. StormWatch saves the selected radius, manually selected point, adjusted
map position, temperature units, and layer catalog visibility locally.
The basemap projects latitudes up to about 85° north or south. Weather
requests can still use a manually entered point beyond that range.

The app runs in demo mode by default and bundles the shared synthetic weather
fixtures. They cover the Sofia area. **Try Sofia Demo** explicitly selects that
sample location. Backend mode queries the configured StormWatch backend with
the device or manually entered coordinates.

## Dashboard and settings

**Overview** shows current conditions, short-term forecasts, and a separate
fog and visibility section. Visibility stays in meters. Observation time,
forecast validity, and source refresh time have separate labels. Official
warnings retain the issuing authority and severity. StormWatch estimates
appear separately as active hazards or future risks. These feeds may be
unavailable independently, depending on the configured backend.

Open **Settings** to name and save the selected coordinates, switch
measurement units, or change the shared search radius. Select a saved
location from Settings or Overview to use it throughout the app. To rename
a saved place, select it and choose **Rename Selected Location**. Use
**Edit** or swipe a row to remove it. Places and settings are stored on the
device. The radius and visibility retain metric units.

**Alert Preferences** saves an opt-in and hazard types locally for a future
notification release. The app does not send pushes or request notification
permission. Display text uses SwiftUI localization keys with an English
source catalog. Date and measurement formatting follows the device locale.

## Weather layers

After choosing a location, open **Map → Weather Layers**. Choose Radar,
Satellite, or a compatible forecast or visibility layer supplied by the
backend. Use the left and right frame buttons to move through the available
timestamps. The map shows UTC and distinguishes observation times from
forecast validity. The imagery picker displays one frame at a time, with
optional opacity adjustment.

The sheet has separate controls for official warnings and StormWatch hazards.
Tap a map feature or select a report from the sheet to see the provider,
timing, severity, and any official authority or distance supplied by the API.
MapLibre draws imagery below the vector weather layers. Unavailable,
unsupported, expired, and stale frame states stay visible in the timeline.

Mock mode includes four synthetic 256 px image tiles
for Sofia, georeferenced to XYZ z6/x36/y23. Their times and attribution come
from the shared layer catalog. Backend mode uses the actual HTTPS XYZ
templates supplied by the backend, including backend-relative paths and
configured local loopback endpoints. The example URLs remain unavailable in
backend mode. Live imagery availability depends on the staging catalog and
its authorized tile service.
The renderer overzooms RainViewer tiles above zoom 7 and EUMETSAT tiles
above zoom 8, matching the adapters' current defaults.

The offline basemap uses the Natural Earth 1:110m Admin 0 Countries dataset,
version 5.1.2, with source attributes reduced to country names. Natural Earth
publishes this data in the public domain. [Natural Earth terms](https://www.naturalearthdata.com/about/terms-of-use/) · [Source dataset](https://github.com/nvkelso/natural-earth-vector/blob/v5.1.2/geojson/ne_110m_admin_0_countries.geojson)

## Build and run

Use Xcode 16.2 or newer, an iOS Simulator runtime and XcodeGen 2.44.1.
The deployment target is iOS 17, and the project uses Swift 5 language mode.
The first Xcode build downloads the pinned MapLibre Native 7.1.0 package.
The app bundles the [MapLibre license](Resources/MapLibre-LICENSE.md).

From `apps/ios`, generate the project and open it, then run the StormWatch
scheme on an iOS Simulator.

```sh
xcodegen generate
open StormWatch.xcodeproj
```

For a command-line simulator build and test run, choose a device identifier
from `xcrun simctl list devices available`. If the active developer directory
points to the standalone Command Line Tools, select the installed Xcode for
the current shell.

```sh
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
```

The StormWatch scheme runs unit tests and UI coverage for the Sofia demo,
Overview and Layers, saved map selection and radius, and the map timeline
and warning details. It also covers dashboard visibility and saved settings.

```sh
xcodebuild -project StormWatch.xcodeproj -scheme StormWatch -destination 'generic/platform=iOS Simulator' CODE_SIGNING_ALLOWED=NO build
xcodebuild -project StormWatch.xcodeproj -scheme StormWatch -destination 'platform=iOS Simulator,id=<device-id>' CODE_SIGNING_ALLOWED=NO test
```

For a simulator location check, choose a simulated coordinate in Xcode or set
one on the booted Simulator with `xcrun simctl location booted set 42.6977,23.3219`.
Grant location access in the app and verify the coordinates in Map, Overview,
and Layers. On Map, check the blue device dot and accuracy text. Test the manual
path by denying access, selecting a point on the map, and relaunching the app
to verify the selection and radius.

On macOS 14 or newer with Xcode selected, run the same contract, networking
and state tests against the checked-out fixtures with Swift Package Manager.

```sh
swift test --enable-swift-testing --disable-xctest
```

## Run against a StormWatch backend

Select the **StormWatch-Staging** scheme in Xcode. Its Run action sets
`STORMWATCH_MODE=staging` and defaults `STORMWATCH_API_URL` to
`http://127.0.0.1:8000`. Set the URL to the environment supplied by the
backend owner. Use an HTTPS origin for staging. Add a base path if the
deployment requires it and omit the `/api/v1` suffix. Simulator development
also accepts loopback HTTP. The weather routes use the public v1 contract.

To start the repository backend with shared synthetic fixtures, run from
the repository root with live adapters disabled.

```sh
uv sync --project backend --locked
STORMWATCH_LIVE_FORECASTS=0 STORMWATCH_LIVE_HAZARD_MAP=0 \
  uv run --project backend uvicorn stormwatch.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

With the app already installed on the booted simulator, use this command
to select the same configuration without Xcode.

```sh
SIMCTL_CHILD_STORMWATCH_MODE=staging \
  SIMCTL_CHILD_STORMWATCH_API_URL=http://127.0.0.1:8000 \
  xcrun simctl launch --terminate-running-process booted org.stormwatch.app
```

The app surfaces the attribution supplied by the backend, including the
synthetic fixture label. A temporary network failure, rate limit, or
service outage can reuse the last successful in-memory response for the
same screen and query when it was fetched within 30 minutes. The screen
shows the fetch time, error and retry action. Authorization and decoding
failures clear that fallback. A changed location or radius starts a new
request. Map imagery retains its own coverage and expiry checks.

### Verify the staging handoff

Run the typed Swift probe from the repository root with Xcode selected.
It decodes `current`, `forecast`, `summary`, `hazards`, `warnings`,
`hazards/{id}` and `layers` using the app's models. Run it at a location
where the backend owner expects coverage, then repeat outside that area.
An empty or partial response can be valid. The local fixture baseline
uses Sofia for coverage and London for the empty case.

```sh
apps/ios/Tools/check-backend.sh http://127.0.0.1:8000 42.6977 23.3219
apps/ios/Tools/check-backend.sh http://127.0.0.1:8000 51.5 -0.13
```

Once the backend is serving approved imagery descriptors, append
`--tiles` with the authorized staging URL. The probe requests one XYZ
tile per compatible layer and checks that it decodes as an image. Open
Map on Simulator and step through the radar and satellite frames to
check geographic alignment, timestamps and attribution. The stock
fixture backend contains placeholder tile URLs. The loopback-only
harness below serves synthetic XYZ tiles alongside the real fixture API.

```sh
uv run --project backend uvicorn fixture_backend:app --app-dir apps/ios/Tools \
  --host 127.0.0.1 --port 18086 --no-access-log
```

In another terminal, from the repository root, replace `<device-id>`
with an installed iPhone Simulator identifier.

```sh
apps/ios/Tools/check-backend.sh http://127.0.0.1:18086 42.6977 23.3219 --tiles
TEST_RUNNER_STORMWATCH_TEST_BACKEND_URL=http://127.0.0.1:18086 \
  xcodebuild -project apps/ios/StormWatch.xcodeproj -scheme StormWatch \
  -destination 'platform=iOS Simulator,id=<device-id>' -parallel-testing-enabled NO \
  -only-testing:StormWatchUITests/StormWatchBackendTests CODE_SIGNING_ALLOWED=NO test
```

This opt-in test exercises the app's real HTTP path. It forces a `429`,
checks that cached conditions remain visible, verifies that MapLibre
requests the selected radar frame as XYZ images, and selects an expired
frame. iOS CI starts the loopback fixture harness before running the
Simulator suite with synthetic weather.

### Device setup and troubleshooting

- **Simulator destination** — Select full Xcode with `DEVELOPER_DIR`
  and install an iOS runtime in Xcode. Use `xcrun simctl list devices available`
  to find the identifier.
- **Signing and permissions on iPhone** — In Signing & Capabilities,
  choose your development team for the app and an available bundle
  identifier. Connect and trust the iPhone, then enable Developer Mode if
  iOS prompts you. Run the scheme from Xcode using the supplied HTTPS
  staging URL. Check **Use Current Location**, approximate location,
  denial with manual selection, and the map/overview result for the same point.
- **Weather service unreachable** — Check the chosen scheme, URL and `/ready`.
  On a physical iPhone, `127.0.0.1` refers to the phone. Use the HTTPS
  staging URL for device testing. A `401` or `403` requires access from the
  staging owner. A `429` or `503` can be retried after access recovers.
- **Imagery unavailable** — Check whether `/weather/layers` advertises a
  supported XYZ template, coverage for the selected location, an eligible
  frame timestamp and a valid expiry. Refresh from the Map's Weather Layers
  sheet. With only live forecasts enabled, the backend returns an empty
  partial imagery catalog. The forecast-only service also returns `404` for
  individual hazard detail. The dashboard can display the report supplied by
  the hazards list. Full staging verification requires a deployment that
  serves approved imagery and report details.

### Agent 2 handoff status

The 2026-11-29 run passed 55 tests on an iPhone 18 Pro Simulator with iOS 27.2.
The v1 probe decoded the seven weather routes used for iOS integration against
the local StormWatch fixture backend (contract version 0.1.0). The loopback
harness served decodable radar and satellite PNGs, and the Simulator rendered
synthetic radar and showed the expired-frame and rate-limit states.

A live-enabled local backend returned 24 Open-Meteo forecast entries. At the
fixed Sofia test point, the catalog exposed 12 RainViewer radar frames and
seven Meteosat GeoColour frames. The probe decoded a 256 × 256 XYZ image from
each provider. The Simulator selected both layers and displayed their
observation times and attribution.

To reproduce the local provider preview, start the backend with
`STORMWATCH_LIVE_FORECASTS=1` and `STORMWATCH_LIVE_GEOCOLOUR=1`. Add
`STORMWATCH_LOCAL_RADAR=1` for the documented personal or educational radar
preview. Repeat the probe with `--tiles` and select each layer from the Map.
[Provider setup](../web/README.md)

Deployment verification still requires Agent 1's hosted staging URL.
Physical-device verification requires a connected iPhone and a signed
development build.
