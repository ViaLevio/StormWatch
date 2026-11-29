import Foundation

protocol WeatherAPIClient: Sendable {
    func summary(at location: WeatherLocation) async throws -> SummaryResponse
    func hazards(at location: WeatherLocation, offset: Int) async throws -> HazardResponse
    func warnings(at location: WeatherLocation) async throws -> WarningResponse
    func layers(at location: WeatherLocation) async throws -> LayerResponse
    func hazard(id: String) async throws -> WeatherHazard
}

enum WeatherAPIError: LocalizedError, Equatable {
    case invalidConfiguration
    case invalidRequest
    case missingFixtures
    case invalidResponse
    case hazardNotFound
    case rateLimited
    case unavailable
    case httpStatus(Int)

    var errorDescription: String? {
        switch self {
        case .invalidConfiguration:
            String(localized: "Use mock mode, or use staging mode with an HTTPS or loopback HTTP URL in STORMWATCH_API_URL.")
        case .invalidRequest:
            String(localized: "The weather request could not be created.")
        case .missingFixtures:
            String(localized: "Demo weather data could not be loaded.")
        case .invalidResponse:
            String(localized: "The weather data format could not be read.")
        case .hazardNotFound:
            String(localized: "This weather hazard is no longer available.")
        case .rateLimited:
            String(localized: "The weather service is busy. Try again in a moment.")
        case .unavailable:
            String(localized: "The weather service is temporarily unavailable.")
        case .httpStatus(401), .httpStatus(403):
            String(localized: "This backend denied access to the weather service.")
        case .httpStatus:
            String(localized: "The weather service could not complete the request.")
        }
    }
}

enum WeatherJSON {
    static func decode<Value: Decodable>(_ type: Value.Type, from data: Data) throws -> Value {
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .custom { decoder in
            let value = try decoder.singleValueContainer()
            let timestamp = try value.decode(String.self)

            let formatter = ISO8601DateFormatter()
            formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
            if let date = formatter.date(from: timestamp) {
                return date
            }
            formatter.formatOptions = [.withInternetDateTime]
            guard let date = formatter.date(from: timestamp) else {
                throw DecodingError.dataCorruptedError(in: value, debugDescription: "Expected an ISO 8601 date and time.")
            }
            return date
        }
        return try decoder.decode(type, from: data)
    }
}

enum WeatherConfiguration {
    case demo
    case backend(URL)

    init(environment: [String: String] = ProcessInfo.processInfo.environment) throws {
        switch environment["STORMWATCH_MODE"]?.lowercased() {
        case nil, "mock":
            self = .demo
        case "staging":
            guard let value = environment["STORMWATCH_API_URL"],
                  let components = URLComponents(string: value),
                  let url = components.url,
                  let host = components.host?.lowercased(),
                  !host.isEmpty,
                  components.user == nil, components.password == nil,
                  components.query == nil, components.fragment == nil else {
                throw WeatherAPIError.invalidConfiguration
            }
            let localHosts = ["localhost", "127.0.0.1", "[::1]", "::1"]
            switch components.scheme?.lowercased() {
            case "https":
                self = .backend(url)
            case "http" where localHosts.contains(host):
                self = .backend(url)
            default:
                throw WeatherAPIError.invalidConfiguration
            }
        default:
            throw WeatherAPIError.invalidConfiguration
        }
    }
}
