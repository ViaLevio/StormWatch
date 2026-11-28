import XCTest

final class StormWatchDashboardTests: XCTestCase {
    @MainActor
    func testDemoIdentifiesVisibilityAndSeparatesForecastHazardsFromOfficialWarnings() {
        continueAfterFailure = false
        let app = launch()
        let demo = app.buttons["Try Sofia Demo"]
        XCTAssertTrue(demo.waitForExistence(timeout: 10))
        demo.tap()

        reveal(app.staticTexts["Fog and visibility"], in: app)
        XCTAssertTrue(app.staticTexts["Observed visibility unavailable"].exists)
        let visibility = identified("dashboard-forecast-visibility", in: app)
        reveal(visibility, in: app)
        XCTAssertEqual(visibility.label, "Forecast visibility")
        XCTAssertEqual(visibility.value as? String, "300 meters")
        XCTAssertTrue(app.staticTexts["Last updated"].exists)
        capture("StormWatch B4 Dashboard Visibility", in: app)

        reveal(app.staticTexts["Official warnings"], in: app)
        XCTAssertTrue(identified("dashboard-warning-warning-1", in: app).exists)
        reveal(app.staticTexts["Future StormWatch risks"], in: app)
        let fog = identified("dashboard-hazard-fog-1", in: app)
        reveal(fog, in: app)
        fog.tap()
        XCTAssertTrue(app.navigationBars["Hazard details"].waitForExistence(timeout: 5))
        let fogVisibility = identified("hazard-visibility", in: app)
        XCTAssertTrue(fogVisibility.waitForExistence(timeout: 5))
        XCTAssertEqual(fogVisibility.value as? String, "300 meters")
    }

    @MainActor
    func testOfficialWarningRemainsReachableAtLargestDynamicTypeSize() {
        continueAfterFailure = false
        let app = launch(additionalArguments: ["-UIPreferredContentSizeCategoryName", "UICTContentSizeCategoryAccessibilityXXXL"])
        let demo = app.buttons["Try Sofia Demo"]
        reveal(demo, in: app)
        demo.tap()

        let warning = identified("dashboard-warning-warning-1", in: app)
        reveal(warning, in: app)
        warning.tap()
        XCTAssertTrue(app.navigationBars["Official warning"].waitForExistence(timeout: 5))
        let severity = identified("warning-authority-severity", in: app)
        for _ in 0..<4 where !severity.exists { app.swipeUp() }
        XCTAssertTrue(severity.exists)
        XCTAssertTrue(severity.label.contains("Severe"))
    }

    @MainActor
    func testSavedLocationAndAlertChoicesSurviveRelaunch() {
        continueAfterFailure = false
        let app = launch()
        app.buttons["Enter Coordinates"].tap()
        let latitude = app.textFields["Latitude"]
        XCTAssertTrue(latitude.waitForExistence(timeout: 5))
        latitude.tap()
        latitude.typeText("42.6977")
        let longitude = app.textFields["Longitude"]
        longitude.tap()
        longitude.typeText("23.3219")
        app.buttons["Use Location"].tap()

        app.tabBars.buttons["Settings"].tap()
        let save = app.buttons.matching(NSPredicate(format: "label ENDSWITH %@", "Selected Location")).firstMatch
        XCTAssertTrue(save.waitForExistence(timeout: 5))
        save.tap()
        let name = app.textFields["Location name"]
        XCTAssertTrue(name.waitForExistence(timeout: 5))
        if name.value as? String != "B4 Test Place" {
            name.tap()
            name.typeText("B4 Test Place")
        }
        app.buttons["Save"].tap()
        capture("StormWatch B4 Settings", in: app)
        app.buttons["temperature-units"].tap()
        app.buttons["Imperial (Fahrenheit)"].tap()
        app.buttons["settings-search-radius"].tap()
        app.buttons["50 km"].tap()
        app.buttons["Alert Preferences"].tap()
        XCTAssertTrue(app.staticTexts["Push notifications are planned for a later milestone."].exists)
        let alerts = app.switches["alert-preference-enabled"]
        enable(alerts, in: app)
        let fog = app.switches["alert-hazard-FOG"]
        enable(fog, in: app)

        app.terminate()
        app.launch()
        app.tabBars.buttons["Settings"].tap()
        XCTAssertTrue(labelAndValue(app.buttons["temperature-units"]).contains("Fahrenheit"))
        XCTAssertTrue(labelAndValue(app.buttons["settings-search-radius"]).contains("50 km"))
        app.buttons["Alert Preferences"].tap()
        XCTAssertEqual(alerts.value as? String, "1")
        XCTAssertEqual(fog.value as? String, "1")
        app.navigationBars.buttons.firstMatch.tap()
        app.tabBars.buttons["Overview"].tap()
        let demo = app.buttons["Try Sofia Demo"]
        reveal(demo, in: app)
        demo.tap()
        XCTAssertTrue(app.staticTexts["Sofia demo location"].waitForExistence(timeout: 5))

        app.tabBars.buttons["Settings"].tap()
        let saved = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "B4 Test Place")).firstMatch
        XCTAssertTrue(saved.exists)
        saved.tap()
        XCTAssertTrue(app.tabBars.buttons["Overview"].isSelected)
        XCTAssertTrue(app.staticTexts["B4 Test Place"].waitForExistence(timeout: 5))
    }

    @MainActor
    private func enable(_ toggle: XCUIElement, in app: XCUIApplication, file: StaticString = #filePath, line: UInt = #line) {
        reveal(toggle, in: app, file: file, line: line)
        XCTAssertTrue(toggle.isEnabled, file: file, line: line)
        if toggle.value as? String == "0" {
            toggle.coordinate(withNormalizedOffset: CGVector(dx: 0.94, dy: 0.5)).tap()
        }
        XCTAssertEqual(toggle.value as? String, "1", file: file, line: line)
    }

    @MainActor
    private func identified(_ identifier: String, in app: XCUIApplication) -> XCUIElement {
        app.descendants(matching: .any).matching(identifier: identifier).firstMatch
    }

    @MainActor
    private func labelAndValue(_ element: XCUIElement) -> String {
        [element.label, element.value as? String ?? ""].joined(separator: " ")
    }

    @MainActor
    private func capture(_ name: String, in app: XCUIApplication) {
        let attachment = XCTAttachment(screenshot: app.screenshot())
        attachment.name = name
        attachment.lifetime = .keepAlways
        add(attachment)
    }

    @MainActor
    private func launch(additionalArguments: [String] = []) -> XCUIApplication {
        let app = XCUIApplication()
        app.launchArguments = ["-AppleLanguages", "(en)", "-AppleLocale", "en_US"] + additionalArguments
        app.launchEnvironment["STORMWATCH_MODE"] = "mock"
        app.launch()
        return app
    }

    @MainActor
    private func reveal(_ element: XCUIElement, in app: XCUIApplication, file: StaticString = #filePath, line: UInt = #line) {
        for _ in 0..<8 where !element.exists || !element.isHittable { app.swipeUp() }
        XCTAssertTrue(element.exists, file: file, line: line)
    }
}
