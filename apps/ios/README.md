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

## Connect to a StormWatch backend

In Xcode, edit the StormWatch scheme and add these environment variables under
**Run → Arguments**. Use an HTTPS backend origin or a loopback HTTP address
for local simulator development. Leave the `/api/v1` suffix off the URL.

| Variable | Example |
| --- | --- |
| `STORMWATCH_MODE` | `staging` |
| `STORMWATCH_API_URL` | `http://localhost:8000` |

To start the backend with synthetic fixtures, run this from the repository root.

```sh
uv sync --project backend --locked
uv run --project backend uvicorn stormwatch.main:app --no-access-log
```

Backend mode uses the v1 weather endpoints and displays the source attribution
supplied by the server. The local backend also serves synthetic data. If the
app has already been installed in the booted simulator, the same configuration
can be passed at launch.

```sh
SIMCTL_CHILD_STORMWATCH_MODE=staging \
  SIMCTL_CHILD_STORMWATCH_API_URL=http://localhost:8000 \
  xcrun simctl launch --terminate-running-process booted org.stormwatch.app
```
