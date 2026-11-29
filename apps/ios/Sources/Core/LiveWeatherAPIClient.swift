import Foundation

struct LiveWeatherAPIClient: WeatherAPIClient {
    typealias Transport = @Sendable (URLRequest) async throws -> (Data, URLResponse)

    private static let session: URLSession = {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.urlCache = nil
        configuration.httpShouldSetCookies = false
        return URLSession(configuration: configuration)
    }()

    private let baseURL: URL
    private let transport: Transport

    init(baseURL: URL, transport: Transport? = nil) {
        self.baseURL = baseURL
        self.transport = transport ?? { try await Self.session.data(for: $0) }
    }

    func current(at location: WeatherLocation) async throws -> CurrentResponse {
        try await get("current", query: query(for: location, includeRadius: false))
    }

    func forecast(at location: WeatherLocation) async throws -> ForecastResponse {
        try await get("forecast", query: query(for: location, includeRadius: false))
    }

    func summary(at location: WeatherLocation) async throws -> SummaryResponse {
        try await get("summary", query: query(for: location, includeRadius: true))
    }

    func hazards(at location: WeatherLocation, offset: Int) async throws -> HazardResponse {
        guard (0...10_000).contains(offset) else { throw WeatherAPIError.invalidRequest }
        let parameters = query(for: location, includeRadius: true) + [
            URLQueryItem(name: "offset", value: String(offset)),
            URLQueryItem(name: "limit", value: String(HazardResponse.maximumPageSize))
        ]
        return try await get("hazards", query: parameters)
    }

    func warnings(at location: WeatherLocation) async throws -> WarningResponse {
        try await get("warnings", query: query(for: location, includeRadius: true), accepts: "application/geo+json")
    }

    func layers(at location: WeatherLocation) async throws -> LayerResponse {
        try await get("layers", query: query(for: location, includeRadius: false))
    }

    func hazard(id: String) async throws -> WeatherHazard {
        guard !id.isEmpty, id != ".", id != "..", !id.contains("/") else {
            throw WeatherAPIError.hazardNotFound
        }
        let url = baseURL.appending(path: "api/v1/weather/hazards").appending(component: id)
        do {
            return try await get(url, accepts: "application/json")
        } catch WeatherAPIError.httpStatus(404) {
            throw WeatherAPIError.hazardNotFound
        }
    }

    private func query(for location: WeatherLocation, includeRadius: Bool) -> [URLQueryItem] {
        var query = [
            URLQueryItem(name: "latitude", value: String(location.latitude)),
            URLQueryItem(name: "longitude", value: String(location.longitude))
        ]
        if includeRadius {
            query.append(URLQueryItem(name: "radiusKm", value: String(location.radiusKm)))
        }
        return query
    }

    private func get<Value: Decodable>(
        _ route: String, query: [URLQueryItem], accepts: String = "application/json"
    ) async throws -> Value {
        let endpoint = baseURL.appending(path: "api/v1/weather/\(route)")
        guard var components = URLComponents(url: endpoint, resolvingAgainstBaseURL: false) else {
            throw WeatherAPIError.invalidRequest
        }
        components.queryItems = query
        guard let url = components.url else { throw WeatherAPIError.invalidRequest }
        return try await get(url, accepts: accepts)
    }

    private func get<Value: Decodable>(_ url: URL, accepts: String) async throws -> Value {
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 10)
        request.setValue(accepts, forHTTPHeaderField: "Accept")

        let data = try await responseData(for: request)
        do {
            return try WeatherJSON.decode(Value.self, from: data)
        } catch {
            throw WeatherAPIError.invalidResponse
        }
    }

    private func responseData(for request: URLRequest) async throws -> Data {
        let retryDelays: [Duration] = [.milliseconds(300), .milliseconds(600)]
        for delay in retryDelays {
            do {
                return try await send(request)
            } catch where Self.isRetryable(error) {
                try await Task.sleep(for: delay)
            }
        }
        return try await send(request)
    }

    private func send(_ request: URLRequest) async throws -> Data {
        try Task.checkCancellation()
        let (data, response) = try await transport(request)
        try Task.checkCancellation()
        guard let response = response as? HTTPURLResponse else {
            throw WeatherAPIError.invalidResponse
        }
        switch response.statusCode {
        case 200...299: return data
        case 429: throw WeatherAPIError.rateLimited
        case 503: throw WeatherAPIError.unavailable
        default: throw WeatherAPIError.httpStatus(response.statusCode)
        }
    }

    private static func isRetryable(_ error: Error) -> Bool {
        switch error {
        case WeatherAPIError.unavailable, WeatherAPIError.httpStatus(502), WeatherAPIError.httpStatus(504):
            return true
        case let error as URLError:
            return [.timedOut, .networkConnectionLost, .cannotConnectToHost].contains(error.code)
        default:
            return false
        }
    }
}
