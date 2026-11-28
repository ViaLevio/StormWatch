import Foundation
import Testing

#if SWIFT_PACKAGE
@testable import StormWatchCore
#else
@testable import StormWatch
#endif

struct WeatherLoaderTests {
    @MainActor
    @Test
    func testLoadReportsOfflineThenRecoversWithEmptyResponse() async throws {
        let loader = WeatherLoader<HazardResponse>()
        await loader.load { throw URLError(.notConnectedToInternet) }
        guard case .failed(let message) = loader.state else {
            Issue.record("Expected an offline error.")
            return
        }
        #expect(message.contains("offline"))

        await loader.load { try WeatherFixtures.decode(HazardResponse.self, "hazards-empty.json") }
        guard case .loaded(let response) = loader.state else {
            Issue.record("Expected a successful response.")
            return
        }
        #expect(response.hazards.isEmpty)
    }

    @MainActor
    @Test
    func testCancelledRefreshRetainsLastResponse() async throws {
        let loader = WeatherLoader<HazardResponse>()
        await loader.load { try WeatherFixtures.decode(HazardResponse.self, "hazards.json") }
        await loader.load { throw CancellationError() }

        guard case .loaded(let response) = loader.state else {
            Issue.record("Expected the last successful response.")
            return
        }
        #expect(response.hazards.map(\.id) == ["rain-1", "fog-1"])
    }

    @MainActor
    @Test
    func testOlderRefreshCannotReplaceNewerResponse() async throws {
        let loader = WeatherLoader<HazardResponse>()
        let (started, startSignal) = AsyncStream<Void>.makeStream()
        let (resume, resumeSignal) = AsyncStream<Void>.makeStream()
        let oldRequest = Task {
            await loader.load {
                startSignal.yield()
                var iterator = resume.makeAsyncIterator()
                _ = await iterator.next()
                return try WeatherFixtures.decode(HazardResponse.self, "hazards.json")
            }
        }
        var startIterator = started.makeAsyncIterator()
        _ = await startIterator.next()
        startSignal.finish()
        await loader.load { try WeatherFixtures.decode(HazardResponse.self, "hazards-empty.json") }

        resumeSignal.finish()
        await oldRequest.value
        guard case .loaded(let response) = loader.state else {
            Issue.record("Expected the newer response.")
            return
        }
        #expect(response.hazards.isEmpty)
    }
}
