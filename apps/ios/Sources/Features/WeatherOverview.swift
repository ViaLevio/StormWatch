import SwiftUI

struct WeatherOverview: View {
    let client: any WeatherAPIClient
    let isDemo: Bool
    let location: WeatherLocation
    let locationSection: WeatherLocationSection
    let temperatureScale: TemperatureScale
    @State private var summary = WeatherLoader<SummaryResponse>()
    @State private var warnings = WeatherLoader<WarningResponse>()
    @State private var hazards = WeatherLoader<AppHazardFeed>()
    @State private var refreshID: UUID?

    var body: some View {
        List {
            locationSection
            conditions
            if case .loaded(let response) = summary.state {
                DashboardVisibilitySection(current: response.current, forecast: response.forecast, cached: summary.cached != nil)
            }
            officialWarnings
            appHazards
            if case .loaded(let response) = summary.state {
                forecasts(response.forecast)
            }
        }
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                Button {
                    refreshID = UUID()
                } label: {
                    Label("Refresh Weather", systemImage: "arrow.clockwise")
                }
            }
        }
        .task(id: refreshID) { await load() }
        .refreshable { await load() }
    }

    private var conditions: some View {
        Section("Conditions") {
            WeatherLoadContent(loader: summary, fetch: loadSummary) { response in
                FeedStatus(stale: response.current.stale, partial: response.current.partial)
                if let observation = response.current.observation {
                    timeRow("Observed", at: observation.observedAt)
                    WeatherMeasurements(
                        temperatureC: observation.temperatureC, windSpeed: observation.windSpeedKmPerHour,
                        precipitation: observation.precipitationMmPerHour, temperatureScale: temperatureScale
                    )
                    weatherAttribution(observation.source)
                } else {
                    Text("No observations available.").foregroundStyle(.secondary)
                }
            }
        }
    }

    private var officialWarnings: some View {
        Section("Official warnings") {
            WeatherLoadContent(loader: warnings, fetch: loadWarnings) { response in
                let features = response.features.filter { $0.properties.hazard.status.isCurrentOrForecast }
                FeedStatus(stale: response.stale, partial: response.partial)
                if features.isEmpty {
                    Text(response.partial ? "Warning information is incomplete." : "No official warnings reported in this feed.")
                        .foregroundStyle(.secondary)
                }
                ForEach(features) { feature in
                    NavigationLink {
                        List {
                            if isDemo { DemoWeatherLabel() }
                            if let cached = warnings.cached { CachedWeatherNotice(status: cached) }
                            HazardDetails(
                                hazard: feature.properties.hazard, warning: feature.properties,
                                temperatureScale: temperatureScale
                            )
                        }
                        .navigationTitle("Official warning")
                    } label: {
                        HazardRow(hazard: feature.properties.hazard, issuer: feature.properties.issuer)
                    }
                    .accessibilityIdentifier("dashboard-warning-\(feature.id)")
                }
            }
        }
    }

    @ViewBuilder
    private var appHazards: some View {
        if case .loaded(let feed) = hazards.state {
            let groups = DashboardAppHazards(feed.hazards)
            Section("Nearby StormWatch hazards") {
                if let cached = hazards.cached {
                    CachedWeatherNotice(status: cached, fetch: loadHazards)
                }
                FeedStatus(stale: feed.stale, partial: feed.partial)
                if groups.active.isEmpty {
                    Text(feed.partial ? "Active hazard information is incomplete." : "No active StormWatch hazards reported.")
                        .foregroundStyle(.secondary)
                }
                hazardLinks(groups.active)
            }
            Section {
                FeedStatus(stale: feed.stale || hazards.cached != nil, partial: feed.partial)
                if groups.forecast.isEmpty {
                    Text(feed.partial ? "Future risk information is incomplete." : "No future StormWatch risks reported.")
                        .foregroundStyle(.secondary)
                }
                hazardLinks(groups.forecast)
            } header: {
                Text("Future StormWatch risks")
            } footer: {
                Text("StormWatch estimates these risks from weather data.")
            }
        } else {
            Section("Nearby StormWatch hazards") {
                WeatherLoadContent(loader: hazards, fetch: loadHazards) { _ in EmptyView() }
            }
        }
    }

    private func hazardLinks(_ reports: [WeatherHazard]) -> some View {
        ForEach(reports) { hazard in
            NavigationLink {
                HazardDetailsView(
                    client: client, report: hazard, isDemo: isDemo, temperatureScale: temperatureScale,
                    cachedReport: hazards.cached
                )
            } label: {
                HazardRow(hazard: hazard)
            }
            .accessibilityIdentifier("dashboard-hazard-\(hazard.id)")
        }
    }

    private func forecasts(_ response: ForecastResponse) -> some View {
        let entries = DashboardForecast(response).entries
        return Section("Short-term forecast") {
            FeedStatus(stale: response.stale || summary.cached != nil, partial: response.partial)
            if entries.isEmpty {
                Text("No forecasts available.").foregroundStyle(.secondary)
            }
            ForEach(Array(entries.enumerated()), id: \.offset) { _, forecast in
                VStack(alignment: .leading, spacing: 6) {
                    timeRow("Forecast valid", at: forecast.validAt)
                        .font(.headline)
                    WeatherMeasurements(
                        temperatureC: forecast.temperatureC, windSpeed: forecast.windSpeedKmPerHour,
                        precipitation: forecast.precipitationMmPerHour, temperatureScale: temperatureScale
                    )
                    if let visibilityM = forecast.visibilityM {
                        VisibilityRow(meters: visibilityM)
                    }
                    weatherAttribution(forecast.source)
                }
            }
        }
    }

    private func load() async {
        async let conditions: Void = loadSummary()
        async let officialWarnings: Void = loadWarnings()
        async let stormWatchHazards: Void = loadHazards()
        _ = await (conditions, officialWarnings, stormWatchHazards)
    }

    private func loadSummary() async {
        await summary.load { try await client.summary(at: location) }
    }

    private func loadWarnings() async {
        await warnings.load { try await client.warnings(at: location) }
    }

    private func loadHazards() async {
        await hazards.load { try await WeatherHazardRepository(client: client).appHazards(at: location) }
    }
}

