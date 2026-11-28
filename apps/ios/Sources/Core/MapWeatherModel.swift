import Foundation
import Observation

enum MapWeatherFeature: Identifiable, Sendable {
    case hazard(WeatherHazard)
    case warning(WarningFeature)

    var id: String {
        switch self {
        case .hazard(let value): "hazard:\(value.id)"
        case .warning(let value): "warning:\(value.id)"
        }
    }

    var hazard: WeatherHazard {
        switch self {
        case .hazard(let value): value
        case .warning(let value): value.properties.hazard
        }
    }

    var officialWarning: OfficialWarning? {
        if case .warning(let value) = self { return value.properties }
        return nil
    }

    var geometry: WeatherGeometry {
        switch self {
        case .hazard(let value): value.geometry
        case .warning(let value): value.geometry
        }
    }
}

struct MapWeatherFeed: Sendable {
    let features: [MapWeatherFeature]
    let geometries: Data
    let stale: Bool
    let partial: Bool

    init(features: [MapWeatherFeature], stale: Bool, partial: Bool) throws {
        var seen: Set<String> = []
        self.features = features.filter { seen.insert($0.id).inserted }
        self.stale = stale
        self.partial = partial

        let collection = FeatureCollection(features: self.features.map {
            Feature(geometry: $0.geometry, properties: ["id": $0.id])
        })
        geometries = try JSONEncoder().encode(collection)
    }

    private struct FeatureCollection: Encodable {
        let type = "FeatureCollection"
        let features: [Feature]
    }

    private struct Feature: Encodable {
        let type = "Feature"
        let geometry: WeatherGeometry
        let properties: [String: String]
    }
}

enum MapWeatherReportNotice: Equatable {
    case loading
    case incomplete
    case unavailable

    init?(state: WeatherLoader<MapWeatherFeed>.State) {
        switch state {
        case .idle, .loading: self = .loading
        case .failed: self = .unavailable
        case .loaded(let feed) where feed.partial: self = .incomplete
        case .loaded: return nil
        }
    }
}

@MainActor
@Observable
final class MapWeatherModel {
    private(set) var catalog = WeatherLoader<WeatherLayerCatalog>()
    private(set) var hazards = WeatherLoader<MapWeatherFeed>()
    private(set) var warnings = WeatherLoader<MapWeatherFeed>()
    private(set) var location: WeatherLocation?

    private let client: any WeatherAPIClient
    private let repository: WeatherLayerRepository

    init(client: any WeatherAPIClient) {
        self.client = client
        repository = WeatherLayerRepository(client: client)
    }

    var isLoading: Bool {
        if case .loading = catalog.state { return true }
        if case .loading = hazards.state { return true }
        if case .loading = warnings.state { return true }
        return false
    }

    func load(at location: WeatherLocation?) async {
        guard !Task.isCancelled else { return }
        if self.location != location {
            self.location = location
            catalog = WeatherLoader()
            hazards = WeatherLoader()
            warnings = WeatherLoader()
        }
        guard let location else { return }
        let catalog = self.catalog
        let hazards = self.hazards
        let warnings = self.warnings
        async let catalogLoad: Void = catalog.load { [repository] in
            try await repository.catalog(at: location)
        }
        async let hazardsLoad: Void = hazards.load { [client] in
            let feed = try await WeatherHazardRepository(client: client).appHazards(at: location)
            return try MapWeatherFeed(
                features: feed.hazards.map(MapWeatherFeature.hazard), stale: feed.stale, partial: feed.partial
            )
        }
        async let warningsLoad: Void = warnings.load { [client] in
            let response = try await client.warnings(at: location)
            return try MapWeatherFeed(
                features: response.features.filter { $0.properties.hazard.status.isCurrentOrForecast }.map(MapWeatherFeature.warning),
                stale: response.stale, partial: response.partial
            )
        }
        _ = await (catalogLoad, hazardsLoad, warningsLoad)
    }
}
