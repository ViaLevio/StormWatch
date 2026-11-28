import MapLibre
import SwiftUI

struct WeatherMapCanvas: UIViewRepresentable {
    struct Focus: Equatable {
        let point: WeatherLocation
        private let id = UUID()
    }

    let styleURL: URL
    let countriesURL: URL
    let initialViewport: MapViewport
    let focus: Focus?
    let selection: WeatherLocationSelection?
    let deviceFix: DeviceLocationFix?
    let radius: WeatherRadius
    let onViewportChange: (MapViewport, Bool) -> Void
    let onSelect: (WeatherLocation) -> Void
    let onStyleReady: () -> Void

    func makeCoordinator() -> Coordinator {
        Coordinator(canvas: self)
    }

    func makeUIView(context: Context) -> MLNMapView {
        let map = MLNMapView(frame: .zero, styleURL: styleURL)
        map.delegate = context.coordinator
        map.logoView.isHidden = true
        map.attributionButton.isHidden = true
        map.isPitchEnabled = false
        map.maximumZoomLevel = 12
        map.minimumZoomLevel = 1
        map.accessibilityIdentifier = "stormwatch-native-map"
        map.setCenter(Self.coordinate(initialViewport.center), zoomLevel: initialViewport.zoom, animated: false)
        map.setDirection(initialViewport.direction, animated: false)

        let press = UILongPressGestureRecognizer(target: context.coordinator, action: #selector(Coordinator.selectPoint(_:)))
        map.addGestureRecognizer(press)
        return map
    }

    func updateUIView(_ map: MLNMapView, context: Context) {
        let coordinator = context.coordinator
        coordinator.canvas = self
        coordinator.renderSelection()
        if let focus, coordinator.lastFocus != focus {
            coordinator.lastFocus = focus
            map.setCenter(Self.coordinate(focus.point), animated: !UIAccessibility.isReduceMotionEnabled)
        }
    }

    private static func coordinate(_ point: WeatherLocation) -> CLLocationCoordinate2D {
        let limit = SearchRadiusGeometry.mercatorLatitudeLimit
        return CLLocationCoordinate2D(latitude: min(max(point.latitude, -limit), limit), longitude: point.longitude)
    }

    final class Coordinator: NSObject, MLNMapViewDelegate {
        var canvas: WeatherMapCanvas
        var lastFocus: Focus?
        private var radiusSource: MLNShapeSource?
        private var selectedSource: MLNShapeSource?
        private var deviceSource: MLNShapeSource?
        private var renderedSelection: WeatherLocationSelection?
        private var renderedRadius: WeatherRadius?
        private var renderedDevice: DeviceLocationFix?

        init(canvas: WeatherMapCanvas) {
            self.canvas = canvas
        }

        func mapView(_ mapView: MLNMapView, didFinishLoading style: MLNStyle) {
            let land = MLNShapeSource(identifier: "countries", url: canvas.countriesURL, options: nil)
            style.addSource(land)
            let countryFill = MLNFillStyleLayer(identifier: "country-fill", source: land)
            countryFill.fillColor = NSExpression(forConstantValue: UIColor(red: 0.20, green: 0.32, blue: 0.36, alpha: 1))
            style.addLayer(countryFill)
            let countryBorder = MLNLineStyleLayer(identifier: "country-border", source: land)
            countryBorder.lineColor = NSExpression(forConstantValue: UIColor(red: 0.40, green: 0.53, blue: 0.53, alpha: 1))
            countryBorder.lineWidth = NSExpression(forConstantValue: 0.9)
            style.addLayer(countryBorder)

            let radius = MLNShapeSource(identifier: "search-radius", shape: nil, options: nil)
            style.addSource(radius)
            let fill = MLNFillStyleLayer(identifier: "search-radius-fill", source: radius)
            fill.fillColor = NSExpression(forConstantValue: UIColor.systemTeal)
            fill.fillOpacity = NSExpression(forConstantValue: 0.24)
            style.addLayer(fill)
            let outline = MLNLineStyleLayer(identifier: "search-radius-outline", source: radius)
            outline.lineColor = NSExpression(forConstantValue: UIColor.systemTeal)
            outline.lineWidth = NSExpression(forConstantValue: 2.0)
            style.addLayer(outline)

            radiusSource = radius
            selectedSource = addMarker("selected-location", color: .systemOrange, radius: 10, to: style)
            deviceSource = addMarker("device-location", color: .systemBlue, radius: 6, to: style)
            renderedRadius = nil
            renderedDevice = nil
            renderSelection()
            DispatchQueue.main.async { [weak self] in self?.canvas.onStyleReady() }
        }

        func renderSelection() {
            guard let radiusSource, let selectedSource, let deviceSource else { return }
            if renderedSelection != canvas.selection || renderedRadius != canvas.radius {
                renderedSelection = canvas.selection
                renderedRadius = canvas.radius
                radiusSource.shape = canvas.selection.map { selection in
                    let polygons = SearchRadiusGeometry.rings(around: selection.location, radius: canvas.radius).map { ring in
                        var coordinates = ring.map {
                            CLLocationCoordinate2D(latitude: $0.latitude, longitude: $0.longitude)
                        }
                        return MLNPolygonFeature(coordinates: &coordinates, count: UInt(coordinates.count))
                    }
                    return MLNShapeCollectionFeature(shapes: polygons)
                }
                switch canvas.selection {
                case .manual(let point): selectedSource.shape = marker(at: point)
                case .sofiaDemo: selectedSource.shape = marker(at: .sofia)
                case .device, nil: selectedSource.shape = nil
                }
            }
            if renderedDevice != canvas.deviceFix {
                renderedDevice = canvas.deviceFix
                deviceSource.shape = canvas.deviceFix.flatMap { marker(at: $0.location) }
            }
        }

        @objc func selectPoint(_ recognizer: UILongPressGestureRecognizer) {
            guard recognizer.state == .began, let map = recognizer.view as? MLNMapView else { return }
            let coordinate = map.convert(recognizer.location(in: map), toCoordinateFrom: map)
            guard let point = Self.location(at: coordinate) else { return }
            canvas.onSelect(point)
        }

        func mapView(_ mapView: MLNMapView, regionDidChangeWith reason: MLNCameraChangeReason, animated: Bool) {
            guard let point = Self.location(at: mapView.centerCoordinate) else { return }
            let viewport = MapViewport(
                latitude: point.latitude, longitude: point.longitude, zoom: mapView.zoomLevel, direction: mapView.direction
            )
            let gestures: MLNCameraChangeReason = [
                .resetNorth, .gesturePan, .gesturePinch, .gestureRotate, .gestureZoomIn,
                .gestureZoomOut, .gestureOneFingerZoom
            ]
            let userInitiated = !reason.intersection(gestures).isEmpty
            DispatchQueue.main.async { [weak self] in self?.canvas.onViewportChange(viewport, userInitiated) }
        }

        private func addMarker(_ identifier: String, color: UIColor, radius: Double, to style: MLNStyle) -> MLNShapeSource {
            let source = MLNShapeSource(identifier: identifier, shape: nil, options: nil)
            style.addSource(source)
            let layer = MLNCircleStyleLayer(identifier: identifier, source: source)
            layer.circleColor = NSExpression(forConstantValue: color)
            layer.circleRadius = NSExpression(forConstantValue: radius)
            layer.circleStrokeColor = NSExpression(forConstantValue: UIColor.white)
            layer.circleStrokeWidth = NSExpression(forConstantValue: 2.0)
            style.addLayer(layer)
            return source
        }

        private func marker(at point: WeatherLocation) -> MLNPointFeature? {
            guard SearchRadiusGeometry.isRenderable(point) else { return nil }
            let marker = MLNPointFeature()
            marker.coordinate = WeatherMapCanvas.coordinate(point)
            return marker
        }

        private static func location(at coordinate: CLLocationCoordinate2D) -> WeatherLocation? {
            guard (-90...90).contains(coordinate.latitude), coordinate.longitude.isFinite else { return nil }
            let wrapped = (coordinate.longitude + 180).truncatingRemainder(dividingBy: 360)
            let longitude = (wrapped < 0 ? wrapped + 360 : wrapped) - 180
            return WeatherLocation(latitude: coordinate.latitude, longitude: longitude)
        }
    }
}
