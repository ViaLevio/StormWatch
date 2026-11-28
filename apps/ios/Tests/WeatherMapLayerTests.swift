import Foundation
import Testing

#if SWIFT_PACKAGE
@testable import StormWatchCore
#else
@testable import StormWatch
#endif

struct WeatherMapLayerTests {
    @Test
    func timelineUsesTheActualObservedAndForecastTimesInOrder() throws {
        let layer = try decodeLayer(frames: [
            #"{"observedAt":"2026-11-28T08:45:00Z","id":"new"}"#,
            #"{"validAt":"2026-11-28T08:30:00Z","id":"forecast"}"#,
            #"{"id":"unknown"}"#
        ])

        let timeline = WeatherLayerTimeline(layer: layer)
        #expect(timeline.frames.map(\.id) == ["forecast", "new"])
        #expect(timeline.frames.map(\.kind) == [.forecast, .observed])
        #expect(timeline.frames.first?.time.timeIntervalSince1970 == 1_795_854_600)
        #expect(timeline.frames.last?.time.timeIntervalSince(timeline.frames[0].time) == 900)
    }

    @Test
    func repositoryBuildsTimelineFromTheSharedCatalog() async throws {
        let client = MockWeatherAPIClient(fixtureDirectory: try WeatherFixtures.directory())
        let catalog = try await WeatherLayerRepository(client: client).catalog(at: .sofia)
        #expect(catalog.layers.map(\.id) == ["satellite", "radar"])
        #expect(catalog.layers.first?.frames.map(\.id) == ["satellite-0", "satellite-1"])
    }

    @Test
    func onlyMockModeCanRenderBundledFixtureTile() throws {
        let catalog = try WeatherFixtures.decode(LayerResponse.self, "weather-layers.json")
        let frame = try #require(catalog.layers.first?.frames.first)
        let now = Date(timeIntervalSince1970: 1_795_855_000)
        let offline = RasterFrameResolver(isDemo: true, backendURL: nil)
        guard case .available(.bundled(let name, let bounds)) = offline.resolve(frame, at: .sofia, now: now) else {
            Issue.record("Expected a local georeferenced tile for the mock catalog.")
            return
        }
        #expect(name == "satellite-0")
        #expect(bounds.west == 22.5)
        #expect(bounds.contains(.sofia))
        let staging = RasterFrameResolver(isDemo: false, backendURL: URL(string: "https://stormwatch.example"))
        #expect(staging.resolve(frame, at: .sofia, now: now) == .unavailable)
    }

