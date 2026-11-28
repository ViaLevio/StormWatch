import SwiftUI

struct WeatherMapView: View {
    let model: WeatherLocationModel
    let editLocation: () -> Void
    @State private var initialViewport: MapViewport
    @State private var visibleViewport: MapViewport
    @State private var focus: WeatherMapCanvas.Focus?
    @State private var styleReady = false

    init(model: WeatherLocationModel, editLocation: @escaping () -> Void) {
        self.model = model
        self.editLocation = editLocation

        let viewport: MapViewport
        if let saved = model.preferences.viewport {
            viewport = saved
        } else if let point = model.selection?.location {
            viewport = MapViewport(latitude: point.latitude, longitude: point.longitude, zoom: 6.8, direction: 0)
        } else {
            viewport = .initial
        }
        _initialViewport = State(initialValue: viewport)
        _visibleViewport = State(initialValue: viewport)
    }

    var body: some View {
        Group {
            if let styleURL = Bundle.main.url(forResource: "basemap", withExtension: "json"),
               let countriesURL = Bundle.main.url(forResource: "countries", withExtension: "geojson") {
                WeatherMapCanvas(
                    styleURL: styleURL,
                    countriesURL: countriesURL,
                    initialViewport: initialViewport,
                    focus: focus,
                    selection: model.selection,
                    deviceFix: model.deviceFix,
                    radius: model.preferences.radius,
                    onViewportChange: viewportChanged,
                    onSelect: selectOnMap,
                    onStyleReady: { styleReady = true }
                )
                .overlay { crosshair }
                .overlay(alignment: .top) { locationCard.padding() }
                .overlay(alignment: .bottom) { controls.padding() }
            } else {
                ContentUnavailableView("Map Unavailable", systemImage: "map")
            }
        }
        .navigationTitle("Weather map")
        .navigationBarTitleDisplayMode(.inline)
        .onChange(of: model.mapFocusPoint) { _, point in
            if let point { focus = WeatherMapCanvas.Focus(point: point) }
        }
    }

    private var crosshair: some View {
        Image(systemName: "plus")
            .font(.system(size: 20, weight: .medium))
            .foregroundStyle(.white)
            .shadow(color: .black.opacity(0.8), radius: 3)
            .allowsHitTesting(false)
            .accessibilityHidden(true)
    }

    private var locationCard: some View {
        HStack(alignment: .top) {
            VStack(alignment: .leading, spacing: 4) {
                switch model.selection {
                case .device: Label("Current location", systemImage: "location.fill")
                case .manual: Label("Selected location", systemImage: "mappin")
                case .sofiaDemo: Label("Sofia demo location", systemImage: "mappin")
                case nil: Text("Choose a location")
                }

                if let point = model.selection?.location {
                    Text("\(point.latitude, format: .number.precision(.fractionLength(3)))°, \(point.longitude, format: .number.precision(.fractionLength(3)))°")
                        .font(.caption.monospacedDigit())
                        .accessibilityIdentifier("map-selected-coordinates")
                    if !SearchRadiusGeometry.isRenderable(point) {
                        Text("This location is outside the basemap’s latitude range.")
                            .font(.caption)
                    }
                }
                switch model.activity {
                case .requestingPermission: Text("Waiting for location permission")
                case .locating: Text("Finding your location…")
                case .failed(let failure): Text(failure.message)
                case .idle:
                    if let fix = model.deviceFix {
                        if fix.isReducedAccuracy {
                            Text("Approximate device location")
                        } else {
                            Text("Device accuracy ±\(fix.horizontalAccuracyMeters, format: .number.precision(.fractionLength(0))) m")
                        }
                    }
                }
            }
            .font(.subheadline)
            Spacer(minLength: 8)
            Button(action: recenter) {
                Image(systemName: "location.fill")
                    .font(.body.weight(.semibold))
                    .frame(width: 44, height: 44)
            }
            .accessibilityLabel("Recenter on current location")
            .disabled(model.isBusy)
        }
        .padding(12)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 14))
    }

    private var controls: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Touch and hold the map to select a point.")
                .font(.caption)
                .foregroundStyle(.secondary)

            HStack(spacing: 12) {
                Button("Use Map Center") { selectOnMap(visibleViewport.center) }
                    .buttonStyle(.borderedProminent)
                    .disabled(!styleReady)
                    .accessibilityIdentifier("select-map-center")
                Menu {
                    Button("Enter Coordinates", action: editLocation)
                    Picker("Temperature", selection: Binding(
                        get: { model.preferences.temperatureScale }, set: { model.preferences.temperatureScale = $0 }
                    )) {
                        Text("Celsius").tag(TemperatureScale.celsius)
                        Text("Fahrenheit").tag(TemperatureScale.fahrenheit)
                    }
                } label: {
                    Image(systemName: "slider.horizontal.3")
                        .frame(minWidth: 30, minHeight: 30)
                }
                .accessibilityLabel("Map preferences")
                Spacer(minLength: 0)
            }

            HStack {
                Text("Search radius").font(.subheadline)
                Spacer()
                Menu {
                    Picker("Search radius", selection: Binding(
                        get: { model.preferences.radius }, set: { model.preferences.radius = $0 }
                    )) {
                        ForEach(WeatherRadius.allCases) { radius in
                            Text("\(radius.rawValue) km").tag(radius)
                        }
                    }
                } label: {
                    Label("\(model.preferences.radius.rawValue) km", systemImage: "chevron.up.chevron.down")
                        .font(.subheadline.weight(.semibold))
                }
                .accessibilityIdentifier("map-search-radius")
            }

            Link("Made with Natural Earth", destination: URL(string: "https://www.naturalearthdata.com/about/terms-of-use/")!)
                .font(.caption2)
        }
        .padding(12)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 14))
    }

    private func viewportChanged(_ viewport: MapViewport, userInitiated: Bool) {
        visibleViewport = viewport
        if userInitiated { model.preferences.viewport = viewport }
    }

    private func selectOnMap(_ point: WeatherLocation) {
        model.useManualLocation(point)
        model.preferences.viewport = MapViewport(
            latitude: point.latitude, longitude: point.longitude, zoom: visibleViewport.zoom, direction: visibleViewport.direction
        )
    }

    private func recenter() {
        if let fix = model.deviceFix {
            focus = WeatherMapCanvas.Focus(point: fix.location)
        }
        model.useCurrentLocation()
    }
}
