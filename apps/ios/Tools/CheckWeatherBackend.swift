import Foundation
import ImageIO

@main
struct CheckWeatherBackend {
    static func main() async {
        do {
            try await check()
        } catch {
            fputs("Weather API check failed: \(error.localizedDescription)\n", stderr)
            exit(EXIT_FAILURE)
        }
    }

    private static func check() async throws {
        let arguments = Array(CommandLine.arguments.dropFirst())
        guard arguments.count == 3 || arguments.count == 4,
              let location = WeatherLocation(latitudeText: arguments[1], longitudeText: arguments[2]),
              case .backend(let url) = try? WeatherConfiguration(environment: [
                "STORMWATCH_MODE": "staging", "STORMWATCH_API_URL": arguments[0]
              ]),
              arguments.count == 3 || arguments[3] == "--tiles" else {
            throw ProbeError.invalidArguments
        }

        let client = LiveWeatherAPIClient(baseURL: url)
        let current = try await client.current(at: location)
        print("/current: decoded, observation \(current.observation == nil ? "absent" : "present"), partial=\(current.partial)")
        let forecast = try await client.forecast(at: location)
        print("/forecast: decoded, \(forecast.forecasts.count) valid times, partial=\(forecast.partial)")
        let summary = try await client.summary(at: location)
        print("/summary: decoded, \(summary.forecast.forecasts.count) valid times, stale=\(summary.stale), partial=\(summary.partial)")
        let hazards = try await client.hazards(at: location, offset: 0)
        print("/hazards: decoded, \(hazards.hazards.count) first-page reports, partial=\(hazards.partial)")
        let warnings = try await client.warnings(at: location)
        print("/warnings: decoded, \(warnings.features.count) official features, partial=\(warnings.partial)")

        if let hazard = hazards.hazards.first {
            let detail = try await client.hazard(id: hazard.id)
            guard detail.id == hazard.id else { throw ProbeError.unexpectedHazard }
            print("/hazards/{id}: decoded, type=\(detail.type.rawValue)")
        } else {
            print("/hazards/{id}: no existing report to sample")
        }
        do {
            _ = try await client.hazard(id: "stormwatch-probe-missing-\(UUID())")
            throw ProbeError.unexpectedHazard
        } catch WeatherAPIError.hazardNotFound {
            print("/hazards/{id}: 404 for an unknown ID")
        }

        let catalog = try await WeatherLayerRepository(client: client).catalog(at: location)
        print("/layers: decoded, \(catalog.layers.count) layers, partial=\(catalog.partial)")
        let resolver = RasterFrameResolver(isDemo: false, backendURL: url)
        let now = Date()
        var decodedTiles = 0
        for layer in catalog.layers {
            let tiles = layer.frames.reversed().compactMap { frame -> (String, Int?)? in
                guard case .available(.xyz(let template, _, let maximumZoom)) =
                    resolver.resolve(frame.descriptor, at: location, now: now) else { return nil }
                return (template, maximumZoom)
            }
            print("  \(layer.id): \(layer.frames.count) timed frames, \(tiles.count) compatible XYZ frames")
            if arguments.count == 4, let (template, maximumZoom) = tiles.first {
                try await checkTile(template: template, maximumZoom: maximumZoom, at: location, layerID: layer.id)
                decodedTiles += 1
            }
        }
        if arguments.count == 4, decodedTiles == 0 { throw ProbeError.noTiles }
    }

    private static func checkTile(
        template: String, maximumZoom: Int?, at location: WeatherLocation, layerID: String
    ) async throws {
        let z = min(6, maximumZoom ?? 6)
        let width = 1 << z
        let latitude = location.latitude * .pi / 180
        let x = max(0, min(width - 1, Int((location.longitude + 180) / 360 * Double(width))))
        let y = max(0, min(width - 1, Int((1 - asinh(tan(latitude)) / .pi) / 2 * Double(width))))
        let path = template.replacingOccurrences(of: "{z}", with: String(z))
            .replacingOccurrences(of: "{x}", with: String(x))
            .replacingOccurrences(of: "{y}", with: String(y))
            .replacingOccurrences(of: "{ratio}", with: "")
            .replacingOccurrences(of: "{prefix}", with: String(format: "%x%x", x % 16, y % 16))
        guard let url = URL(string: path) else { throw ProbeError.invalidTile(layerID) }
        let request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 10)
        let (data, response) = try await URLSession(configuration: .ephemeral).data(for: request)
        guard let status = (response as? HTTPURLResponse)?.statusCode, (200...299).contains(status),
              let source = CGImageSourceCreateWithData(data as CFData, nil),
              let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
            throw ProbeError.invalidTile(layerID)
        }
        print("  \(layerID): XYZ \(z)/\(x)/\(y) decoded (\(image.width) × \(image.height))")
    }

    private enum ProbeError: LocalizedError {
        case invalidArguments
        case noTiles
        case unexpectedHazard
        case invalidTile(String)

        var errorDescription: String? {
            switch self {
            case .invalidArguments: "Usage: check-backend.sh <https-or-loopback-backend-url> <latitude> <longitude> [--tiles]"
            case .unexpectedHazard: "The hazard response did not match the requested ID."
            case .noTiles: "The catalog advertised no compatible XYZ tiles at the selected location."
            case .invalidTile(let id): "The sampled tile for \(id) could not be decoded."
            }
        }
    }
}
