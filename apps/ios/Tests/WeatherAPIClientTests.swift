import Foundation
import Testing

#if SWIFT_PACKAGE
@testable import StormWatchCore
#else
@testable import StormWatch
#endif

struct WeatherAPIClientTests {
    @Test
    func testMockCoverageAndHazardDetail() async throws {
        let client: any WeatherAPIClient = MockWeatherAPIClient(fixtureDirectory: try WeatherFixtures.directory())
        let summary = try await client.summary(at: .sofia)
        let fog = try await client.hazard(id: "fog-1")
        #expect(fog.id == summary.hazards.hazards.first { $0.type == .fog }?.id)
        #expect(fog.visibilityM == 300)

        let page = try await client.hazards(at: .sofia, offset: 1)
        #expect(page.hazards.map(\.id) == ["fog-1"])
        #expect(page.nextOffset == nil)

        let other = WeatherLocation(latitude: 51.5, longitude: -0.13, radiusKm: 25)
        let outside = try await client.summary(at: other)
        let warnings = try await client.warnings(at: other)
        let layers = try await client.layers(at: other)
        #expect(outside.current.observation == nil)
        #expect(!(outside.partial))
        #expect(warnings.features.isEmpty)
        #expect(layers.layers.isEmpty)

        do {
            _ = try await client.hazard(id: "missing")
            Issue.record("Expected a missing hazard error.")
        } catch {
            #expect((error as? WeatherAPIError) == .hazardNotFound)
        }
    }

    @Test
    func testLiveRoutesKeepBasePathAndSendContractParameters() async throws {
        let server = TestServer(responses: [
            .payload(200, try WeatherFixtures.data("weather-summary.json")),
            .payload(200, try WeatherFixtures.data("hazards-empty.json")),
            .payload(200, try WeatherFixtures.data("warnings.geojson")),
            .payload(200, try WeatherFixtures.data("weather-layers.json")),
            .payload(404, Data())
        ])
        let client = try makeClient(server)

        let location = WeatherLocation(latitude: 43.2141, longitude: 27.9147)
        _ = try await client.summary(at: location)
        _ = try await client.hazards(at: location, offset: 50)
        _ = try await client.warnings(at: location)
        _ = try await client.layers(at: location)
        do {
            _ = try await client.hazard(id: "fog ?#")
            Issue.record("Expected a missing hazard error.")
        } catch {
            #expect((error as? WeatherAPIError) == .hazardNotFound)
        }

        let requests = await server.requests
        let urls = try requests.map { try #require($0.url) }
        let components = try urls.map { try #require(URLComponents(url: $0, resolvingAgainstBaseURL: false)) }
        #expect(components.map(\.percentEncodedPath) == [
            "/staging/api/v1/weather/summary",
            "/staging/api/v1/weather/hazards",
            "/staging/api/v1/weather/warnings",
            "/staging/api/v1/weather/layers",
            "/staging/api/v1/weather/hazards/fog%20%3F%23"
        ])
        for endpoint in components.prefix(4) {
            #expect(endpoint.queryItems?.first { $0.name == "latitude" }?.value == "43.2141")
            #expect(endpoint.queryItems?.first { $0.name == "longitude" }?.value == "27.9147")
        }
        #expect(components[0].queryItems?.first { $0.name == "radiusKm" }?.value == "25.0")
        #expect(components[1].queryItems?.first { $0.name == "offset" }?.value == "50")
        #expect(components[1].queryItems?.first { $0.name == "limit" }?.value == "100")
        #expect(!(components[3].queryItems?.contains { $0.name == "radiusKm" } ?? true))
        #expect(components[4].query == nil)
        #expect(requests[2].value(forHTTPHeaderField: "Accept") == "application/geo+json")
        #expect(requests.allSatisfy { $0.timeoutInterval == 10 })
    }

    @Test
    func preservesFirstPageAndMarksHazardsPartialIfNextPageFails() async throws {
        let fixture = try WeatherFixtures.data("hazards.json")
        var page = try #require(JSONSerialization.jsonObject(with: fixture) as? [String: Any])
        page["nextOffset"] = 100
        page["stale"] = true
        let server = TestServer(responses: [
            .payload(200, try JSONSerialization.data(withJSONObject: page)),
            .payload(429, Data())
        ])
        let feed = try await WeatherHazardRepository(client: makeClient(server)).appHazards(at: .sofia)

        #expect(feed.hazards.map(\.id) == ["rain-1", "fog-1"])
        #expect(feed.partial)
        #expect(feed.stale)
        let offsets = await server.requests.compactMap { request in
            request.url.flatMap { URLComponents(url: $0, resolvingAgainstBaseURL: false) }?
                .queryItems?.first { $0.name == "offset" }?.value
        }
        #expect(offsets == ["0", "100"])
    }