private struct DashboardVisibilitySection: View {
    let current: CurrentResponse
    let forecast: ForecastResponse
    let cached: Bool

    var body: some View {
        Section("Fog and visibility") {
            VStack(alignment: .leading, spacing: 6) {
                if let observation = current.observation, let visibility = observation.visibilityM {
                    VisibilityRow(title: "Observed visibility", meters: visibility).font(.headline)
                    timeRow("Observed", at: observation.observedAt)
                    updateAndSource(observation.source)
                } else {
                    Text("Observed visibility unavailable").foregroundStyle(.secondary)
                }
                FeedStatus(stale: current.stale || cached, partial: current.partial)
            }

            VStack(alignment: .leading, spacing: 6) {
                if let entry = DashboardForecast(forecast).firstVisibility, let visibility = entry.visibilityM {
                    VisibilityRow(title: "Forecast visibility", meters: visibility).font(.headline)
                        .accessibilityIdentifier("dashboard-forecast-visibility")
                    timeRow("Forecast valid", at: entry.validAt)
                    updateAndSource(entry.source)
                } else {
                    Text("Forecast visibility unavailable").foregroundStyle(.secondary)
                }
                FeedStatus(stale: forecast.stale || cached, partial: forecast.partial)
            }
        }
    }

    private func updateAndSource(_ source: SourceMetadata) -> some View {
        Group {
            timeRow("Last updated", at: source.retrievedAt)
                .accessibilityIdentifier("dashboard-visibility-updated")
            weatherAttribution(source)
        }
    }
}

struct VisibilityRow: View {
    var title: LocalizedStringKey = "Visibility"
    let meters: Double

    var body: some View {
        let value = Measurement(value: meters, unit: UnitLength.meters)
        LabeledContent(title) {
            Text(value, format: .measurement(width: .abbreviated, usage: .asProvided))
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(Text(title))
        .accessibilityValue(Text(value, format: .measurement(width: .wide, usage: .asProvided)))
    }
}

private func timeRow(_ title: LocalizedStringKey, at date: Date) -> some View {
    LabeledContent(title) {
        Text(date, format: .dateTime.month().day().hour().minute())
    }
}

private func weatherAttribution(_ source: SourceMetadata) -> some View {
    Text(source.attribution).font(.footnote).foregroundStyle(.secondary)
}

private struct WeatherMeasurements: View {
    let temperatureC: Double?
    let windSpeed: Double?
    let precipitation: Double?
    let temperatureScale: TemperatureScale

    var body: some View {
        if let temperatureC {
            LabeledContent("Temperature") {
                Text(temperatureScale.temperature(celsius: temperatureC), format: .measurement(
                    width: .abbreviated, usage: .asProvided, numberFormatStyle: .number.precision(.fractionLength(0...1))
                ))
            }
        }
        if let windSpeed {
            LabeledContent("Wind speed") {
                Text(temperatureScale.speed(kilometersPerHour: windSpeed), format: .measurement(
                    width: .abbreviated, usage: .asProvided, numberFormatStyle: .number.precision(.fractionLength(0...1))
                ))
            }
        }
        if let precipitation {
            let depth = temperatureScale.precipitation(millimeters: precipitation)
            let amount = Text(depth, format: .measurement(
                width: .abbreviated, usage: .asProvided, numberFormatStyle: .number.precision(.fractionLength(0...2))
            ))
            LabeledContent("Precipitation rate") {
                Text("\(amount) per hour")
            }
        }
        if temperatureC == nil && windSpeed == nil && precipitation == nil {
            Text("No temperature, wind, or precipitation data.").foregroundStyle(.secondary)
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
    let loader: WeatherLoader<Value>
    let fetch: () async -> Void
    @ViewBuilder let content: (Value) -> Content

    var body: some View {
        switch loader.state {
        case .idle, .loading:
            WeatherLoadingRows()
        case .failed(let message):
            VStack(alignment: .leading, spacing: 8) {
                Label(message, systemImage: "exclamationmark.circle")
                Button("Retry") { Task { await fetch() } }
                    .buttonStyle(.borderless)
            }
        case .loaded(let value):
            if let cached = loader.cached {
                CachedWeatherNotice(status: cached, fetch: fetch)
            }
            content(value)
        }
    }
}

struct CachedWeatherNotice: View {
    let status: CachedWeatherStatus
    var fetch: (() async -> Void)? = nil

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Label("Cached weather · May be out of date", systemImage: "clock.badge.exclamationmark")
                .accessibilityIdentifier("cached-weather")
            LabeledContent("Fetched") { Text(status.fetchedAt, format: .dateTime.month().day().hour().minute()) }
            Text(status.message)
            if let fetch {
                Button("Retry") { Task { await fetch() } }.buttonStyle(.borderless)
            }
        }
        .foregroundStyle(.secondary)
    }
}

private struct WeatherLoadingRows: View {
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Label("Loading weather", systemImage: "clock")
                .foregroundStyle(.secondary)
            VStack(alignment: .leading, spacing: 6) {
                RoundedRectangle(cornerRadius: 4).fill(.quaternary).frame(width: 140, height: 12)
                RoundedRectangle(cornerRadius: 4).fill(.quaternary).frame(width: 95, height: 9)
            }
            .accessibilityHidden(true)
        }
    }
}
