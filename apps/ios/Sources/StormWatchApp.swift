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
                WeatherHome(client: LiveWeatherAPIClient(baseURL: url), isDemo: false, backendURL: url)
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
        case map
        case layers
        case settings
    }

    let client: any WeatherAPIClient
    let isDemo: Bool
    var backendURL: URL? = nil
    @State private var locationModel = WeatherLocationModel(
        service: CoreLocationService(), preferences: MapPreferences(defaults: .standard)
    )
    @State private var isEnteringCoordinates = false
    @State private var selectedTab = Tab.overview

    var body: some View {
        TabView(selection: $selectedTab) {
            weatherScreen("StormWatch") { location in
                WeatherOverview(
                    client: client, isDemo: isDemo, location: location, locationSection: locationSection,
                    temperatureScale: locationModel.preferences.temperatureScale
                )
            }
            .tabItem {
                Label("Overview", systemImage: "cloud.sun")
            }
            .tag(Tab.overview)

            NavigationStack {
                WeatherMapView(model: locationModel, client: client, isDemo: isDemo, backendURL: backendURL) {
                    isEnteringCoordinates = true
                }
            }
            .tabItem {
                Label("Map", systemImage: "map")
            }
            .tag(Tab.map)

            weatherScreen("Weather layers") { location in
                WeatherLayersView(
                    client: client, location: location, locationSection: locationSection,
                    preferences: locationModel.preferences
                )
            }
            .tabItem {
                Label("Layers", systemImage: "square.3.layers.3d")
            }
            .tag(Tab.layers)

            NavigationStack {
                WeatherSettingsView(model: locationModel) { selectedTab = .overview }
            }
            .tabItem {
                Label("Settings", systemImage: "gearshape")
            }
            .tag(Tab.settings)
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
                    let location = locationModel.preferences.weatherLocation(for: selection.location)
                    content(location).id(location)
                } else {
                    List { locationSection }
                }
            }
            .id(locationModel.selection)
            .navigationTitle(title)
        }
    }
}
