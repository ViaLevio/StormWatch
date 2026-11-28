import MapLibre
import UIKit

final class WeatherOverlayRenderer {
    static let warningColor = UIColor.systemPink
    static let hazardColor = UIColor.systemYellow

    private let hazards = VectorOverlay(identifier: "app-hazards", color: hazardColor)
    private let warnings = VectorOverlay(identifier: "official-warnings", color: warningColor)
    private var rasterSources: [MLNSource] = []
    private var rasterLayers: [MLNRasterStyleLayer] = []
    private var lastRaster: RasterFrameSource?
    private var lastOpacity: Double?
    private var failedTiles: Set<TileID> = []

    private struct TileID: Hashable {
        let sourceID: String
        let x: Int
        let y: Int
        let z: Int
    }

    func install(in style: MLNStyle, below markerLayer: MLNStyleLayer) {
        lastRaster = nil
        lastOpacity = nil
        rasterSources = []
        rasterLayers = []
        failedTiles.removeAll()
        hazards.install(in: style, below: markerLayer)
        warnings.install(in: style, below: markerLayer)
    }

    func updateVectors(hazards hazardShapes: Data?, warnings warningShapes: Data?) {
        hazards.update(hazardShapes)
        warnings.update(warningShapes)
    }

    /// Returns whether the frame changed and whether a bundled image could not be loaded.
    func updateRaster(
        _ raster: RasterFrameSource?, opacity: Double, in style: MLNStyle, below anchor: MLNStyleLayer
    ) -> (changed: Bool, unavailable: Bool) {
        if raster == lastRaster {
            if opacity != lastOpacity { setOpacity(opacity) }
            return (false, false)
        }

        lastRaster = raster
        for layer in rasterLayers { style.removeLayer(layer) }
        for source in rasterSources { style.removeSource(source) }
        rasterSources = []
        rasterLayers = []
        failedTiles.removeAll()
        guard let raster else { return (true, false) }

        let identifier = "weather-imagery-\(UUID())"
        switch raster {
        case .xyz(let template, let bounds, let maximumZoom):
            rasterSources = bounds.segments.enumerated().map { index, segment in
                let bounds = MLNCoordinateBounds(
                    sw: CLLocationCoordinate2D(latitude: segment.south, longitude: segment.west),
                    ne: CLLocationCoordinate2D(latitude: segment.north, longitude: segment.east)
                )
                var options: [MLNTileSourceOption: Any] = [
                    .coordinateBounds: NSValue(mlnCoordinateBounds: bounds), .tileSize: 256
                ]
                if let maximumZoom { options[.maximumZoomLevel] = maximumZoom }
                return MLNRasterTileSource(
                    identifier: "\(identifier)-\(index)", tileURLTemplates: [template], options: options
                )
            }
        case .bundled(let name, let bounds):
            guard let url = Bundle.main.url(forResource: name, withExtension: "png"),
                  let image = UIImage(contentsOfFile: url.path) else { return (true, true) }
            let quad = MLNCoordinateQuadMake(
                CLLocationCoordinate2D(latitude: bounds.north, longitude: bounds.west),
                CLLocationCoordinate2D(latitude: bounds.south, longitude: bounds.west),
                CLLocationCoordinate2D(latitude: bounds.south, longitude: bounds.east),
                CLLocationCoordinate2D(latitude: bounds.north, longitude: bounds.east)
            )
            rasterSources = [MLNImageSource(identifier: identifier, coordinateQuad: quad, image: image)]
        }

        for source in rasterSources {
            style.addSource(source)
            let layer = MLNRasterStyleLayer(identifier: source.identifier, source: source)
            layer.rasterFadeDuration = NSExpression(forConstantValue: 0)
            style.insertLayer(layer, below: anchor)
            rasterLayers.append(layer)
        }
        setOpacity(opacity)
        return (true, false)
    }

    func updateTileStatus(_ operation: MLNTileOperation, sourceID: String, x: Int, y: Int, z: Int) -> Bool? {
        guard rasterSources.contains(where: { $0.identifier == sourceID }) else { return nil }
        let hadErrors = !failedTiles.isEmpty
        let tile = TileID(sourceID: sourceID, x: x, y: y, z: z)
        switch operation {
        case .error:
            if failedTiles.count < 128 { failedTiles.insert(tile) }
        case .endParse:
            failedTiles.remove(tile)
        default:
            return nil
        }
        let hasErrors = !failedTiles.isEmpty
        return hasErrors == hadErrors ? nil : hasErrors
    }

    func clearTileErrors() -> Bool {
        guard !failedTiles.isEmpty else { return false }
        failedTiles.removeAll()
        return true
    }

    func featureID(at point: CGPoint, in map: MLNMapView) -> String? {
        let rect = CGRect(x: point.x - 10, y: point.y - 10, width: 20, height: 20)
        for overlay in [warnings, hazards] {
            let features = map.visibleFeatures(in: rect, styleLayerIdentifiers: overlay.layerIDs)
            if let id = features.first?.attribute(forKey: "id") as? String { return id }
        }
        return nil
    }

    private func setOpacity(_ opacity: Double) {
        lastOpacity = opacity
        for layer in rasterLayers {
            layer.rasterOpacity = NSExpression(forConstantValue: opacity)
        }
    }

    private final class VectorOverlay {
        let layerIDs: Set<String>
        private let identifier: String
        private let color: UIColor
        private var source: MLNShapeSource?
        private var currentData: Data?

        init(identifier: String, color: UIColor) {
            self.identifier = identifier
            self.color = color
            layerIDs = ["\(identifier)-fill", "\(identifier)-outline", "\(identifier)-point"]
        }

        func install(in style: MLNStyle, below markerLayer: MLNStyleLayer) {
            let source = MLNShapeSource(identifier: identifier, shape: nil, options: nil)
            style.addSource(source)
            self.source = source
            currentData = nil

            let fill = MLNFillStyleLayer(identifier: "\(identifier)-fill", source: source)
            fill.fillColor = NSExpression(forConstantValue: color)
            fill.fillOpacity = NSExpression(forConstantValue: 0.21)
            style.insertLayer(fill, below: markerLayer)

            let outline = MLNLineStyleLayer(identifier: "\(identifier)-outline", source: source)
            outline.lineColor = NSExpression(forConstantValue: color)
            outline.lineWidth = NSExpression(forConstantValue: 2.5)
            style.insertLayer(outline, below: markerLayer)

            let point = MLNCircleStyleLayer(identifier: "\(identifier)-point", source: source)
            point.predicate = NSPredicate(format: "$geometryType == %@", "Point")
            point.circleColor = NSExpression(forConstantValue: color)
            point.circleStrokeColor = NSExpression(forConstantValue: UIColor.black)
            point.circleStrokeWidth = NSExpression(forConstantValue: 1)
            point.circleRadius = NSExpression(forConstantValue: 5)
            style.insertLayer(point, below: markerLayer)
        }

        func update(_ data: Data?) {
            guard let source, currentData != data else { return }
            currentData = data
            source.shape = data.flatMap { try? MLNShape(data: $0, encoding: String.Encoding.utf8.rawValue) }
        }
    }
}
