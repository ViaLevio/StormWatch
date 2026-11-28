// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "StormWatchCore",
    platforms: [.macOS(.v14), .iOS(.v17)],
    targets: [
        .target(name: "StormWatchCore", path: "Sources/Core"),
        .testTarget(name: "StormWatchTests", dependencies: ["StormWatchCore"], path: "Tests")
    ],
    swiftLanguageModes: [.v5]
)
