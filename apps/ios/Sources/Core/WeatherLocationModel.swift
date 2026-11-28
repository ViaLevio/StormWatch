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

struct DeviceLocationFix: Equatable {
    let location: WeatherLocation
    let horizontalAccuracyMeters: Double
    let isReducedAccuracy: Bool
}

@MainActor
protocol LocationService: AnyObject {
    var authorization: LocationAuthorization { get }
    var isReducedAccuracy: Bool { get }
    var authorizationDidChange: (() -> Void)? { get set }

    func requestAuthorization()
    func requestLocation(completion: @escaping (Result<DeviceLocationFix, LocationFailure>) -> Void)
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
    private(set) var deviceFix: DeviceLocationFix?
    private var lastFixWasAutomatic = false
    let preferences: MapPreferences

    @ObservationIgnored private let service: any LocationService
    @ObservationIgnored private let timeout: Duration
    @ObservationIgnored private var pendingRequest: UUID?
    @ObservationIgnored private var timeoutTask: Task<Void, Never>?
    @ObservationIgnored private var hasStarted = false

    init(service: any LocationService, preferences: MapPreferences? = nil, timeout: Duration = .seconds(15)) {
        self.service = service
        self.timeout = timeout
        self.preferences = preferences ?? MapPreferences()
        selection = self.preferences.manualLocation.map(WeatherLocationSelection.manual)
        service.authorizationDidChange = { [weak self] in self?.authorizationChanged() }
    }

    var isBusy: Bool {
        activity == .requestingPermission || activity == .locating
    }

    var mapFocusPoint: WeatherLocation? {
        if case .device = selection, lastFixWasAutomatic, preferences.viewport != nil {
            return nil
        }
        return selection?.location
    }

    func start() {
        guard !hasStarted else { return }
        hasStarted = true
        guard selection == nil, !isBusy else { return }
        if service.authorization == .authorized {
            requestDeviceLocation(automatic: true)
        } else if service.authorization != .notDetermined {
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
        preferences.manualLocation = location
        preferences.viewport = nil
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
            if service.isReducedAccuracy, let fix = deviceFix, !fix.isReducedAccuracy {
                deviceFix = nil
                if case .device = selection {
                    selection = nil
                    if !isBusy { requestDeviceLocation(automatic: true) }
                }
            }
            let wasBlocked = activity == .failed(.denied) || activity == .failed(.restricted)
            if activity == .requestingPermission || (hasStarted && selection == nil && wasBlocked) {
                requestDeviceLocation()
            }
        case .denied, .restricted, .notDetermined:
            deviceFix = nil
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

    private func requestDeviceLocation(automatic: Bool = false) {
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
            self?.receive(result, for: id, automatic: automatic)
        }
    }

    private func receive(
        _ result: Result<DeviceLocationFix, LocationFailure>, for id: UUID, automatic: Bool = false
    ) {
        guard pendingRequest == id else { return }
        endRequest()

        switch result {
        case .success(let fix):
            if service.isReducedAccuracy && !fix.isReducedAccuracy {
                deviceFix = nil
                if case .device = selection { selection = nil }
                activity = .failed(.unavailable)
                return
            }
            deviceFix = fix
            lastFixWasAutomatic = automatic
            preferences.manualLocation = nil
            if !automatic { preferences.viewport = nil }
            selection = .device(fix.location)
            activity = .idle
        case .failure(let failure):
            if failure == .denied || failure == .restricted {
                deviceFix = nil
                if case .device = selection { selection = nil }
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
