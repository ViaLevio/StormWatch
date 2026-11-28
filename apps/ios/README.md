# StormWatch iOS

Choose **Use Current Location** on first launch to grant location access.
With permission already granted, StormWatch requests the device's location
on launch. Overview and Layers use the same selected coordinates. Choose
**Enter Coordinates** to set a location manually.

The app runs in demo mode by default and bundles the shared synthetic weather
fixtures. They cover the Sofia area. **Try Sofia Demo** explicitly selects that
sample location. Backend mode queries the configured StormWatch backend with
the device or manually entered coordinates. The layer catalog's example tile
URLs are placeholders.

## Build and run

Use Xcode 16.2 or newer, an iOS Simulator runtime and XcodeGen 2.44.1.
The deployment target is iOS 17, and the project uses Swift 5 language mode.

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

The StormWatch scheme runs the unit tests and a UI test that opens the Sofia
demo, loads the bundled fixtures, and checks Overview and Layers.

```sh
xcodebuild -project StormWatch.xcodeproj -scheme StormWatch -destination 'generic/platform=iOS Simulator' CODE_SIGNING_ALLOWED=NO build
xcodebuild -project StormWatch.xcodeproj -scheme StormWatch -destination 'platform=iOS Simulator,id=<device-id>' CODE_SIGNING_ALLOWED=NO test
```

For a simulator location check, choose a simulated coordinate in Xcode or set
one on the booted Simulator with `xcrun simctl location booted set 42.6977,23.3219`.
Grant location access in the app and verify that both tabs show the coordinates.
Test the manual path by denying location permission and entering coordinates.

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
