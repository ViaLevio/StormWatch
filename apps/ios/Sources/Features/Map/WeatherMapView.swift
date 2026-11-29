import SwiftUI

struct WeatherMapView: View {
    private struct LoadRequest: Equatable {
        let location: WeatherLocation?
        let refresh: UUID?
    }

    private struct SelectedReport: Identifiable {
        let feature: MapWeatherFeature
        let cached: CachedWeatherStatus?
        var id: String { feature.id }
    }

    let model: WeatherLocationModel
    let editLocation: () -> Void
    private let resolver: RasterFrameResolver
    @State private var weather: MapWeatherModel
    @State private var weatherSheet = false
    @State private var featureDetails: SelectedReport?
    @State private var frameID: String?
    @State private var imageryOpacity = 0.7
    @State private var tileError = false
    @State private var refreshID: UUID?
    @State private var initialViewport: MapViewport
    @State private var visibleViewport: MapViewport
    @State private var focus: WeatherMapCanvas.Focus?
    @State private var styleReady = false

    init(
        model: WeatherLocationModel, client: any WeatherAPIClient, isDemo: Bool, backendURL: URL?,
        editLocation: @escaping () -> Void
    ) {
        self.model = model
        self.editLocation = editLocation
        resolver = RasterFrameResolver(isDemo: isDemo, backendURL: backendURL)
        _weather = State(initialValue: MapWeatherModel(client: client))

        let viewport: MapViewport
        if model.selection == .sofiaDemo {
            let point = WeatherLocation.sofia
            viewport = MapViewport(latitude: point.latitude, longitude: point.longitude, zoom: 6.8, direction: 0)
        } else if let saved = model.preferences.viewport {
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
        TimelineView(.periodic(from: .now, by: 10)) { context in
            mapContent(at: context.date)
        }
        .navigationTitle("Weather map")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                Button { weatherSheet = true } label: {
                    Label("Weather Layers", systemImage: "square.3.layers.3d")
                }
            }
        }
        .sheet(isPresented: $weatherSheet) {
            MapWeatherOptions(
                weather: weather, preferences: model.preferences, location: query,
                refresh: { refreshID = UUID() }, opacity: $imageryOpacity
            )
        }
        .sheet(item: $featureDetails) { report in
            NavigationStack {
                MapWeatherFeatureDetails(
                    feature: report.feature, temperatureScale: model.preferences.temperatureScale,
                    cached: report.cached
                )
                    .toolbar {
                        ToolbarItem(placement: .confirmationAction) {
                            Button("Done") { featureDetails = nil }
                        }
                    }
            }
        }
        .task(id: LoadRequest(location: query, refresh: refreshID)) { await weather.load(at: query) }
        .onChange(of: model.preferences.imageryLayerID) { _, _ in frameID = nil }
        .onChange(of: model.mapFocusPoint) { _, point in
            if let point { focus = WeatherMapCanvas.Focus(point: point) }
        }
    }

    private var query: WeatherLocation? {
        model.selection.map { model.preferences.weatherLocation(for: $0.location) }
    }

    private var catalog: WeatherLayerCatalog? {
        guard weather.location == query, case .loaded(let value) = weather.catalog.state else { return nil }
        return value
    }

    private var activeLayer: WeatherLayerTimeline? {
        guard let id = model.preferences.imageryLayerID, model.preferences.isLayerVisible(id) else { return nil }
        return catalog?.layers.first { $0.id == id }
    }

    private func feed(
        _ state: WeatherLoader<MapWeatherFeed>.State, visibilityID: String
    ) -> MapWeatherFeed? {
        guard weather.location == query, model.preferences.isLayerVisible(visibilityID),
              case .loaded(let value) = state else { return nil }
        return value
    }

    private var notices: [LocalizedStringKey] {
        guard query != nil else { return [] }
        guard weather.location == query else { return ["Loading weather layers"] }
        var result: [LocalizedStringKey] = []
        let warnings = model.preferences.isLayerVisible(MapWeatherVisibility.warnings)
            ? MapWeatherReportNotice(state: weather.warnings.state) : nil
        let hazards = model.preferences.isLayerVisible(MapWeatherVisibility.hazards)
            ? MapWeatherReportNotice(state: weather.hazards.state) : nil

        if warnings == .unavailable { result.append("Official warnings unavailable") }
        if warnings == .incomplete { result.append("Official warnings incomplete") }
        if hazards == .unavailable { result.append("StormWatch hazards unavailable") }
        if hazards == .incomplete { result.append("StormWatch hazards incomplete") }
        if case .failed = weather.catalog.state { result.append("Imagery catalog unavailable") }
        if weather.catalog.cached != nil { result.append("Cached imagery catalog · May be out of date") }
        if model.preferences.isLayerVisible(MapWeatherVisibility.warnings), weather.warnings.cached != nil {
            result.append("Cached official warnings · May be out of date")
        }
        if model.preferences.isLayerVisible(MapWeatherVisibility.hazards), weather.hazards.cached != nil {
            result.append("Cached StormWatch hazards · May be out of date")
        }
        if catalog?.partial == true { result.append("Imagery catalog incomplete") }
        if let active = model.preferences.imageryLayerID, model.preferences.isLayerVisible(active),
           let catalog, !catalog.layers.contains(where: { $0.id == active && !$0.frames.isEmpty }) {
            result.append("Selected imagery is unavailable for this location")
        }
        if weather.isLoading || warnings == .loading || hazards == .loading {
            result.append("Loading weather layers")
        }
        return result
    }

    @ViewBuilder
    private func mapContent(at now: Date) -> some View {
        let layer = activeLayer
        let index = layer.flatMap { value in value.frames.firstIndex { $0.id == frameID } ?? value.frames.indices.last }
        let frame = layer.flatMap { value in index.map { value.frames[$0] } }
        let availability = frame.flatMap { value in query.map { resolver.resolve(value.descriptor, at: $0, now: now) } }
        let imagery: RasterFrameSource? = if case .available(let source) = availability { source } else { nil }
        let hazards = feed(weather.hazards.state, visibilityID: MapWeatherVisibility.hazards)
        let warnings = feed(weather.warnings.state, visibilityID: MapWeatherVisibility.warnings)
        let features = (warnings?.features ?? []) + (hazards?.features ?? [])
        let usesSyntheticWeather = features.contains { $0.hazard.source.provider == "fixture" }

        if let styleURL = Bundle.main.url(forResource: "basemap", withExtension: "json"),
           let countriesURL = Bundle.main.url(forResource: "countries", withExtension: "geojson") {
            WeatherMapCanvas(
                styleURL: styleURL, countriesURL: countriesURL, initialViewport: initialViewport, focus: focus,
                selection: model.selection, deviceFix: model.deviceFix, radius: model.preferences.radius,
                imagery: imagery, imageryOpacity: imageryOpacity, hazards: hazards?.geometries,
                warnings: warnings?.geometries, onWeatherFeature: { id in
                    if let feature = features.first(where: { $0.id == id }) {
                        featureDetails = SelectedReport(
                            feature: feature,
                            cached: feature.officialWarning == nil ? weather.hazards.cached : weather.warnings.cached
                        )
                    }
                }, onTileError: { tileError = $0 }, onViewportChange: viewportChanged, onSelect: selectOnMap,
                onStyleReady: { styleReady = true }
            )
            .overlay { crosshair }
            .overlay(alignment: .top) {
                VStack(spacing: 8) {
                    locationCard
                    if let layer, let index, let availability {
                        MapWeatherFrameBar(
                            layer: layer, index: index, availability: availability,
                            catalogStale: catalog?.stale == true || weather.catalog.cached != nil, tileError: tileError, mapCenter: visibleViewport.center,
                            selectFrame: { frameID = layer.frames[$0].id }
                        )
                    }
                    MapWeatherLegend(
                        hasWarnings: !(warnings?.features.isEmpty ?? true),
                        hasHazards: !(hazards?.features.isEmpty ?? true), notices: notices,
                        synthetic: usesSyntheticWeather, stale: hazards?.stale == true || warnings?.stale == true
                    )
                }
                .padding()
            }
            .safeAreaInset(edge: .bottom, spacing: 0) { controls.padding() }
        } else {
            ContentUnavailableView("Map Unavailable", systemImage: "map")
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
                case .manual(let point):
                    if let saved = model.preferences.savedLocation(at: point) {
                        Label(saved.name, systemImage: "mappin")
                    } else {
                        Label("Selected location", systemImage: "mappin")
                    }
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
                    Picker("Measurement units", selection: Binding(
                        get: { model.preferences.temperatureScale }, set: { model.preferences.temperatureScale = $0 }
                    )) {
                        ForEach(TemperatureScale.allCases) { scale in
                            Text(scale.label).tag(scale)
                        }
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
