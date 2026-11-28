import Foundation
import Observation

enum LocationAuthorization: Equatable {
    case notDetermined
    case authorized
    case denied
    case restricted
}

enum LocationFailure: Error, Equatable {
    case denied
    case restricted
    case unavailable
    case timedOut
}

@MainActor
protocol LocationService: AnyObject {
    var authorization: LocationAuthorization { get }
    var authorizationDidChange: (() -> Void)? { get set }

    func requestAuthorization()
    func requestLocation(completion: @escaping (Result<WeatherLocation, LocationFailure>) -> Void)
    func cancelLocationRequest()
}

enum WeatherLocationSelection: Hashable {
    case device(WeatherLocation)
    case manual(WeatherLocation)
    case sofiaDemo

    var location: WeatherLocation {
        switch self {
        case .device(let location), .manual(let location): location
        case .sofiaDemo: .sofia
        }
    }
}

@MainActor
@Observable
final class WeatherLocationModel {
    enum Activity: Equatable {
        case idle
        case requestingPermission
        case locating
        case failed(LocationFailure)
    }

    private(set) var selection: WeatherLocationSelection?
    private(set) var activity: Activity = .idle

    @ObservationIgnored private let service: any LocationService
    @ObservationIgnored private let timeout: Duration
    @ObservationIgnored private var pendingRequest: UUID?
    @ObservationIgnored private var timeoutTask: Task<Void, Never>?
    @ObservationIgnored private var hasStarted = false

    init(service: any LocationService, timeout: Duration = .seconds(15)) {
        self.service = service
        self.timeout = timeout
        service.authorizationDidChange = { [weak self] in self?.authorizationChanged() }
    }

    var isBusy: Bool {
        activity == .requestingPermission || activity == .locating
    }

    func start() {
        guard !hasStarted else { return }
        hasStarted = true
        guard selection == nil, !isBusy else { return }
        if service.authorization != .notDetermined {
            useCurrentLocation()
        }
    }

    func useCurrentLocation() {
        guard !isBusy else { return }
        switch service.authorization {
        case .notDetermined:
            activity = .requestingPermission
            service.requestAuthorization()
        case .authorized:
            requestDeviceLocation()
        case .denied:
            activity = .failed(.denied)
        case .restricted:
            activity = .failed(.restricted)
        }
    }

    func useManualLocation(_ location: WeatherLocation) {
        select(.manual(location))
    }

    func useSofiaDemo() {
        select(.sofiaDemo)
    }

    private func select(_ selection: WeatherLocationSelection) {
        endRequest()
        self.selection = selection
        activity = .idle
    }

    private func authorizationChanged() {
        let authorization = service.authorization
        switch authorization {
        case .authorized:
            let wasBlocked = activity == .failed(.denied) || activity == .failed(.restricted)
            if activity == .requestingPermission || (hasStarted && selection == nil && wasBlocked) {
                requestDeviceLocation()
            }
        case .denied, .restricted, .notDetermined:
            let wasUsingDevice: Bool
            if case .device = selection {
                selection = nil
                wasUsingDevice = true
            } else {
                wasUsingDevice = false
            }
            if authorization == .notDetermined {
                if activity == .locating || wasUsingDevice {
                    endRequest()
                    activity = .idle
                }
            } else if isBusy || wasUsingDevice {
                endRequest()
                activity = .failed(authorization == .denied ? .denied : .restricted)
            }
        }
    }

    private func requestDeviceLocation() {
        let id = UUID()
        pendingRequest = id
        activity = .locating

        timeoutTask = Task { [weak self, timeout] in
            do {
                try await Task.sleep(for: timeout)
            } catch {
                return
            }
            self?.receive(.failure(.timedOut), for: id)
        }
        service.requestLocation { [weak self] result in
            self?.receive(result, for: id)
        }
    }

    private func receive(_ result: Result<WeatherLocation, LocationFailure>, for id: UUID) {
        guard pendingRequest == id else { return }
        endRequest()

        switch result {
        case .success(let location):
            selection = .device(location)
            activity = .idle
        case .failure(let failure):
            if failure == .denied || failure == .restricted, case .device = selection {
                selection = nil
            }
            activity = .failed(failure)
        }
    }

    private func endRequest() {
        guard pendingRequest != nil else { return }
        pendingRequest = nil
        timeoutTask?.cancel()
        timeoutTask = nil
        service.cancelLocationRequest()
    }
}
