import SwiftUI

struct WeatherOverview: View {
    let client: any WeatherAPIClient
    let isDemo: Bool
    let location: WeatherLocation
    let locationSection: WeatherLocationSection
    let temperatureScale: TemperatureScale
    @State private var summary = WeatherLoader<SummaryResponse>()
    @State private var warnings = WeatherLoader<WarningResponse>()

    var body: some View {
        List {
            locationSection

            WeatherLoadContent(state: summary.state, fetch: loadSummary) { response in
                Section("Conditions") {
                    FeedStatus(stale: response.current.stale, partial: response.current.partial)
                    if let observation = response.current.observation {
                        WeatherMeasurements(
                            temperatureC: observation.temperatureC, visibilityM: observation.visibilityM,
                            temperatureScale: temperatureScale
                        )
                        LabeledContent("Observed") {
                            Text(observation.observedAt, format: .dateTime.month().day().hour().minute())
                        }
                        Text(observation.source.attribution).font(.footnote).foregroundStyle(.secondary)
                    } else {
                        Text("No observations available.").foregroundStyle(.secondary)
                    }
                }

                Section("Forecast") {
                    FeedStatus(stale: response.forecast.stale, partial: response.forecast.partial)
                    if response.forecast.forecasts.isEmpty {
                        Text("No forecasts available.").foregroundStyle(.secondary)
                    }
                    ForEach(Array(response.forecast.forecasts.enumerated()), id: \.offset) { _, forecast in
                        VStack(alignment: .leading, spacing: 6) {
                            Text(forecast.validAt, format: .dateTime.month().day().hour().minute())
                                .font(.headline)
                            WeatherMeasurements(
                                temperatureC: forecast.temperatureC, visibilityM: forecast.visibilityM,
                                temperatureScale: temperatureScale
                            )
                            Text(forecast.source.attribution).font(.footnote).foregroundStyle(.secondary)
                        }
                    }
                }

                Section("Hazards") {
                    FeedStatus(stale: response.hazards.stale, partial: response.hazards.partial)
                    if response.hazards.hazards.isEmpty {
                        Text(response.hazards.partial || response.partial
                             ? "Hazard information is incomplete."
                             : "No hazards reported in this feed.")
                            .foregroundStyle(.secondary)
                    }
                    ForEach(response.hazards.hazards) { hazard in
                        NavigationLink {
                            HazardDetailsView(client: client, id: hazard.id, isDemo: isDemo)
                        } label: {
                            HazardRow(hazard: hazard)
                        }
                    }
                }
            }

            Section("Official warnings") {
                WeatherLoadContent(state: warnings.state, fetch: loadWarnings) { response in
                    FeedStatus(stale: response.stale, partial: response.partial)
                    if response.features.isEmpty {
                        Text(response.partial
                             ? "Warning information is incomplete."
                             : "No official warnings reported in this feed.")
                            .foregroundStyle(.secondary)
                    }
                    ForEach(response.features) { feature in
                        NavigationLink {
                            List {
                                if isDemo { DemoWeatherLabel() }
                                HazardDetails(hazard: feature.properties.hazard, warning: feature.properties)
                            }
                            .navigationTitle("Official warning")
                        } label: {
                            HazardRow(hazard: feature.properties.hazard, issuer: feature.properties.issuer)
                        }
                    }
                }
            }

            if case .loaded(let response) = summary.state, response.partial || response.stale {
                Section("Weather feed") {
                    FeedStatus(stale: response.stale, partial: response.partial)
                    if let sources = response.unavailableSources, !sources.isEmpty {
                        Text(sources.joined(separator: ", ")).foregroundStyle(.secondary)
                    }
                }
            }
        }
        .task { await load() }
        .refreshable { await load() }
    }

    private func load() async {
        async let conditions: Void = loadSummary()
        async let officialWarnings: Void = loadWarnings()
        _ = await (conditions, officialWarnings)
    }

    private func loadSummary() async {
        await summary.load { try await client.summary(at: location) }
    }

    private func loadWarnings() async {
        await warnings.load { try await client.warnings(at: location) }
    }
}

private struct WeatherMeasurements: View {
    let temperatureC: Double?
    let visibilityM: Double?
    let temperatureScale: TemperatureScale

    var body: some View {
        if let temperatureC {
            LabeledContent("Temperature") {
                Text(temperatureScale.temperature(celsius: temperatureC),
                     format: .measurement(width: .abbreviated, usage: .asProvided))
            }
        }
        LabeledContent("Visibility") {
            if let visibilityM {
                Text(Measurement(value: visibilityM, unit: UnitLength.meters),
                     format: .measurement(width: .abbreviated, usage: .asProvided))
            } else {
                Text("Unavailable")
            }
        }
    }
}

struct DemoWeatherLabel: View {
    var body: some View {
        Label("Demo weather · Synthetic fixture data", systemImage: "testtube.2")
            .font(.subheadline)
            .foregroundStyle(.secondary)
    }
}

struct FeedStatus: View {
    let stale: Bool
    let partial: Bool

    var body: some View {
        if stale {
            Label("Stale data", systemImage: "clock.badge.exclamationmark")
                .foregroundStyle(.secondary)
        }
        if partial {
            Label("Some weather data is unavailable", systemImage: "exclamationmark.circle")
                .foregroundStyle(.secondary)
        }
    }
}

struct WeatherLoadContent<Value: Sendable, Content: View>: View {
    let state: WeatherLoader<Value>.State
    let fetch: () async -> Void
    @ViewBuilder let content: (Value) -> Content

    var body: some View {
        switch state {
        case .idle, .loading:
            ProgressView("Loading weather")
        case .failed(let message):
            VStack(alignment: .leading, spacing: 8) {
                Label(message, systemImage: "exclamationmark.circle")
                Button("Retry") { Task { await fetch() } }
                    .buttonStyle(.borderless)
            }
        case .loaded(let value):
            content(value)
        }
    }
}
