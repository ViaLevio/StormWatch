import Foundation
import Testing

#if SWIFT_PACKAGE
@testable import StormWatchCore
#else
@testable import StormWatch
#endif

@MainActor
struct MapPreferencesTests {
    @Test
    func restoresManualLocationRadiusViewportUnitsAndLayerVisibility() throws {
        let suite = "StormWatch.MapPreferences.\(UUID())"
        let defaults = try #require(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }

        let preferences = MapPreferences(defaults: defaults)
        let point = WeatherLocation(latitude: 42.15, longitude: 24.75)
        let viewport = MapViewport(latitude: 42.4, longitude: 24.8, zoom: 7, direction: 27)
        preferences.manualLocation = point
        preferences.radius = .km50
        preferences.viewport = viewport
        preferences.temperatureScale = .fahrenheit
        preferences.setLayer("radar", visible: false)
        preferences.imageryLayerID = "satellite"

        let restored = MapPreferences(defaults: defaults)
        #expect(restored.manualLocation == point)
        #expect(restored.weatherLocation(for: point).radiusKm == 50)
        #expect(restored.viewport == viewport)
        #expect(restored.temperatureScale == .fahrenheit)
        #expect(!restored.isLayerVisible("radar"))
        #expect(restored.isLayerVisible("satellite"))
        #expect(restored.imageryLayerID == "satellite")

        restored.setLayer("radar", visible: true)
        #expect(MapPreferences(defaults: defaults).isLayerVisible("radar"))
    }

    @Test
    func usesDefaultsWhenPersistedCoordinatesOrRadiusAreInvalid() throws {
        let suite = "StormWatch.MapPreferences.\(UUID())"
        let defaults = try #require(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        defaults.set([181.0, 20.0], forKey: "stormwatch.map.manualLocation")
        defaults.set(999, forKey: "stormwatch.map.radius")

        let preferences = MapPreferences(defaults: defaults)
        #expect(preferences.manualLocation == nil)
        #expect(preferences.radius == .km25)
    }
}

struct MapGeometryTests {
    @Test
    func omitsRingsForLocationsOutsideTheProjection() {
        let polarPoint = WeatherLocation(latitude: 89, longitude: 0)
        #expect(SearchRadiusGeometry.rings(around: polarPoint, radius: .km10).isEmpty)
    }

    @Test
    func northAndSouthEdgesMatchTheSelectedRadius() throws {
        let rings = SearchRadiusGeometry.rings(around: .sofia, radius: .km50)
        let ring = try #require(rings.first)
        #expect(rings.count == 1)
        #expect(ring.first == ring.last)
        let latitudes = ring.map(\.latitude)
        #expect(abs((try #require(latitudes.max())) - 43.1474) < 0.001)
        #expect(abs((try #require(latitudes.min())) - 42.2480) < 0.001)
    }

    @Test
    func antimeridianCircleIsSplitIntoTwoClosedRings() {
        let center = WeatherLocation(latitude: 10, longitude: 179.9)
        let rings = SearchRadiusGeometry.rings(around: center, radius: .km50)
        #expect(rings.count == 2)
        for ring in rings {
            #expect(ring.count >= 4)
            #expect(ring.first == ring.last)
            #expect(ring.allSatisfy { (-180...180).contains($0.longitude) })
            #expect(zip(ring, ring.dropFirst()).allSatisfy { abs($0.longitude - $1.longitude) < 180 })
        }
    }
}
