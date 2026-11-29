import SwiftUI

enum MapWeatherVisibility {
    static let warnings = "map:official-warnings"
    static let hazards = "map:app-hazards"
}

struct MapWeatherFrameBar: View {
    let layer: WeatherLayerTimeline
    let index: Int
    let availability: RasterFrameAvailability
    let catalogStale: Bool
    let tileError: Bool
    let mapCenter: WeatherLocation
    let selectFrame: (Int) -> Void

    private var frame: WeatherLayerTimeline.Frame { layer.frames[index] }

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            HStack(spacing: 6) {
                directionButton("Previous frame", icon: "chevron.left", offset: -1)
                VStack(alignment: .leading, spacing: 2) {
                    Text(layer.title).font(.subheadline.weight(.semibold))
                    let timestamp = Self.utcFormat.format(frame.time)
                    let title: LocalizedStringKey = frame.kind == .observed
                        ? "Observed \(timestamp) UTC" : "Forecast valid \(timestamp) UTC"
                    Text(title)
                        .font(.caption.monospacedDigit())
                        .accessibilityIdentifier("weather-frame-time")
                }
                Spacer(minLength: 0)
                Text("\(index + 1) / \(layer.frames.count)")
                    .font(.caption.monospacedDigit())
                    .accessibilityLabel("Frame \(index + 1) of \(layer.frames.count)")
                directionButton("Next frame", icon: "chevron.right", offset: 1)
            }
            if frame.descriptor.stale || catalogStale {
                Label("Stale imagery", systemImage: "clock.badge.exclamationmark")
                    .accessibilityIdentifier("imagery-stale")
            }
            if let status {
                Label(status, systemImage: "exclamationmark.circle")
                    .accessibilityElement(children: .ignore)
                    .accessibilityLabel(Text(status))
                    .accessibilityIdentifier("imagery-status")
            }
            Text(frame.descriptor.source.attribution)
                .lineLimit(2)
            if frame.descriptor.source.attribution != layer.attribution {
                Text(layer.attribution).lineLimit(2)
            }
        }
        .font(.caption)
        .padding(10)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 14))
    }

    private var status: LocalizedStringKey? {
        switch availability {
        case .expired: "Imagery access expired. Refresh the layers."
        case .unsupported: "This imagery format is unsupported."
        case .uncovered: "Imagery has no coverage for the selected location."
        case .unavailable: "Imagery data is unavailable."
        case .available(let source):
            if !source.bounds.contains(mapCenter) { "Map center is outside imagery coverage." }
            else if tileError { "Some imagery tiles are unavailable." }
            else { nil }
        }
    }

    private func directionButton(_ label: LocalizedStringKey, icon: String, offset: Int) -> some View {
        Button {
            selectFrame(index + offset)
        } label: {
            Image(systemName: icon).frame(width: 44, height: 44)
        }
        .accessibilityLabel(label)
        .disabled(!layer.frames.indices.contains(index + offset))
    }

    private static var utcFormat: Date.FormatStyle {
        var format = Date.FormatStyle().month(.abbreviated).day().hour().minute()
        format.timeZone = TimeZone(identifier: "UTC") ?? .gmt
        return format
    }
}

