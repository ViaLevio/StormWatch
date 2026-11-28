import Foundation
import Testing

#if SWIFT_PACKAGE
@testable import StormWatchCore
#else
@testable import StormWatch
#endif

struct WeatherDashboardTests {
    @Test
    func separatesActionableAppReportsFromOfficialAndTerminalStatuses() throws {
        let reports = try [
            hazard("risk", "FORECAST"),
            hazard("active", "ACTIVE"),
            hazard("official", "ACTIVE", "OFFICIAL"),
            hazard("expired", "EXPIRED"),
            hazard("cancelled", "CANCELLED"),
            hazard("active", "ACTIVE")
        ]
        let groups = DashboardAppHazards(reports)
        #expect(groups.active.map(\.id) == ["active"])
        #expect(groups.forecast.map(\.id) == ["risk"])
    }

    @Test
    func putsForecastsInValidTimeOrderAndUsesFirstAvailableVisibility() throws {
        let response = try WeatherJSON.decode(ForecastResponse.self, from: Data("""
        {
          "stale": false,
          "partial": false,
          "forecasts": [
            {"validAt": "2026-11-28T12:00:00Z", "visibilityM": 450, "source": \(source)},
            {"validAt": "2026-11-28T10:00:00Z", "source": \(source)},
            {"validAt": "2026-11-28T11:00:00Z", "visibilityM": 0, "source": \(source)}
          ]
        }
        """.utf8))
        let dashboard = DashboardForecast(response)
        #expect(dashboard.entries.map(\.validAt) == response.forecasts.map(\.validAt).sorted())
        #expect(dashboard.firstVisibility?.visibilityM == 0)
        #expect(dashboard.firstVisibility?.validAt == response.forecasts[2].validAt)
        #expect(DashboardForecast(ForecastResponse(stale: false, partial: false, unavailableSources: nil,
                                                  forecasts: [])).firstVisibility == nil)
    }

    private var source: String {
        """
        {"provider": "fixture", "product": "fixture", "retrievedAt": "2026-11-28T08:00:00Z",
         "attribution": "StormWatch synthetic fixture"}
        """
    }

    private func hazard(_ id: String, _ status: String, _ origin: String = "APP_GENERATED") throws -> WeatherHazard {
        try WeatherJSON.decode(WeatherHazard.self, from: Data("""
        {
          "id": "\(id)", "type": "FOG", "status": "\(status)", "severity": "MODERATE",
          "origin": "\(origin)", "geometry": {"type": "Point", "coordinates": [23.3219, 42.6977]},
          "issuedAt": "2026-11-28T09:00:00Z", "startsAt": "2026-11-28T12:00:00Z", "endsAt": null,
          "source": \(source)
        }
        """.utf8))
    }
}
