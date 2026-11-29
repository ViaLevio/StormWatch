import XCTest

final class StormWatchBackendTests: XCTestCase {
    @MainActor
    func testLoopbackBackendRendersXYZAndKeepsWeatherWhenRateLimited() async throws {
        guard let configuredURL = ProcessInfo.processInfo.environment["STORMWATCH_TEST_BACKEND_URL"] else {
            throw XCTSkip("Set STORMWATCH_TEST_BACKEND_URL to run the opt-in loopback integration.")
        }
        continueAfterFailure = false
        let backend = try XCTUnwrap(URL(string: configuredURL))
        guard backend.scheme == "http", backend.host == "127.0.0.1" else {
            throw XCTSkip("The integration harness expects a loopback HTTP URL.")
        }
        try await setSummaryStatus(200, at: backend)

        let app = XCUIApplication()
        app.launchArguments = ["-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
        app.launchEnvironment["STORMWATCH_MODE"] = "staging"
        app.launchEnvironment["STORMWATCH_API_URL"] = configuredURL
        app.launch()
        let entry = app.buttons["Enter Coordinates"]
        XCTAssertTrue(entry.waitForExistence(timeout: 10))
        entry.tap()
        let latitude = app.textFields["Latitude"]
        XCTAssertTrue(latitude.waitForExistence(timeout: 5))
        latitude.tap()
        latitude.typeText("42.6977")
        let longitude = app.textFields["Longitude"]
        longitude.tap()
        longitude.typeText("23.3219")
        app.buttons["Use Location"].tap()

        let attribution = app.staticTexts["StormWatch synthetic fixture"].firstMatch
        _ = try XCTUnwrap(attribution.waitForExistence(timeout: 10) ? attribution : nil,
                          "Expected the loopback backend’s weather attribution.")
        XCTAssertFalse(app.buttons["Try Sofia Demo"].exists)

        try await setSummaryStatus(429, at: backend)
        app.buttons["Refresh Weather"].tap()
        let cached = app.descendants(matching: .any).matching(identifier: "cached-weather").firstMatch
        XCTAssertTrue(cached.waitForExistence(timeout: 10))
        XCTAssertTrue(app.staticTexts["The weather service is busy. Try again in a moment."].exists)
        capture("StormWatch B5 Cached Weather", in: app)
        try await setSummaryStatus(200, at: backend)

        let countBefore = try await tileCount(at: backend)
        app.tabBars.buttons["Map"].tap()
        app.buttons["Weather Layers"].tap()
        let radar = app.buttons["map-imagery-radar"]
        XCTAssertTrue(radar.waitForExistence(timeout: 10), app.debugDescription)
        radar.tap()
        app.buttons["Done"].tap()
        let frame = app.staticTexts["weather-frame-time"]
        XCTAssertTrue(frame.waitForExistence(timeout: 10))
        XCTAssertTrue(frame.label.contains("8:45"))
        let grew = try await waitForTiles(after: countBefore, at: backend)
        guard grew else {
            XCTFail("The map did not request the latest radar tiles.")
            return
        }
        XCTAssertFalse(app.descendants(matching: .any).matching(identifier: "imagery-status").firstMatch.exists)
        capture("StormWatch B5 Loopback XYZ", in: app)

        app.buttons["Previous frame"].tap()
        let expiredNotice = app.descendants(matching: .any).matching(identifier: "imagery-status")
            .matching(NSPredicate(format: "label CONTAINS %@", "Imagery access expired")).firstMatch
        XCTAssertTrue(expiredNotice.waitForExistence(timeout: 5), app.debugDescription)
    }

    private func setSummaryStatus(_ status: Int, at url: URL) async throws {
        var request = URLRequest(url: url.appending(path: "verification/summary/\(status)"), timeoutInterval: 5)
        request.httpMethod = "POST"
        let (_, response) = try await URLSession.shared.data(for: request)
        XCTAssertEqual((response as? HTTPURLResponse)?.statusCode, 204)
    }

    private func tileCount(at url: URL) async throws -> Int {
        struct Status: Decodable { let tileCounts: [String: Int] }
        let (data, _) = try await URLSession.shared.data(from: url.appending(path: "verification/status"))
        return try JSONDecoder().decode(Status.self, from: data).tileCounts["radar-1", default: 0]
    }

    private func waitForTiles(after previous: Int, at url: URL) async throws -> Bool {
        for _ in 0..<20 {
            if try await tileCount(at: url) > previous { return true }
            try await Task.sleep(for: .milliseconds(250))
        }
        return false
    }

    @MainActor
    private func capture(_ name: String, in app: XCUIApplication) {
        let attachment = XCTAttachment(screenshot: app.screenshot())
        attachment.name = name
        attachment.lifetime = .keepAlways
        add(attachment)
    }
}
