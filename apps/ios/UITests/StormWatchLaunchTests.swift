import XCTest

final class StormWatchLaunchTests: XCTestCase {
    @MainActor
    func testBundledDemoLoadsOverviewAndLayers() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchArguments = ["-AppleLanguages", "(en)"]
        app.launchEnvironment["STORMWATCH_MODE"] = "mock"
        app.launch()

        let demo = app.buttons["Try Sofia Demo"]
        XCTAssertTrue(demo.waitForExistence(timeout: 10))
        demo.tap()

        XCTAssertTrue(app.staticTexts["Sofia demo location"].waitForExistence(timeout: 5))
        XCTAssertTrue(app.staticTexts["Conditions"].waitForExistence(timeout: 5))
        XCTAssertTrue(app.staticTexts["StormWatch synthetic fixture"].firstMatch.waitForExistence(timeout: 5))

        app.tabBars.buttons["Layers"].tap()
        XCTAssertTrue(app.navigationBars["Weather layers"].waitForExistence(timeout: 5))
        XCTAssertTrue(app.staticTexts["Sofia demo location"].waitForExistence(timeout: 5))
        let observationTime = app.descendants(matching: .any)
            .matching(identifier: "layer-frame-observed-time").firstMatch
        XCTAssertTrue(observationTime.waitForExistence(timeout: 5), "Expected a labeled satellite observation time.")
    }
}
