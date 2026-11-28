import Foundation
import Testing

#if SWIFT_PACKAGE
@testable import StormWatchCore
#else
@testable import StormWatch
#endif

@MainActor
struct DashboardPreferencesTests {
    @Test
    func namesAndRemovesExplicitlySavedLocationsAcrossLaunches() throws {
        let suite = "StormWatch.DashboardPreferences.\(UUID())"
        let defaults = try #require(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }

        let preferences = MapPreferences(defaults: defaults)
        #expect(preferences.saveLocation(.sofia, named: " \n ") == nil)
        let invalid = WeatherLocation(latitude: .nan, longitude: 0)
        #expect(preferences.saveLocation(invalid, named: "Invalid") == nil)
        let saved = try #require(preferences.saveLocation(.sofia, named: "  Home  "))
        #expect(saved.name == "Home")
        preferences.radius = .km50
        let changedRadius = preferences.weatherLocation(for: .sofia)
        let updated = try #require(preferences.saveLocation(changedRadius, named: "Sofia"))
        #expect(updated.id == saved.id)

        let restored = MapPreferences(defaults: defaults)
        #expect(restored.savedLocations.map(\.name) == ["Sofia"])
        #expect(restored.savedLocation(at: changedRadius)?.id == saved.id)
        #expect(restored.weatherLocation(for: updated.location).radiusKm == 50)
        restored.removeSavedLocation(updated.id)
        #expect(MapPreferences(defaults: defaults).savedLocations.isEmpty)
    }

    @Test
    func convertsMeasurementsForTheSelectedUnits() {
        let imperial = TemperatureScale.fahrenheit
        let metric = TemperatureScale.celsius
        #expect(abs(imperial.temperature(celsius: 0).value - 32) < 0.01)
        #expect(abs(imperial.speed(kilometersPerHour: 16.09344).value - 10) < 0.01)
        #expect(abs(imperial.distance(kilometers: 1.609344).value - 1) < 0.01)
        #expect(imperial.precipitation(millimeters: 25.4).unit == .inches)
        #expect(abs(imperial.precipitation(millimeters: 25.4).value - 1) < 0.01)
        #expect(metric.precipitation(millimeters: 25.4).unit == .millimeters)
    }

    @Test
    func remembersAlertChoicesWithDeliveryOffByDefault() throws {
        let suite = "StormWatch.AlertPreferences.\(UUID())"
        let defaults = try #require(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }

        let preferences = MapPreferences(defaults: defaults)
        #expect(!preferences.alertsEnabled)
        #expect(preferences.alertHazardTypes.isEmpty)
        preferences.alertsEnabled = true
        preferences.setAlert(.fog, enabled: true)
        preferences.setAlert(.hail, enabled: true)
        preferences.setAlert(.hail, enabled: false)
        let restored = MapPreferences(defaults: defaults)
        #expect(restored.alertsEnabled)
        #expect(restored.alertHazardTypes == [.fog])
    }
}
