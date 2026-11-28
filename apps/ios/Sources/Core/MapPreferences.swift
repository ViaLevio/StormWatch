import Foundation
import Observation

enum WeatherRadius: Int, CaseIterable, Identifiable {
    case km10 = 10
    case km25 = 25
    case km50 = 50
    case km100 = 100

    var id: Int { rawValue }
}

enum TemperatureScale: String, CaseIterable, Identifiable {
    case celsius
    case fahrenheit

    var id: Self { self }

    func temperature(celsius: Double) -> Measurement<UnitTemperature> {
        let measurement = Measurement(value: celsius, unit: UnitTemperature.celsius)
        return self == .fahrenheit ? measurement.converted(to: .fahrenheit) : measurement
    }

    func speed(kilometersPerHour: Double) -> Measurement<UnitSpeed> {
        let measurement = Measurement(value: kilometersPerHour, unit: UnitSpeed.kilometersPerHour)
        return self == .fahrenheit ? measurement.converted(to: .milesPerHour) : measurement
    }

    func precipitation(millimeters: Double) -> Measurement<UnitLength> {
        let measurement = Measurement(value: millimeters, unit: UnitLength.millimeters)
        return self == .fahrenheit ? measurement.converted(to: .inches) : measurement
    }

    func distance(kilometers: Double) -> Measurement<UnitLength> {
        let measurement = Measurement(value: kilometers, unit: UnitLength.kilometers)
        return self == .fahrenheit ? measurement.converted(to: .miles) : measurement
    }
}

struct SavedWeatherLocation: Codable, Identifiable {
    let id: UUID
    let name: String
    let latitude: Double
    let longitude: Double

    var location: WeatherLocation { WeatherLocation(latitude: latitude, longitude: longitude) }

    func matches(_ point: WeatherLocation) -> Bool {
        latitude == point.latitude && longitude == point.longitude
    }
}

struct MapViewport: Equatable {
    let latitude: Double
    let longitude: Double
    let zoom: Double
    let direction: Double

    static let initial = Self(latitude: 42.7, longitude: 25.5, zoom: 5.6, direction: 0)

    var center: WeatherLocation {
        WeatherLocation(latitude: latitude, longitude: longitude)
    }
}

@MainActor
@Observable
final class MapPreferences {
    private enum Keys {
        static let manualLocation = "stormwatch.map.manualLocation"
        static let viewport = "stormwatch.map.viewport"
        static let radius = "stormwatch.map.radius"
        static let temperature = "stormwatch.map.temperature"
        static let hiddenLayers = "stormwatch.map.hiddenLayers"
        static let imagery = "stormwatch.map.imagery"
        static let savedLocations = "stormwatch.locations.saved"
        static let alertsEnabled = "stormwatch.alerts.enabled"
        static let alertHazardTypes = "stormwatch.alerts.hazardTypes"
    }

    @ObservationIgnored private let defaults: UserDefaults?

    var manualLocation: WeatherLocation? {
        didSet { defaults?.set(manualLocation.map { [$0.latitude, $0.longitude] }, forKey: Keys.manualLocation) }
    }

    var viewport: MapViewport? {
        didSet { defaults?.set(viewport.map { [$0.latitude, $0.longitude, $0.zoom, $0.direction] }, forKey: Keys.viewport) }
    }

    var radius: WeatherRadius {
        didSet { defaults?.set(radius.rawValue, forKey: Keys.radius) }
    }

    var temperatureScale: TemperatureScale {
        didSet { defaults?.set(temperatureScale.rawValue, forKey: Keys.temperature) }
    }

    private var hiddenLayerIDs: Set<String> {
        didSet { defaults?.set(hiddenLayerIDs.sorted(), forKey: Keys.hiddenLayers) }
    }

    var imageryLayerID: String? {
        didSet { defaults?.set(imageryLayerID, forKey: Keys.imagery) }
    }

    private(set) var savedLocations: [SavedWeatherLocation] {
        didSet { defaults?.set(try? JSONEncoder().encode(savedLocations), forKey: Keys.savedLocations) }
    }