    @Test
    func enforcesXYZFormatBoundsAndExpiry() throws {
        let now = Date(timeIntervalSince1970: 1_795_855_000)
        let resolver = RasterFrameResolver(isDemo: false, backendURL: URL(string: "https://stormwatch.example"))
        let valid = try decodeLayer(frames: [#"{"tileUrlTemplate":"/tiles/{z}/{x}/{y}.png","validAt":"2026-11-28T08:30:00Z"}"#]).frames[0]
        guard case .available(.xyz(let url, _, _)) = resolver.resolve(valid, at: .sofia, now: now) else {
            Issue.record("Expected the backend-relative URL to resolve as an XYZ template.")
            return
        }
        #expect(url == "https://stormwatch.example/tiles/{z}/{x}/{y}.png")
        let abroad = WeatherLocation(latitude: 52, longitude: 11)
        #expect(resolver.resolve(valid, at: abroad, now: now) == .uncovered)

        let expired = try decodeLayer(frames: [#"{"expiresAt":"2026-11-28T08:30:00Z"}"#]).frames[0]
        #expect(resolver.resolve(expired, at: .sofia, now: now) == .expired)
        let unsupported = try decodeLayer(frames: [#"{"crs":"EPSG:4326"}"#]).frames[0]
        #expect(resolver.resolve(unsupported, at: .sofia, now: now) == .unsupported)
        let unsafe = try decodeLayer(frames: [#"{"tileUrlTemplate":"https://user@tiles.example/{z}/{x}/{y}.png"}"#]).frames[0]
        #expect(resolver.resolve(unsafe, at: .sofia, now: now) == .unsupported)
    }

    @Test
    func usesThePublishedAdapterZoomCeilingsForOverzoom() throws {
        let resolver = RasterFrameResolver(isDemo: false, backendURL: nil)
        for (provider, expected) in [("RainViewer", 7), ("EUMETSAT", 8)] {
            let override = """
                {"source":{"provider":"\(provider)","product":"Test","attribution":"Test",
                "retrievedAt":"2026-11-28T09:00:00Z"}}
                """
            let frame = try decodeLayer(frames: [override]).frames[0]
            guard case .available(.xyz(_, _, let maximumZoom)) = resolver.resolve(frame, at: .sofia, now: .now) else {
                Issue.record("Expected a tile-backed frame.")
                continue
            }
            #expect(maximumZoom == expected)
        }
    }

    @Test
    func vectorFeedNoticeDistinguishesIncompleteAndUnavailableReports() throws {
        let complete = try MapWeatherFeed(features: [], stale: false, partial: false)
        let incomplete = try MapWeatherFeed(features: [], stale: false, partial: true)
        #expect(MapWeatherReportNotice(state: .loaded(complete)) == nil)
        #expect(MapWeatherReportNotice(state: .loaded(incomplete)) == .incomplete)
        #expect(MapWeatherReportNotice(state: .failed("Unavailable")) == .unavailable)
        #expect(MapWeatherReportNotice(state: .loading) == .loading)
    }

    @Test
    func splitsRasterCoverageAcrossTheAntimeridian() throws {
        let bounds = try WeatherJSON.decode(WeatherBounds.self, from: Data("[170,5,-175,20]".utf8))
        #expect(bounds.contains(WeatherLocation(latitude: 10, longitude: -178)))
        #expect(!bounds.contains(WeatherLocation(latitude: 10, longitude: 0)))
        #expect(bounds.segments.map(\.west) == [170, -180])
        #expect(bounds.segments.map(\.east) == [180, -175])
    }

    @Test
    func vectorEncodingKeepsWarningGeometryAndLongitudeFirst() throws {
        let response = try WeatherFixtures.decode(WarningResponse.self, "warnings.geojson")
        let warning = try #require(response.features.first)
        let feed = try MapWeatherFeed(features: [.warning(warning)], stale: true, partial: false)
        let collection = try #require(JSONSerialization.jsonObject(with: feed.geometries) as? [String: Any])
        let features = try #require(collection["features"] as? [[String: Any]])
        let feature = try #require(features.first)
        let properties = try #require(feature["properties"] as? [String: String])
        let geometry = try #require(feature["geometry"] as? [String: Any])
        let coordinates = try #require(geometry["coordinates"] as? [[[Double]]])

        #expect(properties["id"] == "warning:warning-1")
        #expect(coordinates[0][0] == [23.1, 42.5])
        #expect(feed.stale)
        #expect(feed.features.first?.officialWarning?.issuer == "Synthetic authority")
    }

    @Test
    func vectorEncodingKeepsPointsAndMultipolygonHoles() throws {
        let hazardData = try WeatherFixtures.data("hazards.json")
        let response = try #require(JSONSerialization.jsonObject(with: hazardData) as? [String: Any])
        let fixtures = try #require(response["hazards"] as? [[String: Any]])
        var point = try #require(fixtures.first)
        point["geometry"] = ["type": "Point", "coordinates": [23.3219, 42.6977]]
        var multi = try #require(fixtures.last)
        let outer = [[22.0, 41.0], [25.0, 41.0], [25.0, 44.0], [22.0, 41.0]]
        let hole = [[23.0, 41.5], [24.0, 41.5], [24.0, 42.0], [23.0, 41.5]]
        multi["geometry"] = ["type": "MultiPolygon", "coordinates": [[outer, hole], [outer]]]
        let features = try [point, multi].map { input in
            let data = try JSONSerialization.data(withJSONObject: input)
            return MapWeatherFeature.hazard(try WeatherJSON.decode(WeatherHazard.self, from: data))
        }

        let feed = try MapWeatherFeed(features: features, stale: false, partial: false)
        let collection = try #require(JSONSerialization.jsonObject(with: feed.geometries) as? [String: Any])
        let encoded = try #require(collection["features"] as? [[String: Any]])
        let geometries = encoded.compactMap { $0["geometry"] as? [String: Any] }
        #expect(geometries.compactMap { $0["type"] as? String } == ["Point", "MultiPolygon"])
        #expect(geometries.first?["coordinates"] as? [Double] == [23.3219, 42.6977])
        #expect(geometries.last?["coordinates"] as? [[[[Double]]]] == [[outer, hole], [outer]])
    }

    private func decodeLayer(frames: [String]) throws -> WeatherLayer {
        let defaults: [String: Any] = [
            "id": "frame", "format": "RASTER", "crs": "EPSG:3857", "bbox": [22, 41, 29, 45],
            "tileUrlTemplate": "https://tiles.example/{z}/{x}/{y}.png",
            "source": [
                "provider": "test", "product": "test", "attribution": "Test data",
                "retrievedAt": "2026-11-28T09:00:00Z"
            ],
            "stale": false
        ]
        let records = try frames.map { frame in
            let overrides = try #require(JSONSerialization.jsonObject(with: Data(frame.utf8)) as? [String: Any])
            return defaults.merging(overrides) { _, replacement in replacement }
        }
        let data = try JSONSerialization.data(withJSONObject: [
            "id": "radar", "type": "RADAR", "title": "Radar", "frames": records, "attribution": "Test data"
        ])
        return try WeatherJSON.decode(WeatherLayer.self, from: data)
    }
}
