import Foundation

struct DashboardForecast {
    let entries: [Forecast]

    init(_ response: ForecastResponse) {
        entries = response.forecasts.sorted { $0.validAt < $1.validAt }
    }

    var firstVisibility: Forecast? {
        entries.first { $0.visibilityM != nil }
    }
}

struct DashboardAppHazards {
    let active: [WeatherHazard]
    let forecast: [WeatherHazard]

    init(_ reports: [WeatherHazard]) {
        var seen: Set<String> = []
        let hazards = reports.filter {
            $0.origin == .appGenerated && $0.status.isCurrentOrForecast && seen.insert($0.id).inserted
        }.sorted {
            $0.startsAt == $1.startsAt ? $0.id < $1.id : $0.startsAt < $1.startsAt
        }
        active = hazards.filter { $0.status == .active }
        forecast = hazards.filter { $0.status == .forecast }
    }
}
