import XCTest

final class StormWatchWeatherLayersTests: XCTestCase {
    @MainActor
    func testMapStepsThroughCatalogFramesAndOpensAnAttributedWarning() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchArguments = ["-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
        app.launchEnvironment["STORMWATCH_MODE"] = "mock"
        app.launch()
        app.buttons["Try Sofia Demo"].tap()
        app.tabBars.buttons["Map"].tap()

        app.buttons["Weather Layers"].tap()
        let radar = app.buttons["map-imagery-radar"]
        XCTAssertTrue(radar.waitForExistence(timeout: 10), app.debugDescription)
        radar.tap()
        app.buttons["Done"].tap()

        let frameTime = app.staticTexts["weather-frame-time"]
        XCTAssertTrue(frameTime.waitForExistence(timeout: 5))
        XCTAssertTrue(frameTime.label.contains("8:45"), frameTime.label)
        XCTAssertTrue(frameTime.label.contains("Observed"))
        XCTAssertTrue(frameTime.label.contains("UTC"))
        let previous = app.buttons["Previous frame"]
        previous.tap()
        XCTAssertTrue(frameTime.label.contains("8:30"), frameTime.label)
        XCTAssertFalse(previous.isEnabled)
        app.buttons["Next frame"].tap()
        XCTAssertTrue(frameTime.label.contains("8:45"), frameTime.label)
        XCTAssertFalse(app.buttons["Next frame"].isEnabled)
        XCTAssertFalse(app.descendants(matching: .any).matching(identifier: "imagery-status").firstMatch.exists)

        capture("StormWatch Radar and Weather Reports", app: app)

        XCTAssertTrue(app.staticTexts["Official warnings"].exists)
        // The fixture warning covers the point just southeast of the Sofia map center.
        let map = app.descendants(matching: .any).matching(identifier: "stormwatch-native-map").firstMatch
        XCTAssertTrue(map.exists)
        map.coordinate(withNormalizedOffset: CGVector(dx: 0.53, dy: 0.55)).tap()

        XCTAssertTrue(app.navigationBars["Official warning"].waitForExistence(timeout: 5), app.debugDescription)
        XCTAssertTrue(app.descendants(matching: .any).matching(
            NSPredicate(format: "label CONTAINS %@", "Synthetic authority")
        ).firstMatch.exists)
        XCTAssertTrue(app.descendants(matching: .any).matching(
            NSPredicate(format: "label CONTAINS %@", "Severe")
        ).firstMatch.exists)

        app.buttons["Done"].tap()
        app.buttons["Weather Layers"].tap()
        app.buttons["map-imagery-satellite"].tap()
        app.buttons["Done"].tap()
        XCTAssertTrue(app.staticTexts["Satellite"].waitForExistence(timeout: 5))
        XCTAssertTrue(frameTime.label.contains("8:45"), frameTime.label)
        capture("StormWatch Satellite and Weather Reports", app: app)
    }

    @MainActor
    private func capture(_ name: String, app: XCUIApplication) {
        let screenshot = XCTAttachment(screenshot: app.screenshot())
        screenshot.name = name
        screenshot.lifetime = .keepAlways
        add(screenshot)
    }
}
