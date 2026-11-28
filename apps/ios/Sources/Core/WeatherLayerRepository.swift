import Foundation

struct WeatherLayerRepository: Sendable {
    let client: any WeatherAPIClient

    func catalog(at location: WeatherLocation) async throws -> WeatherLayerCatalog {
        let response = try await client.layers(at: location)
        return WeatherLayerCatalog(
            layers: response.layers.map(WeatherLayerTimeline.init),
            stale: response.stale,
            partial: response.partial,
            unavailableSources: response.unavailableSources ?? []
        )
    }
}

struct WeatherLayerCatalog: Sendable {
    let layers: [WeatherLayerTimeline]
    let stale: Bool
    let partial: Bool
    let unavailableSources: [String]
}

struct WeatherLayerTimeline: Identifiable, Sendable {
    struct Frame: Identifiable, Sendable {
        enum Kind: Sendable {
            case observed
            case forecast
        }

        let descriptor: WeatherLayerFrame
        let time: Date
        let kind: Kind

        var id: String { descriptor.id }

        init?(_ descriptor: WeatherLayerFrame) {
            self.descriptor = descriptor
            switch (descriptor.observedAt, descriptor.validAt) {
            case (let date?, nil):
                time = date
                kind = .observed
            case (nil, let date?):
                time = date
                kind = .forecast
            default:
                return nil
            }
        }
    }

    let layer: WeatherLayer
    let frames: [Frame]

    var id: String { layer.id }
    var title: String { layer.title }
    var attribution: String { layer.attribution }

    init(layer: WeatherLayer) {
        self.layer = layer
        var seen: Set<String> = []
        frames = layer.frames.compactMap(Frame.init).sorted { first, second in
            if first.time == second.time { return first.id < second.id }
            return first.time < second.time
        }.filter { seen.insert($0.id).inserted }
    }
}

enum RasterFrameSource: Equatable {
    case xyz(template: String, bounds: WeatherBounds, maximumZoom: Int?)
    case bundled(name: String, bounds: WeatherBounds)

    var bounds: WeatherBounds {
        switch self {
        case .xyz(_, let bounds, _), .bundled(_, let bounds): bounds
        }
    }
}

enum RasterFrameAvailability: Equatable {
    case available(RasterFrameSource)
    case expired
    case unsupported
    case uncovered
    case unavailable
}

struct RasterFrameResolver {
    let isDemo: Bool
    let backendURL: URL?

    // This exact z/x/y tile covers Sofia. Its image corners are in WGS84.
    private static let demoTile = WeatherBounds(
        west: 22.5, south: 40.97989806962013, east: 28.125, north: 45.089035564831015
    )
    private static let demoNames: Set<String> = ["satellite-0", "satellite-1", "radar-0", "radar-1"]
    private static let requiredTokens = ["{z}", "{x}", "{y}"]
    private static let allowedTokens = requiredTokens + ["{ratio}", "{prefix}"]

    func resolve(_ frame: WeatherLayerFrame, at location: WeatherLocation, now: Date) -> RasterFrameAvailability {
        if let expires = frame.expiresAt, expires <= now { return .expired }
        guard frame.format == .raster, frame.crs == "EPSG:3857", !frame.bbox.segments.isEmpty else {
            return .unsupported
        }
        guard let template = frame.tileUrlTemplate, !template.isEmpty else { return .unavailable }
        guard let (url, host) = validatedTemplate(template) else { return .unsupported }

        if host.hasSuffix(".invalid") {
            guard isDemo, host == "tiles.example.invalid", frame.source.provider == "fixture",
                  Self.demoNames.contains(frame.id) else { return .unavailable }
            let bounds = Self.demoTile
            guard frame.bbox.contains(location), bounds.contains(location) else { return .uncovered }
            return .available(.bundled(name: frame.id, bounds: bounds))
        }

        guard !isDemo else { return .unavailable }
        guard frame.bbox.contains(location), SearchRadiusGeometry.isRenderable(location) else { return .uncovered }
        let maximumZoom: Int?
        switch frame.source.provider.lowercased() {
        case "rainviewer": maximumZoom = 7
        case "eumetsat": maximumZoom = 8
        default: maximumZoom = nil
        }
        return .available(.xyz(template: url, bounds: frame.bbox, maximumZoom: maximumZoom))
    }

    private func validatedTemplate(_ template: String) -> (String, String)? {
        guard Self.requiredTokens.allSatisfy({ template.contains($0) }),
              !template.contains("__stormwatch_tile_"),
              template.rangeOfCharacter(from: .whitespacesAndNewlines) == nil,
              !template.contains("\\") else { return nil }

        let substitutions = Self.allowedTokens.enumerated().map { ($0.element, "__stormwatch_tile_\($0.offset)__") }
        var resolved = substitutions.reduce(template) { result, pair in
            result.replacingOccurrences(of: pair.0, with: pair.1)
        }
        guard !resolved.contains("{"), !resolved.contains("}") else { return nil }

        let url: URL?
        if resolved.hasPrefix("/") && !resolved.hasPrefix("//"), let backendURL {
            url = URL(string: resolved, relativeTo: backendURL)?.absoluteURL
        } else {
            url = URL(string: resolved)
        }
        guard let url, let host = url.host?.lowercased(), !host.isEmpty,
              !host.contains("__stormwatch_tile_"),
              url.user == nil, url.password == nil, url.fragment == nil else { return nil }

        let loopback = ["localhost", "127.0.0.1", "[::1]", "::1"]
        guard url.scheme?.lowercased() == "https" || (
            url.scheme == "http" && loopback.contains(host) &&
            backendURL?.scheme == "http" && backendURL?.host?.lowercased() == host &&
            (backendURL?.port ?? 80) == (url.port ?? 80)
        ) else { return nil }

        resolved = substitutions.reduce(url.absoluteString) { result, pair in
            result.replacingOccurrences(of: pair.1, with: pair.0)
        }
        return (resolved, host)
    }
}
