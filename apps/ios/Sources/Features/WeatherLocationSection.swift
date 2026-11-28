import SwiftUI

struct WeatherLocationSection: View {
    let model: WeatherLocationModel
    let isDemo: Bool
    let editLocation: () -> Void

    var body: some View {
        Section("Location") {
            switch model.selection {
            case .device(let location):
                coordinates(for: location, title: "Current location", icon: "location.fill")
            case .manual(let location):
                coordinates(for: location, title: "Entered location", icon: "mappin")
            case .sofiaDemo:
                Label("Sofia demo location", systemImage: "mappin")
            case nil:
                Text("Choose a location to see the weather.")
                    .foregroundStyle(.secondary)
            }

            switch model.activity {
            case .idle:
                EmptyView()
            case .requestingPermission:
                ProgressView("Waiting for location permission")
            case .locating:
                ProgressView("Finding your location")
            case .failed(let failure):
                Label(message(for: failure), systemImage: "location.slash")
                    .foregroundStyle(.secondary)
            }

            Button(action: model.useCurrentLocation) {
                Label("Use Current Location", systemImage: "location")
            }
            .disabled(model.isBusy)

            Button(action: editLocation) {
                Label("Enter Coordinates", systemImage: "mappin")
            }
        }

        if isDemo {
            Section {
                DemoWeatherLabel()
                if model.selection?.location.isInDemoCoverage != true {
                    Text(model.selection == nil
                         ? "Demo weather covers Sofia, Bulgaria."
                         : "Demo weather is unavailable here. The fixtures cover Sofia, Bulgaria.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
                if model.selection != .sofiaDemo {
                    Button("Try Sofia Demo", action: model.useSofiaDemo)
                }
            }
        }
    }

    private func coordinates(for location: WeatherLocation, title: LocalizedStringKey, icon: String) -> some View {
        VStack(alignment: .leading) {
            Label(title, systemImage: icon)
            Text("\(location.latitude, format: .number.precision(.fractionLength(3)))°, \(location.longitude, format: .number.precision(.fractionLength(3)))°")
                .font(.footnote)
                .foregroundStyle(.secondary)
        }
    }

    private func message(for failure: LocationFailure) -> LocalizedStringKey {
        switch failure {
        case .denied: "Location access is off. Enable it in Settings or enter coordinates."
        case .restricted: "Location access is restricted on this device. Enter coordinates to continue."
        case .unavailable: "Your location is unavailable. Try again or enter coordinates."
        case .timedOut: "Finding your location took too long. Try again or enter coordinates."
        }
    }
}

struct ManualLocationView: View {
    @Environment(\.dismiss) private var dismiss
    @State private var latitude = ""
    @State private var longitude = ""
    let onSelect: (WeatherLocation) -> Void

    private var location: WeatherLocation? {
        WeatherLocation(latitudeText: latitude, longitudeText: longitude)
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    coordinateField("Latitude", text: $latitude)
                    coordinateField("Longitude", text: $longitude)
                } footer: {
                    Text("Enter a latitude from −90 to 90 and a longitude from −180 to 180.")
                }
            }
            .navigationTitle("Enter Coordinates")
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") { dismiss() }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Use Location") {
                        if let location {
                            onSelect(location)
                            dismiss()
                        }
                    }
                    .disabled(location == nil)
                }
            }
        }
    }

    private func coordinateField(_ title: LocalizedStringKey, text: Binding<String>) -> some View {
        TextField(title, text: text)
            #if os(iOS)
            .keyboardType(.numbersAndPunctuation)
            #endif
    }
}
