import SwiftUI

struct HazardDetailsView: View {
    let client: any WeatherAPIClient
    let id: String
    let isDemo: Bool
    @State private var hazard = WeatherLoader<WeatherHazard>()

    var body: some View {
        List {
            if isDemo { DemoWeatherLabel() }
            WeatherLoadContent(state: hazard.state, fetch: load) { hazard in
                HazardDetails(hazard: hazard)
            }
        }
        .navigationTitle("Hazard details")
        .task { await load() }
    }

    private func load() async {
        await hazard.load { try await client.hazard(id: id) }
    }
}

struct HazardDetails: View {
    let hazard: WeatherHazard
    var warning: OfficialWarning?

    var body: some View {
        Section {
            HazardRow(hazard: hazard, issuer: warning?.issuer)
            if let warning {
                LabeledContent("Authority severity", value: warning.authoritySeverity)
            }
            if let description = hazard.description {
                Text(description)
            }
            if let visibilityM = hazard.visibilityM {
                LabeledContent("Visibility") {
                    Text(Measurement(value: visibilityM, unit: UnitLength.meters),
                         format: .measurement(width: .abbreviated, usage: .asProvided))
                }
            }
            if let distance = hazard.distanceKm {
                LabeledContent("Distance from selected location") {
                    Text(Measurement(value: distance, unit: UnitLength.kilometers),
                         format: .measurement(width: .abbreviated, usage: .asProvided))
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
            Text(hazard.type.rawValue.replacingOccurrences(of: "_", with: " ").capitalized)
                .font(.headline)
            Text(hazard.status.rawValue.capitalized + " · " + hazard.severity.rawValue.capitalized)
                .foregroundStyle(.secondary)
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
