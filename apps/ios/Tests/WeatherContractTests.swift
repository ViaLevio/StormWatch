import Foundation
import Testing

#if SWIFT_PACKAGE
@testable import StormWatchCore
#else
@testable import StormWatch
#endif

enum WeatherFixtures {
    static func directory() throws -> URL {
        #if SWIFT_PACKAGE
        let root = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent()
            .deletingLastPathComponent()
            .deletingLastPathComponent()
            .deletingLastPathComponent()
        return root.appending(path: "contracts/examples", directoryHint: .isDirectory)
        #else
        return try #require(Bundle.main.resourceURL)
        #endif
    }

    static func data(_ name: String) throws -> Data {
        try Data(contentsOf: directory().appendingPathComponent(name))
    }

    static func decode<Value: Decodable>(_ type: Value.Type, _ name: String) throws -> Value {
        try WeatherJSON.decode(type, from: data(name))
    }
}

struct WeatherContractTests {
    @Test
    func testSharedWeatherFixturesDecodeAndPreserveSourceAndFreshness() throws {
        let current = try WeatherFixtures.decode(CurrentResponse.self, "current.json")
        #expect(current.observation?.temperatureC == 6)
        #expect(current.observation?.source.provider == "fixture")
        #expect(current.stale)

        let forecast = try WeatherFixtures.decode(ForecastResponse.self, "forecast.json")
        #expect(forecast.forecasts.first?.visibilityM == 300)
        #expect(forecast.forecasts.first?.temperatureC == nil)

        let summary = try WeatherFixtures.decode(SummaryResponse.self, "weather-summary.json")
        #expect(summary.partial)
        #expect(summary.stale)
        #expect(summary.unavailableSources == ["warning-fixture"])

        let hazards = try WeatherFixtures.decode(HazardResponse.self, "hazards.json")
        let fog = try #require(hazards.hazards.first { $0.type == .fog })
        #expect(fog.status == .forecast)
        #expect(fog.origin == .appGenerated)
        #expect(fog.endsAt == nil)

        let empty = try WeatherFixtures.decode(HazardResponse.self, "hazards-empty.json")
        #expect(empty.hazards.isEmpty)

        let warnings = try WeatherFixtures.decode(WarningResponse.self, "warnings.geojson")
        let warning = try #require(warnings.features.first)
        #expect(warning.properties.issuer == "Synthetic authority")
        #expect(warning.properties.authoritySeverity == "Severe")
        #expect(warning.properties.hazard.origin == .official)
        #expect(warning.properties.hazard.status == .active)
        guard case .polygon(let polygon) = warning.geometry else {
            Issue.record("Expected polygon geometry.")
            return
        }
        #expect(polygon.rings.first?.first?.longitude == 23.1)
        #expect(polygon.rings.first?.first?.latitude == 42.5)

        let layers = try WeatherFixtures.decode(LayerResponse.self, "weather-layers.json")
        #expect(layers.layers.map(\.type) == [.satellite, .radar])
        let frames = try #require(layers.layers.first).frames
        #expect(frames.count == 2)
        #expect(frames.first?.bbox.west == 22)
        #expect(frames.first?.tileUrlTemplate != nil)
        #expect(frames.first?.observedAt != nil)
        #expect(frames.first?.validAt == nil)
    }

    @Test
    func testTimestampsAcceptFractionalSecondsAndOffsets() throws {
        let whole = try WeatherJSON.decode(Date.self, from: Data(#""2026-11-28T08:00:00Z""#.utf8))
        let fractional = try WeatherJSON.decode(Date.self, from: Data(#""2026-11-28T10:00:00.125+02:00""#.utf8))
        #expect(abs(fractional.timeIntervalSince(whole) - 0.125) < 0.0001)
        #expect(throws: (any Error).self) { try WeatherJSON.decode(Date.self, from: Data(#""2026-11-28T08:00:00""#.utf8)) }
    }

    @Test
    func testRequiredNullableFieldsMustBePresent() throws {
        let missingObservation = Data(#"{"stale":false,"partial":false}"#.utf8)
        #expect(throws: (any Error).self) { try WeatherJSON.decode(CurrentResponse.self, from: missingObservation) }

        let nullObservation = Data(#"{"stale":false,"partial":false,"observation":null}"#.utf8)
        #expect(try WeatherJSON.decode(CurrentResponse.self, from: nullObservation).observation == nil)

        let data = try WeatherFixtures.data("hazards.json")
        let fixture = try #require(JSONSerialization.jsonObject(with: data) as? [String: Any])
        let hazards = try #require(fixture["hazards"] as? [[String: Any]])
        var hazard = try #require(hazards.first)
        hazard.removeValue(forKey: "endsAt")
        let missingEnd = try JSONSerialization.data(withJSONObject: hazard)
        #expect(throws: (any Error).self) { try WeatherJSON.decode(WeatherHazard.self, from: missingEnd) }
    }

    @Test
    func testPointMultiPolygonAndAntimeridianBounds() throws {
        let point = Data(#"{"type":"Point","coordinates":[23.3219,42.6977]}"#.utf8)
        guard case .point(let position) = try WeatherJSON.decode(WeatherGeometry.self, from: point) else {
            Issue.record("Expected point geometry.")
            return
        }
        #expect(position.longitude == 23.3219)
        #expect(position.latitude == 42.6977)

        let multi = Data(#"{"type":"MultiPolygon","coordinates":[[[[170,10],[175,10],[175,15],[170,10]]]]}"#.utf8)
        guard case .multiPolygon(let polygons) = try WeatherJSON.decode(WeatherGeometry.self, from: multi) else {
            Issue.record("Expected multipolygon geometry.")
            return
        }
        #expect(polygons.first?.rings.first?.count == 4)

        let bounds = try WeatherJSON.decode(WeatherBounds.self, from: Data("[170,10,-175,15]".utf8))
        #expect(bounds.west == 170)
        #expect(bounds.east == -175)

        let malformed = Data(#"{"type":"Point","coordinates":[23,100]}"#.utf8)
        #expect(throws: (any Error).self) { try WeatherJSON.decode(WeatherGeometry.self, from: malformed) }
    }
}
