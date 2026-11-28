import SwiftUI

struct WeatherLayersView: View {
    let client: any WeatherAPIClient
    let location: WeatherLocation
    let locationSection: WeatherLocationSection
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
                if response.layers.isEmpty {
                    Text("No weather layers available.").foregroundStyle(.secondary)
                }
                ForEach(response.layers) { layer in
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
        .task { await load() }
        .refreshable { await load() }
    }

    private func load() async {
        await catalog.load { try await client.layers(at: location) }
    }
}
