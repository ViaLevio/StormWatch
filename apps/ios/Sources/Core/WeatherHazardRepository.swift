import Foundation

struct AppHazardFeed: Sendable {
    let hazards: [WeatherHazard]
    let stale: Bool
    let partial: Bool
}

struct WeatherHazardRepository: Sendable {
    let client: any WeatherAPIClient

    func appHazards(at location: WeatherLocation) async throws -> AppHazardFeed {
        var hazards: [WeatherHazard] = []
        var stale = false
        var partial = false
        var offset = 0

        for _ in 0..<5 {
            try Task.checkCancellation()
            let response: HazardResponse
            do {
                response = try await client.hazards(at: location, offset: offset)
            } catch {
                guard offset != 0, !Task.isCancelled, !(error is CancellationError),
                      (error as? URLError)?.code != .cancelled else { throw error }
                return AppHazardFeed(hazards: hazards, stale: stale, partial: true)
            }
            hazards += response.hazards.filter { $0.origin == .appGenerated && $0.status.isCurrentOrForecast }
            stale = stale || response.stale
            partial = partial || response.partial

            guard let next = response.nextOffset else {
                return AppHazardFeed(hazards: hazards, stale: stale, partial: partial)
            }
            guard next > offset, next <= 10_000 else { break }
            offset = next
        }
        return AppHazardFeed(hazards: hazards, stale: stale, partial: true)
    }
}