struct MapWeatherOptions: View {
    let weather: MapWeatherModel
    let preferences: MapPreferences
    let location: WeatherLocation?
    let refresh: () -> Void
    @Binding var opacity: Double
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            List {
                if let location, weather.location == location {
                    imagery
                    featureSection(
                        title: "Official warnings", visibilityID: MapWeatherVisibility.warnings,
                        color: WeatherOverlayRenderer.warningColor, loader: weather.warnings
                    )
                    featureSection(
                        title: "StormWatch hazards", visibilityID: MapWeatherVisibility.hazards,
                        color: WeatherOverlayRenderer.hazardColor, loader: weather.hazards
                    )
                } else {
                    Text("Choose a location to load weather layers.")
                        .foregroundStyle(.secondary)
                }
            }
            .navigationTitle("Weather Layers")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
                if location != nil {
                    ToolbarItem(placement: .cancellationAction) {
                        Button("Refresh", action: refresh)
                            .disabled(weather.isLoading)
                    }
                }
            }
        }
    }

    private var imagery: some View {
        Section("Imagery") {
            if let cached = weather.catalog.cached { CachedWeatherNotice(status: cached) }
            switch weather.catalog.state {
            case .idle, .loading:
                ProgressView("Loading layer catalog")
            case .failed(let message):
                Label(message, systemImage: "exclamationmark.circle")
            case .loaded(let catalog):
                let layers = catalog.layers.filter { preferences.isLayerVisible($0.id) }
                FeedStatus(stale: catalog.stale, partial: catalog.partial)
                if !catalog.unavailableSources.isEmpty {
                    Text(catalog.unavailableSources.joined(separator: ", "))
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                if layers.isEmpty {
                    Text("No imagery layers available.")
                        .foregroundStyle(.secondary)
                } else {
                    let selected = layers.first { $0.id == preferences.imageryLayerID }
                    imageryChoice("Off", id: nil, selected: selected == nil)
                    ForEach(layers) { layer in
                        imageryChoice(layer.title, id: layer.id, selected: selected?.id == layer.id)
                    }
                    if let selected {
                        if selected.frames.isEmpty {
                            Text("No frame timestamps available.").foregroundStyle(.secondary)
                        } else {
                            Slider(value: $opacity, in: 0.15...1) { Text("Imagery opacity") }
                            Text("Imagery opacity")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }
                    }
                }
            }
        }
    }

    private func imageryChoice(_ title: String, id: String?, selected: Bool) -> some View {
        Button {
            preferences.imageryLayerID = id
        } label: {
            HStack {
                Text(title)
                Spacer()
                if selected {
                    Image(systemName: "checkmark").accessibilityHidden(true)
                }
            }
        }
        .accessibilityAddTraits(selected ? .isSelected : [])
        .accessibilityIdentifier(id.map { "map-imagery-\($0)" } ?? "map-imagery-off")
    }

    private func featureSection(
        title: LocalizedStringKey, visibilityID: String, color: UIColor, loader: WeatherLoader<MapWeatherFeed>
    ) -> some View {
        Section {
            let visible = preferences.isLayerVisible(visibilityID)
            Toggle(isOn: Binding(
                get: { preferences.isLayerVisible(visibilityID) },
                set: { preferences.setLayer(visibilityID, visible: $0) }
            )) {
                Label {
                    Text(title)
                } icon: {
                    Image(systemName: "circle.fill")
                        .foregroundStyle(visible ? Color(uiColor: color) : .secondary)
                }
            }
            if let cached = loader.cached { CachedWeatherNotice(status: cached) }
            switch loader.state {
            case .idle, .loading: ProgressView("Loading weather")
            case .failed(let message):
                Label(message, systemImage: "exclamationmark.circle")
            case .loaded(let feed):
                FeedStatus(stale: feed.stale, partial: feed.partial)
                if feed.features.isEmpty {
                    Text(feed.partial ? "Weather information is incomplete." : "No reports for this location.")
                        .foregroundStyle(.secondary)
                }
                if visible {
                    ForEach(feed.features) { feature in
                        NavigationLink {
                            MapWeatherFeatureDetails(
                                feature: feature, temperatureScale: preferences.temperatureScale,
                                cached: loader.cached
                            )
                        } label: {
                            HazardRow(hazard: feature.hazard, issuer: feature.officialWarning?.issuer)
                        }
                        .accessibilityIdentifier(feature.id)
                    }
                }
            }
        }
    }
}

struct MapWeatherLegend: View {
    let hasWarnings: Bool
    let hasHazards: Bool
    let notices: [LocalizedStringKey]
    let synthetic: Bool
    let stale: Bool
    @Environment(\.dynamicTypeSize) private var textSize

    var body: some View {
        if hasWarnings || hasHazards || synthetic || stale || !notices.isEmpty {
            VStack(alignment: .leading, spacing: 4) {
                if hasWarnings || hasHazards {
                    let layout = textSize.isAccessibilitySize ? AnyLayout(VStackLayout(alignment: .leading)) : AnyLayout(HStackLayout())
                    layout {
                        if hasWarnings {
                            swatch("Official warnings", symbol: "triangle.fill", color: WeatherOverlayRenderer.warningColor)
                        }
                        if hasHazards {
                            swatch("StormWatch hazards", symbol: "circle.fill", color: WeatherOverlayRenderer.hazardColor)
                        }
                    }
                }
                if synthetic { Label("Synthetic weather", systemImage: "testtube.2") }
                if stale { Label("Stale weather reports", systemImage: "clock.badge.exclamationmark") }
                ForEach(Array(notices.enumerated()), id: \.offset) { _, notice in
                    Label(notice, systemImage: "info.circle")
                }
            }
            .font(.caption)
            .padding(8)
            .background(Color(uiColor: .systemBackground), in: RoundedRectangle(cornerRadius: 12))
        }
    }

    private func swatch(_ title: LocalizedStringKey, symbol: String, color: UIColor) -> some View {
        Label {
            Text(title)
        } icon: {
            Image(systemName: symbol)
                .font(.caption2)
                .foregroundStyle(Color(uiColor: color))
                .padding(4)
                .background(.black, in: Circle())
                .accessibilityHidden(true)
        }
    }
}

struct MapWeatherFeatureDetails: View {
    let feature: MapWeatherFeature
    let temperatureScale: TemperatureScale
    let cached: CachedWeatherStatus?

    var body: some View {
        List {
            if let cached { CachedWeatherNotice(status: cached) }
            HazardDetails(
                hazard: feature.hazard, warning: feature.officialWarning, temperatureScale: temperatureScale
            )
        }
        .navigationTitle(feature.officialWarning == nil ? "Hazard details" : "Official warning")
        .navigationBarTitleDisplayMode(.inline)
    }
}
