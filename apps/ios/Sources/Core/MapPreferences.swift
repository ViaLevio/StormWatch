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

    init(defaults: UserDefaults? = nil) {
        self.defaults = defaults
        radius = WeatherRadius(rawValue: defaults?.integer(forKey: Keys.radius) ?? 0) ?? .km25
        temperatureScale = TemperatureScale(rawValue: defaults?.string(forKey: Keys.temperature) ?? "") ?? .celsius
        hiddenLayerIDs = Set(defaults?.stringArray(forKey: Keys.hiddenLayers) ?? [])
        imageryLayerID = defaults?.string(forKey: Keys.imagery)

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
