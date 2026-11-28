import Foundation

struct MockWeatherAPIClient: WeatherAPIClient {
    let fixtureDirectory: URL

    func summary(at location: WeatherLocation) async throws -> SummaryResponse {
        try Task.checkCancellation()
        guard location.isInDemoCoverage else {
            return SummaryResponse(
                stale: false, partial: false, unavailableSources: nil,
                current: CurrentResponse(stale: false, partial: false, unavailableSources: nil, observation: nil),
                forecast: ForecastResponse(stale: false, partial: false, unavailableSources: nil, forecasts: []),
                hazards: try fixture("hazards-empty.json")
            )
        }
        return try fixture("weather-summary.json")
    }

    func hazards(at location: WeatherLocation, offset: Int) async throws -> HazardResponse {
        try Task.checkCancellation()
        guard (0...10_000).contains(offset) else { throw WeatherAPIError.invalidRequest }
        guard location.isInDemoCoverage else { return try fixture("hazards-empty.json") }

        let response: HazardResponse = try fixture("hazards.json")
        let pageSize = HazardResponse.maximumPageSize
        let end = offset + pageSize
        return HazardResponse(
            stale: response.stale, partial: response.partial, unavailableSources: response.unavailableSources,
            hazards: Array(response.hazards.dropFirst(offset).prefix(pageSize)),
            nextOffset: end < response.hazards.count && end <= 10_000 ? end : nil
        )
    }

    func warnings(at location: WeatherLocation) async throws -> WarningResponse {
        try Task.checkCancellation()
        guard location.isInDemoCoverage else {
            return WarningResponse(
                stale: false, partial: false, unavailableSources: nil, type: .featureCollection, features: []
            )
        }
        return try fixture("warnings.geojson")
    }

    func layers(at location: WeatherLocation) async throws -> LayerResponse {
        try Task.checkCancellation()
        guard location.isInDemoCoverage else {
            return LayerResponse(stale: false, partial: false, unavailableSources: nil, layers: [])
        }
        return try fixture("weather-layers.json")
    }

    func hazard(id: String) async throws -> WeatherHazard {
        try Task.checkCancellation()
        let response: HazardResponse = try fixture("hazards.json")
        guard let hazard = response.hazards.first(where: { $0.id == id }) else {
            throw WeatherAPIError.hazardNotFound
        }
        return hazard
    }

    private func fixture<Value: Decodable>(_ name: String) throws -> Value {
        guard let data = try? Data(contentsOf: fixtureDirectory.appendingPathComponent(name)) else {
            throw WeatherAPIError.missingFixtures
        }
        do {
            return try WeatherJSON.decode(Value.self, from: data)
        } catch {
            throw WeatherAPIError.invalidResponse
        }
    }
}
