import SwiftUI

@main
struct StormWatchApp: App {
    private let configuration = Result { try WeatherConfiguration() }

    var body: some Scene {
        WindowGroup {
            switch configuration {
            case .success(.demo):
                if let directory = Bundle.main.resourceURL {
                    WeatherHome(client: MockWeatherAPIClient(fixtureDirectory: directory), isDemo: true)
                } else {
                    configurationError(WeatherAPIError.missingFixtures)
                }
            case .success(.backend(let url)):
                WeatherHome(client: LiveWeatherAPIClient(baseURL: url), isDemo: false)
            case .failure(let error):
                configurationError(error)
            }
        }
    }

    private func configurationError(_ error: Error) -> some View {
        ContentUnavailableView(
            "StormWatch Setup",
            systemImage: "exclamationmark.triangle",
            description: Text(error.localizedDescription)
        )
    }
}

private struct WeatherHome: View {
    private enum Tab: Hashable {
        case overview
        case layers
    }

    let client: any WeatherAPIClient
    let isDemo: Bool
    @State private var locationModel = WeatherLocationModel(service: CoreLocationService())
    @State private var isEnteringCoordinates = false
    @State private var selectedTab = Tab.overview

    var body: some View {
        TabView(selection: $selectedTab) {
            weatherScreen("StormWatch") { location in
                WeatherOverview(client: client, isDemo: isDemo, location: location, locationSection: locationSection)
            }
            .tabItem {
                Label("Overview", systemImage: "cloud.sun")
            }
            .tag(Tab.overview)

            weatherScreen("Weather layers") { location in
                WeatherLayersView(client: client, location: location, locationSection: locationSection)
            }
            .tabItem {
                Label("Layers", systemImage: "square.3.layers.3d")
            }
            .tag(Tab.layers)
        }
        .task { locationModel.start() }
        .sheet(isPresented: $isEnteringCoordinates) {
            ManualLocationView(onSelect: locationModel.useManualLocation)
        }
    }

    private var locationSection: WeatherLocationSection {
        WeatherLocationSection(model: locationModel, isDemo: isDemo) { isEnteringCoordinates = true }
    }

    private func weatherScreen<Content: View>(
        _ title: LocalizedStringKey, @ViewBuilder content: (WeatherLocation) -> Content
    ) -> some View {
        NavigationStack {
            Group {
                if let selection = locationModel.selection {
                    content(selection.location)
                } else {
                    List { locationSection }
                }
            }
            .id(locationModel.selection)
            .navigationTitle(title)
        }
    }
}
