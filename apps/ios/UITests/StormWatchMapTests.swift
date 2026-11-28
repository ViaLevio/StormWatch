import CoreLocation
import XCTest

final class StormWatchMapTests: XCTestCase {
    @MainActor
    func testGrantingLocationAccessShowsTheDeviceFixOnTheMap() {
        continueAfterFailure = false
        let app = launchMap()
        let fix = CLLocation(
            coordinate: CLLocationCoordinate2D(latitude: 42.6977, longitude: 23.3219),
            altitude: 550, horizontalAccuracy: 15, verticalAccuracy: 20, timestamp: .now
        )
        XCUIDevice.shared.location = XCUILocation(location: fix)
        defer { XCUIDevice.shared.location = nil }

        app.buttons["Recenter on current location"].tap()
        let grant = XCUIApplication(bundleIdentifier: "com.apple.springboard").buttons["Allow While Using App"]
        XCTAssertTrue(grant.waitForExistence(timeout: 10))
        grant.tap()

        XCTAssertTrue(app.staticTexts["Current location"].waitForExistence(timeout: 20))
        XCTAssertTrue(app.staticTexts["map-selected-coordinates"].label.contains("42.698"))
        XCTAssertTrue(app.staticTexts.containing(NSPredicate(format: "label BEGINSWITH %@", "Device accuracy")).firstMatch.exists)
    }

    @MainActor
    func testMapSelectionAndRadiusSurviveRelaunch() {
        continueAfterFailure = false
        let app = launchMap()

        app.buttons["Recenter on current location"].tap()
        let denial = XCUIApplication(bundleIdentifier: "com.apple.springboard").buttons
            .matching(NSPredicate(format: "label ENDSWITH %@", "Allow")).firstMatch
        XCTAssertTrue(denial.waitForExistence(timeout: 10))
        denial.tap()
        XCTAssertTrue(app.staticTexts.containing(NSPredicate(format: "label BEGINSWITH %@", "Location access is off")).firstMatch.waitForExistence(timeout: 5))

        let selectCenter = app.buttons["select-map-center"]
        XCTAssertTrue(selectCenter.waitForExistence(timeout: 10))
        let enabled = NSPredicate(format: "enabled == true")
        expectation(for: enabled, evaluatedWith: selectCenter)
        waitForExpectations(timeout: 10)
        selectCenter.tap()

        XCTAssertTrue(app.staticTexts["Selected location"].waitForExistence(timeout: 5))
        let coordinates = app.staticTexts["map-selected-coordinates"]
        XCTAssertTrue(coordinates.exists)
        let selectedCoordinates = coordinates.label

        let radius = app.buttons["map-search-radius"]
        let desiredRadius = radius.label.contains("50") ? "100 km" : "50 km"
        radius.tap()
        app.buttons[desiredRadius].tap()
        XCTAssertTrue(radius.label.contains(desiredRadius))

        let screenshot = XCTAttachment(screenshot: app.screenshot())
        screenshot.name = "StormWatch Map and Search Radius"
        screenshot.lifetime = .keepAlways
        add(screenshot)

        app.terminate()
        app.launch()
        app.tabBars.buttons["Map"].tap()
        XCTAssertTrue(coordinates.waitForExistence(timeout: 5))
        XCTAssertEqual(coordinates.label, selectedCoordinates)
        XCTAssertTrue(radius.label.contains(desiredRadius))
    }

    @MainActor
    private func launchMap() -> XCUIApplication {
        let app = XCUIApplication()
        app.launchArguments = ["-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
        app.launchEnvironment["STORMWATCH_MODE"] = "mock"
        app.resetAuthorizationStatus(for: .location)
        app.launch()
        app.tabBars.buttons["Map"].tap()
        return app
    }
}