    @Test
    func testRetryRecoversFromUnavailableServiceAndTimeout() async throws {
        let server = TestServer(responses: [
            .payload(503, Data()),
            .failure(.timedOut),
            .payload(200, try WeatherFixtures.data("hazards-empty.json"))
        ])
        let client = try makeClient(server)
        let response = try await client.hazards(at: .sofia, offset: 0)
        #expect(response.hazards.isEmpty)
        let count = await server.requests.count
        #expect(count == 3)
    }

    @Test
    func testRateLimitAndMalformedPayloadAreNotRetried() async throws {
        let server = TestServer(responses: [.payload(429, Data()), .payload(200, Data("{}".utf8))])
        let client = try makeClient(server)

        for expected in [WeatherAPIError.rateLimited, .invalidResponse] {
            do {
                _ = try await client.summary(at: .sofia)
                Issue.record("Expected a weather API error.")
            } catch {
                #expect((error as? WeatherAPIError) == expected)
            }
        }

        let count = await server.requests.count
        #expect(count == 2)
    }

    @Test
    func testCancellationStopsRetryDuringBackoff() async throws {
        let (sent, signal) = AsyncStream<Void>.makeStream()
        let server = TestServer(responses: [.payload(503, Data())])
        let client = LiveWeatherAPIClient(baseURL: try #require(URL(string: "https://example.invalid"))) { request in
            let response = try await server.handle(request)
            signal.yield()
            return response
        }
        let task = Task { try await client.summary(at: .sofia) }
        var iterator = sent.makeAsyncIterator()
        _ = await iterator.next()
        task.cancel()
        signal.finish()

        do {
            _ = try await task.value
            Issue.record("Expected cancellation.")
        } catch {
            #expect(error is CancellationError)
        }
        let count = await server.requests.count
        #expect(count == 1)
    }

    @Test
    func testLaunchModesValidateBackendURL() throws {
        guard case .demo = try WeatherConfiguration(environment: [:]) else {
            Issue.record("Expected demo mode by default.")
            return
        }

        for url in ["https://weather.example.invalid/base", "http://localhost:8000", "http://127.0.0.1:8000"] {
            let environment = ["STORMWATCH_MODE": "staging", "STORMWATCH_API_URL": url]
            guard case .backend(let configured) = try WeatherConfiguration(environment: environment) else {
                Issue.record("Expected backend mode.")
                return
            }
            #expect(configured.absoluteString == url)
        }

        for url in ["http://weather.example.invalid", "https://user@weather.example.invalid", "https://weather.example.invalid?a=b"] {
            let environment = ["STORMWATCH_MODE": "staging", "STORMWATCH_API_URL": url]
            #expect(throws: (any Error).self) { try WeatherConfiguration(environment: environment) }
        }
        #expect(throws: (any Error).self) { try WeatherConfiguration(environment: ["STORMWATCH_MODE": "staging"]) }
    }

    private func makeClient(_ server: TestServer) throws -> LiveWeatherAPIClient {
        let baseURL = try #require(URL(string: "https://example.invalid/staging"))
        return LiveWeatherAPIClient(baseURL: baseURL) { try await server.handle($0) }
    }
}

private actor TestServer {
    enum Response {
        case payload(Int, Data)
        case failure(URLError.Code)
    }

    private var responses: [Response]
    private(set) var requests: [URLRequest] = []

    init(responses: [Response]) {
        self.responses = responses
    }

    func handle(_ request: URLRequest) throws -> (Data, URLResponse) {
        requests.append(request)
        guard !responses.isEmpty, let url = request.url else {
            Issue.record("Unexpected request.")
            throw URLError(.badServerResponse)
        }

        switch responses.removeFirst() {
        case .payload(let status, let data):
            let response = try #require(HTTPURLResponse(url: url, statusCode: status, httpVersion: nil, headerFields: nil))
            return (data, response)
        case .failure(let code):
            throw URLError(code)
        }
    }
}
