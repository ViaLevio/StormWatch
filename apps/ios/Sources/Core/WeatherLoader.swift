import Foundation
import Observation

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
    @ObservationIgnored private var lastCompletedState: State = .idle
    @ObservationIgnored private var latestRequest: UUID?

    func load(fetch: () async throws -> Value) async {
        guard !Task.isCancelled else { return }
        let request = UUID()
        latestRequest = request
        state = .loading

        do {
            let value = try await fetch()
            guard latestRequest == request else { return }
            try Task.checkCancellation()
            lastCompletedState = .loaded(value)
        } catch {
            guard latestRequest == request else { return }
            if Task.isCancelled || error is CancellationError || (error as? URLError)?.code == .cancelled {
                state = lastCompletedState
                return
            } else if (error as? URLError)?.code == .notConnectedToInternet {
                lastCompletedState = .failed(String(localized: "You’re offline. Check your connection and try again."))
            } else if error is URLError {
                lastCompletedState = .failed(String(localized: "Couldn’t reach the weather service. Try again."))
            } else {
                lastCompletedState = .failed(error.localizedDescription)
            }
        }
        state = lastCompletedState
    }
}
