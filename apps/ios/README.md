# StormWatch iOS

Requires Xcode 16.2 or newer, an iOS Simulator runtime and XcodeGen 2.44.1.
The target supports iOS 17 and uses Swift 5 language mode.

```sh
xcodegen generate
xcodebuild -project StormWatch.xcodeproj -scheme StormWatch -destination 'generic/platform=iOS Simulator' CODE_SIGNING_ALLOWED=NO build
```

Agent 2 adds MapLibre Native and the app feature code against the shared contracts.
