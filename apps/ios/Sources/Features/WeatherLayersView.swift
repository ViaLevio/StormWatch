import SwiftUI

struct WeatherLayersView: View {
    let client: any WeatherAPIClient
    let location: WeatherLocation
    let locationSection: WeatherLocationSection
    let preferences: MapPreferences
    @State private var catalog = WeatherLoader<LayerResponse>()

    var body: some View {
        List {
            locationSection

            WeatherLoadContent(state: catalog.state, fetch: load) { response in
                if response.stale || response.partial {
                    Section {
                        FeedStatus(stale: response.stale, partial: response.partial)
                    }
                }
                let visibleLayers = response.layers.filter { preferences.isLayerVisible($0.id) }
                if response.layers.isEmpty {
                    Text("No weather layers available.").foregroundStyle(.secondary)
                } else if visibleLayers.isEmpty {
                    Text("No layers selected.").foregroundStyle(.secondary)
                }
                ForEach(visibleLayers) { layer in
                    Section(layer.title) {
                        if layer.frames.isEmpty {
                            Text("No frames available.").foregroundStyle(.secondary)
                        }
                        ForEach(layer.frames) { frame in
                            VStack(alignment: .leading, spacing: 4) {
                                if let observedAt = frame.observedAt {
                                    LabeledContent("Observed") {
                                        Text(observedAt, format: .dateTime.month().day().hour().minute())
                                    }
                                    .accessibilityElement(children: .combine)
                                    .accessibilityIdentifier("layer-frame-observed-time")
                                }
                                if let validAt = frame.validAt {
                                    LabeledContent("Forecast valid at") {
                                        Text(validAt, format: .dateTime.month().day().hour().minute())
                                    }
                                }
                                if frame.validAt == nil && frame.observedAt == nil {
                                    Text("Frame timestamp unavailable").foregroundStyle(.secondary)
                                }
                                FeedStatus(stale: frame.stale, partial: false)
                            }
                        }
                        Text(layer.attribution).font(.footnote).foregroundStyle(.secondary)
                    }
                }
            }
        }
        .toolbar {
            if case .loaded(let response) = catalog.state, !response.layers.isEmpty {
                ToolbarItem(placement: .primaryAction) {
                    Menu {
                        ForEach(response.layers) { layer in
                            Toggle(layer.title, isOn: Binding(
                                get: { preferences.isLayerVisible(layer.id) },
                                set: { preferences.setLayer(layer.id, visible: $0) }
                            ))
                        }
                    } label: {
                        Label("Layer preferences", systemImage: "line.3.horizontal.decrease.circle")
                    }
                }
            }
        }
        .task { await load() }
        .refreshable { await load() }
    }

    private func load() async {
        await catalog.load { try await client.layers(at: location) }
    }
}
