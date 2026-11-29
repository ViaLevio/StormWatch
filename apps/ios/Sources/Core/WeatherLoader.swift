import Foundation
import Observation

struct CachedWeatherStatus: Equatable {
    let fetchedAt: Date
    let message: String
}

@MainActor
@Observable
final class WeatherLoader<Value: Sendable> {
    enum State {
        case idle
        case loading
        case loaded(Value)
        case failed(String)
    }

    private(set) var state: State = .idle
    private(set) var cached: CachedWeatherStatus?
    private(set) var accessDenied = false
    @ObservationIgnored private var lastCompletedState: State = .idle
    @ObservationIgnored private var lastSuccess: (value: Value, fetchedAt: Date)?
    @ObservationIgnored private var latestRequest: UUID?
    @ObservationIgnored private let now: () -> Date
    @ObservationIgnored private let cacheLifetime: TimeInterval
    @ObservationIgnored private var cacheExpiration: Task<Void, Never>?

    init(now: @escaping () -> Date = { Date() }, cacheLifetime: TimeInterval = 30 * 60) {
        self.now = now
        self.cacheLifetime = cacheLifetime
    }

    deinit {
        cacheExpiration?.cancel()
    }

    func load(fetch: () async throws -> Value) async {
        guard !Task.isCancelled else { return }
        let request = UUID()
        latestRequest = request
        state = .loading

        do {
            let value = try await fetch()
            guard latestRequest == request else { return }
            try Task.checkCancellation()
            clearCacheStatus()
            accessDenied = false
            lastSuccess = (value, now())
            lastCompletedState = .loaded(value)
        } catch {
            guard latestRequest == request else { return }
            if Task.isCancelled || error is CancellationError || (error as? URLError)?.code == .cancelled {
                state = lastCompletedState
                return
            }
            let apiError = error as? WeatherAPIError
            accessDenied = apiError == .httpStatus(401) || apiError == .httpStatus(403)
            let message = Self.failureMessage(error)
            let age = lastSuccess.map { now().timeIntervalSince($0.fetchedAt) }
            clearCacheStatus()
            if Self.canUseCache(after: error), let lastSuccess, let age, age >= 0, age < cacheLifetime {
                cached = CachedWeatherStatus(fetchedAt: lastSuccess.fetchedAt, message: message)
                lastCompletedState = .loaded(lastSuccess.value)
                scheduleCacheExpiry(after: cacheLifetime - age)
            } else {
                lastSuccess = nil
                lastCompletedState = .failed(message)
            }
        }
        state = lastCompletedState
    }

    private func clearCacheStatus() {
        cacheExpiration?.cancel()
        cacheExpiration = nil
        cached = nil
    }

    private func scheduleCacheExpiry(after remaining: TimeInterval) {
        cacheExpiration = Task { [weak self] in
            do {
                try await Task.sleep(for: .seconds(remaining))
            } catch {
                return
            }
            guard !Task.isCancelled else { return }
            self?.expireCache()
        }
    }

    private func expireCache() {
        guard let cached else { return }
        self.cached = nil
        lastSuccess = nil
        lastCompletedState = .failed(cached.message)
        if case .loaded = state { state = lastCompletedState }
    }

    private static func canUseCache(after error: any Error) -> Bool {
        switch error {
        case WeatherAPIError.rateLimited, WeatherAPIError.unavailable,
             WeatherAPIError.httpStatus(502), WeatherAPIError.httpStatus(504):
            return true
        case let error as URLError:
            return [.notConnectedToInternet, .timedOut, .networkConnectionLost, .cannotConnectToHost,
                    .cannotFindHost, .dnsLookupFailed, .dataNotAllowed].contains(error.code)
        default:
            return false
        }
    }

    private static func failureMessage(_ error: any Error) -> String {
        if (error as? URLError)?.code == .notConnectedToInternet {
            return String(localized: "You’re offline. Check your connection and try again.")
        }
        if error is URLError {
            return String(localized: "Couldn’t reach the weather service. Try again.")
        }
        return error.localizedDescription
    }
}