    var alertsEnabled: Bool {
        didSet { defaults?.set(alertsEnabled, forKey: Keys.alertsEnabled) }
    }

    private(set) var alertHazardTypes: Set<HazardType> {
        didSet { defaults?.set(alertHazardTypes.map(\.rawValue).sorted(), forKey: Keys.alertHazardTypes) }
    }

    init(defaults: UserDefaults? = nil) {
        self.defaults = defaults
        radius = WeatherRadius(rawValue: defaults?.integer(forKey: Keys.radius) ?? 0) ?? .km25
        temperatureScale = TemperatureScale(rawValue: defaults?.string(forKey: Keys.temperature) ?? "") ?? .celsius
        hiddenLayerIDs = Set(defaults?.stringArray(forKey: Keys.hiddenLayers) ?? [])
        imageryLayerID = defaults?.string(forKey: Keys.imagery)
        let storedLocations = defaults?.data(forKey: Keys.savedLocations).flatMap {
            try? JSONDecoder().decode([SavedWeatherLocation].self, from: $0)
        } ?? []
        savedLocations = storedLocations.filter {
            Self.isValidCoordinate(latitude: $0.latitude, longitude: $0.longitude)
        }
        alertsEnabled = defaults?.bool(forKey: Keys.alertsEnabled) ?? false
        alertHazardTypes = Set((defaults?.stringArray(forKey: Keys.alertHazardTypes) ?? []).compactMap(HazardType.init))

        if let values = defaults?.array(forKey: Keys.manualLocation) as? [Double],
           values.count == 2, Self.isValidCoordinate(latitude: values[0], longitude: values[1]) {
            manualLocation = WeatherLocation(latitude: values[0], longitude: values[1])
        }
        if let values = defaults?.array(forKey: Keys.viewport) as? [Double],
           values.count == 4, Self.isValidCoordinate(latitude: values[0], longitude: values[1]),
           (0...22).contains(values[2]), (0...360).contains(values[3]) {
            viewport = MapViewport(latitude: values[0], longitude: values[1], zoom: values[2], direction: values[3])
        }
    }

    func savedLocation(at point: WeatherLocation) -> SavedWeatherLocation? {
        savedLocations.first { $0.matches(point) }
    }

    @discardableResult
    func saveLocation(_ point: WeatherLocation, named text: String) -> SavedWeatherLocation? {
        let name = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !name.isEmpty, Self.isValidCoordinate(latitude: point.latitude, longitude: point.longitude) else {
            return nil
        }
        let existing = savedLocations.firstIndex { $0.matches(point) }
        let saved = SavedWeatherLocation(
            id: existing.map { savedLocations[$0].id } ?? UUID(), name: name,
            latitude: point.latitude, longitude: point.longitude
        )
        if let existing {
            savedLocations[existing] = saved
        } else {
            savedLocations.append(saved)
        }
        return saved
    }

    func removeSavedLocation(_ id: SavedWeatherLocation.ID) {
        savedLocations.removeAll { $0.id == id }
    }

    func setAlert(_ type: HazardType, enabled: Bool) {
        if enabled {
            alertHazardTypes.insert(type)
        } else {
            alertHazardTypes.remove(type)
        }
    }

    func weatherLocation(for point: WeatherLocation) -> WeatherLocation {
        WeatherLocation(latitude: point.latitude, longitude: point.longitude, radiusKm: Double(radius.rawValue))
    }

    func isLayerVisible(_ id: String) -> Bool {
        !hiddenLayerIDs.contains(id)
    }

    func setLayer(_ id: String, visible: Bool) {
        if visible {
            hiddenLayerIDs.remove(id)
        } else {
            hiddenLayerIDs.insert(id)
        }
    }

    private static func isValidCoordinate(latitude: Double, longitude: Double) -> Bool {
        (-90...90).contains(latitude) && (-180...180).contains(longitude)
    }
}
