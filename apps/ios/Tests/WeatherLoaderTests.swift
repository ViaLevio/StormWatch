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
    func testTemporaryFailureKeepsRecentWeatherAndReportsItsAge() async throws {
        var now = Date(timeIntervalSince1970: 10_000)
        let loader = WeatherLoader<HazardResponse>(now: { now })
        let fetchedAt = now
        await loader.load { try WeatherFixtures.decode(HazardResponse.self, "hazards.json") }
        now += 30
        await loader.load { throw WeatherAPIError.rateLimited }

        guard case .loaded(let response) = loader.state else {
            Issue.record("Expected the cached response.")
            return
        }
        #expect(response.hazards.count == 2)
        #expect(loader.cached?.fetchedAt == fetchedAt)
        #expect(loader.cached?.message == WeatherAPIError.rateLimited.localizedDescription)

        await loader.load { try WeatherFixtures.decode(HazardResponse.self, "hazards-empty.json") }
        #expect(loader.cached == nil)
    }

    @MainActor
    @Test
    func testExpiredOrUnauthorizedCacheIsNotDisplayed() async throws {
        var now = Date(timeIntervalSince1970: 10_000)
        let loader = WeatherLoader<HazardResponse>(now: { now })
        await loader.load { try WeatherFixtures.decode(HazardResponse.self, "hazards.json") }
        now += 31 * 60
        await loader.load { throw URLError(.notConnectedToInternet) }
        guard case .failed = loader.state else {
            Issue.record("Expected expired data to be dropped.")
            return
        }
        #expect(loader.cached == nil)

        await loader.load { try WeatherFixtures.decode(HazardResponse.self, "hazards.json") }
        await loader.load { throw WeatherAPIError.httpStatus(403) }
        await loader.load { throw WeatherAPIError.unavailable }
        guard case .failed = loader.state else {
            Issue.record("Expected unauthorized data to remain cleared.")
            return
        }
        #expect(loader.cached == nil)
    }

    @MainActor
    @Test
    func testCachedWeatherExpiresWithoutAnotherRefresh() async throws {
        let loader = WeatherLoader<HazardResponse>(cacheLifetime: 0.1)
        await loader.load { try WeatherFixtures.decode(HazardResponse.self, "hazards.json") }
        await loader.load { throw WeatherAPIError.unavailable }

        #expect(loader.cached != nil)
        for _ in 0..<50 where loader.cached != nil { try await Task.sleep(for: .milliseconds(20)) }
        #expect(loader.cached == nil)
        guard case .failed = loader.state else {
            Issue.record("Expected expired weather to disappear without another refresh.")
            return
        }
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
