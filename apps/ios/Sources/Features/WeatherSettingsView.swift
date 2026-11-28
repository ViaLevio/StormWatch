import SwiftUI

struct WeatherSettingsView: View {
    private struct LocationDraft: Identifiable {
        let id = UUID()
        let point: WeatherLocation
        let name: String
    }

    let model: WeatherLocationModel
    let showOverview: () -> Void
    @State private var draft: LocationDraft?

    var body: some View {
        @Bindable var preferences = model.preferences
        Form {
            Section("Saved locations") {
                if preferences.savedLocations.isEmpty {
                    Text("No saved locations yet.").foregroundStyle(.secondary)
                }
                ForEach(preferences.savedLocations) { saved in
                    Button {
                        model.useManualLocation(saved.location)
                        showOverview()
                    } label: {
                        VStack(alignment: .leading, spacing: 4) {
                            Label(saved.name, systemImage: "mappin")
                            WeatherCoordinates(location: saved.location)
                        }
                    }
                    .accessibilityElement(children: .combine)
                }
                .onDelete { offsets in
                    let ids = offsets.map { preferences.savedLocations[$0].id }
                    for id in ids { preferences.removeSavedLocation(id) }
                }

                if let selection = model.selection, selection != .sofiaDemo {
                    let saved = preferences.savedLocation(at: selection.location)
                    Button {
                        draft = LocationDraft(point: selection.location, name: saved?.name ?? "")
                    } label: {
                        Label(
                            saved == nil ? "Save Selected Location" : "Rename Selected Location",
                            systemImage: saved == nil ? "plus" : "pencil"
                        )
                    }
                } else {
                    Text("Choose a location on Overview or Map to save it.")
                        .foregroundStyle(.secondary)
                }
            }

            Section {
                Picker("Measurement units", selection: $preferences.temperatureScale) {
                    ForEach(TemperatureScale.allCases) { scale in
                        Text(scale.label).tag(scale)
                    }
                }
                .pickerStyle(.menu)
                .accessibilityIdentifier("temperature-units")

                Picker("Search radius", selection: $preferences.radius) {
                    ForEach(WeatherRadius.allCases) { radius in
                        Text(radius.kilometers, format: .measurement(width: .abbreviated, usage: .asProvided))
                            .tag(radius)
                    }
                }
                .pickerStyle(.menu)
                .accessibilityIdentifier("settings-search-radius")
            } header: {
                Text("Measurements")
            } footer: {
                Text("Search radius applies to nearby hazards and warnings. Visibility is always shown in meters.")
            }

            Section("Alerts") {
                NavigationLink("Alert Preferences") {
                    WeatherAlertSettings(preferences: preferences)
                }
            }
        }
        .navigationTitle("Settings")
        .toolbar {
            if !preferences.savedLocations.isEmpty {
                ToolbarItem(placement: .primaryAction) { EditButton() }
            }
        }
        .sheet(item: $draft) { draft in
            SaveWeatherLocationView(name: draft.name) { name in
                preferences.saveLocation(draft.point, named: name)
            }
        }
    }
}

private struct SaveWeatherLocationView: View {
    @Environment(\.dismiss) private var dismiss
    @State var name: String
    let save: (String) -> Void

    var body: some View {
        NavigationStack {
            Form {
                TextField("Location name", text: $name)
                    .textContentType(.location)
                    .submitLabel(.done)
                    .onSubmit(commit)
            }
            .navigationTitle("Saved Location")
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") { dismiss() }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save", action: commit)
                        .disabled(cleanName.isEmpty)
                }
            }
        }
    }

    private var cleanName: String { name.trimmingCharacters(in: .whitespacesAndNewlines) }

    private func commit() {
        guard !cleanName.isEmpty else { return }
        save(cleanName)
        dismiss()
    }
}

private struct WeatherAlertSettings: View {
    @Bindable var preferences: MapPreferences

    var body: some View {
        Form {
            Section {
                Label("Push notifications are planned for a later milestone.", systemImage: "bell.slash")
                Text("Your alert choices are saved on this device.")
                    .foregroundStyle(.secondary)
                Toggle("Opt in to future alerts", isOn: $preferences.alertsEnabled)
                    .accessibilityIdentifier("alert-preference-enabled")
            }
            Section("Hazard types") {
                ForEach(HazardType.allCases) { type in
                    Toggle(isOn: Binding(
                        get: { preferences.alertHazardTypes.contains(type) },
                        set: { preferences.setAlert(type, enabled: $0) }
                    )) {
                        Text(type.label)
                    }
                    .accessibilityIdentifier("alert-hazard-\(type.rawValue)")
                }
                .disabled(!preferences.alertsEnabled)
            }
        }
        .navigationTitle("Alert Preferences")
    }
}

extension TemperatureScale {
    var label: LocalizedStringKey {
        switch self {
        case .celsius: "Metric (Celsius)"
        case .fahrenheit: "Imperial (Fahrenheit)"
        }
    }
}

extension WeatherRadius {
    var kilometers: Measurement<UnitLength> {
        Measurement(value: Double(rawValue), unit: .kilometers)
    }
}

extension HazardType {
    var label: LocalizedStringKey {
        switch self {
        case .heavyRain: "Heavy Rain"
        case .thunderstorm: "Thunderstorm"
        case .strongWind: "Strong Wind"
        case .snow: "Snow"
        case .fog: "Fog"
        case .hail: "Hail"
        case .flood: "Flood"
        case .extremeTemperature: "Extreme Temperature"
        case .other: "Other"
        }
    }
}
