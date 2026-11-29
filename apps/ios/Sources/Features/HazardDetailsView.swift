import SwiftUI

struct HazardDetailsView: View {
    let client: any WeatherAPIClient
    let report: WeatherHazard
    let isDemo: Bool
    let temperatureScale: TemperatureScale
    var cachedReport: CachedWeatherStatus?
    @State private var hazard = WeatherLoader<WeatherHazard>()

    var body: some View {
        List {
            if isDemo { DemoWeatherLabel() }
            if hazard.accessDenied {
                WeatherLoadContent(loader: hazard, fetch: load) { _ in EmptyView() }
            } else if case .loaded(let detail) = hazard.state {
                HazardDetails(hazard: detail, temperatureScale: temperatureScale)
            } else {
                if let cachedReport { CachedWeatherNotice(status: cachedReport) }
                HazardDetails(hazard: report, temperatureScale: temperatureScale)
                if case .failed = hazard.state {
                    Text("Showing the report from the dashboard.").foregroundStyle(.secondary)
                }
            }
        }
        .navigationTitle("Hazard details")
        .task { await load() }
    }

    private func load() async {
        await hazard.load { try await client.hazard(id: report.id) }
    }
}

struct HazardDetails: View {
    let hazard: WeatherHazard
    var warning: OfficialWarning?
    var temperatureScale: TemperatureScale = .celsius

    var body: some View {
        Section {
            HazardRow(hazard: hazard, issuer: warning?.issuer)
            if let warning {
                LabeledContent("Authority severity", value: warning.authoritySeverity)
                    .accessibilityElement(children: .ignore)
                    .accessibilityLabel("Authority severity, \(warning.authoritySeverity)")
                    .accessibilityIdentifier("warning-authority-severity")
            }
            if let description = hazard.description {
                Text(description)
            }
            if let visibilityM = hazard.visibilityM {
                VisibilityRow(meters: visibilityM)
                    .accessibilityIdentifier("hazard-visibility")
                LabeledContent("Last updated") {
                    Text(hazard.source.retrievedAt, format: .dateTime.month().day().hour().minute())
                }
            } else if hazard.type == .fog {
                LabeledContent("Visibility") { Text("Unavailable") }
            }
            if let distance = hazard.distanceKm {
                LabeledContent("Distance from selected location") {
                    Text(temperatureScale.distance(kilometers: distance), format: .measurement(
                        width: .abbreviated, usage: .asProvided, numberFormatStyle: .number.precision(.fractionLength(0...1))
                    ))
                }
            }
        }
        Section("Timing and source") {
            LabeledContent("Issued") {
                Text(hazard.issuedAt, format: .dateTime.month().day().hour().minute())
            }
            LabeledContent("Starts") {
                Text(hazard.startsAt, format: .dateTime.month().day().hour().minute())
            }
            if let endsAt = hazard.endsAt {
                LabeledContent("Ends") {
                    Text(endsAt, format: .dateTime.month().day().hour().minute())
                }
            }
            Text(hazard.source.attribution).foregroundStyle(.secondary)
        }
    }
}

struct HazardRow: View {
    let hazard: WeatherHazard
    var issuer: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(hazard.type.label)
                .font(.headline)
            Text("\(Text(hazard.status.label)) · \(Text(hazard.severity.label))")
                .foregroundStyle(.secondary)
            if hazard.status == .forecast {
                Text("Starts \(hazard.startsAt, format: .dateTime.month().day().hour().minute())")
                    .font(.subheadline)
            }
            if let issuer {
                Text(issuer).font(.subheadline)
            } else {
                Text(hazard.origin == .official ? "Official warning" : "StormWatch hazard")
                    .font(.subheadline)
            }
            if hazard.source.provider == "fixture" {
                Text("Synthetic example")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            }
        }
        .accessibilityElement(children: .combine)
    }
}

private extension HazardStatus {
    var label: LocalizedStringKey {
        switch self {
        case .active: "Active"
        case .forecast: "Forecast"
        case .expired: "Expired"
        case .cancelled: "Cancelled"
        }
    }
}

private extension HazardSeverity {
    var label: LocalizedStringKey {
        switch self {
        case .info: "Info"
        case .moderate: "Moderate"
        case .high: "High"
        case .critical: "Critical"
        case .unknown: "Unknown"
        }
    }
}
