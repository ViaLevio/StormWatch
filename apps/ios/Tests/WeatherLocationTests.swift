import Foundation
import Testing

#if SWIFT_PACKAGE
@testable import StormWatchCore
#else
@testable import StormWatch
#endif

@MainActor
struct WeatherLocationTests {
    private let deviceLocation = WeatherLocation(latitude: 43.2141, longitude: 27.9147)
    private let manualLocation = WeatherLocation(latitude: 42.1354, longitude: 24.7453)

    @Test
    func firstLaunchWaitsForUserBeforeRequestingPermission() {
        let service = TestLocationService(authorization: .notDetermined)
        let model = WeatherLocationModel(service: service)

        model.start()
        #expect(model.selection == nil)
        #expect(model.activity == .idle)
        #expect(service.authorizationRequests == 0)
        #expect(service.locationRequests == 0)

        model.useCurrentLocation()
        #expect(model.activity == .requestingPermission)
        #expect(service.authorizationRequests == 1)
        #expect(service.locationRequests == 0)

        service.changeAuthorization(to: .authorized)
        #expect(model.activity == .locating)
        #expect(service.locationRequests == 1)
        service.complete(with: .success(deviceLocation))
        #expect(model.selection == .device(deviceLocation))
        #expect(model.activity == .idle)
    }

    @Test
    func launchesWithDeviceLocationWhenPermissionAlreadyGranted() {
        let service = TestLocationService(authorization: .authorized)
        let model = WeatherLocationModel(service: service)

        model.start()
        model.start()
        #expect(service.authorizationRequests == 0)
        #expect(service.locationRequests == 1)
        service.complete(with: .success(deviceLocation))
        #expect(model.selection?.location == deviceLocation)
    }

    @Test
    func deniedPermissionLeavesManualLocationAvailable() {
        let service = TestLocationService(authorization: .notDetermined)
        let model = WeatherLocationModel(service: service)

        model.start()
        model.useCurrentLocation()
        service.changeAuthorization(to: .denied)
        #expect(model.activity == .failed(.denied))
        #expect(model.selection == nil)
        #expect(service.locationRequests == 0)

        model.useManualLocation(manualLocation)
        service.changeAuthorization(to: .authorized)
        #expect(model.selection == .manual(manualLocation))
        #expect(service.locationRequests == 0)
    }

    @Test
    func restrictedPermissionLeavesDemoAvailableByExplicitChoice() {
        let service = TestLocationService(authorization: .restricted)
        let model = WeatherLocationModel(service: service)

        model.start()
        #expect(model.activity == .failed(.restricted))
        #expect(model.selection == nil)
        #expect(service.locationRequests == 0)
        model.useSofiaDemo()
        #expect(model.selection == .sofiaDemo)
        #expect(model.selection?.location == .sofia)
    }

    @Test
    func revokedDevicePermissionClearsTheDeviceSelection() {
        let service = TestLocationService(authorization: .authorized)
        let model = WeatherLocationModel(service: service)
        model.start()
        service.complete(with: .success(deviceLocation))

        service.changeAuthorization(to: .denied)
        #expect(model.selection == nil)
        #expect(model.activity == .failed(.denied))

        service.changeAuthorization(to: .authorized)
        #expect(model.activity == .locating)
        service.complete(with: .success(deviceLocation))
        #expect(model.selection == .device(deviceLocation))
    }

    @Test
    func manualSelectionSurvivesLateLocationCallback() {
        let service = TestLocationService(authorization: .authorized)
        let model = WeatherLocationModel(service: service)

        model.start()
        let lateCallback = service.completion
        model.useManualLocation(manualLocation)
        lateCallback?(.success(deviceLocation))
        #expect(service.cancelledRequests == 1)
        #expect(model.selection == .manual(manualLocation))
        #expect(model.activity == .idle)
    }

    @Test(.timeLimit(.minutes(1)))
    func locationTimeoutCancelsTheRequestAndAllowsRetry() async {
        let service = TestLocationService(authorization: .authorized)
        let model = WeatherLocationModel(service: service, timeout: .milliseconds(10))
        let (cancellations, signal) = AsyncStream<Void>.makeStream()
        service.onCancel = { signal.yield() }

        model.start()
        var iterator = cancellations.makeAsyncIterator()
        _ = await iterator.next()
        #expect(model.activity == .failed(.timedOut))
        #expect(model.selection == nil)

        model.useCurrentLocation()
        service.complete(with: .success(deviceLocation))
        #expect(model.selection == .device(deviceLocation))
        signal.finish()
    }

    @Test
    func manualCoordinatesAcceptDecimalSeparatorsAndValidateBounds() {
        #expect(WeatherLocation(latitudeText: " 42,1354 ", longitudeText: "24.7453") == manualLocation)
        #expect(WeatherLocation(latitudeText: "-90", longitudeText: "-180") != nil)
        #expect(WeatherLocation(latitudeText: "90.1", longitudeText: "23") == nil)
        #expect(WeatherLocation(latitudeText: "42", longitudeText: "181") == nil)
        #expect(WeatherLocation(latitudeText: "NaN", longitudeText: "23") == nil)
        #expect(WeatherLocation(latitudeText: "", longitudeText: "23") == nil)
    }
}

@MainActor
private final class TestLocationService: LocationService {
    private(set) var authorization: LocationAuthorization
    private(set) var authorizationRequests = 0
    private(set) var locationRequests = 0
    private(set) var cancelledRequests = 0
    private(set) var completion: ((Result<WeatherLocation, LocationFailure>) -> Void)?
    var authorizationDidChange: (() -> Void)?
    var onCancel: (() -> Void)?

    init(authorization: LocationAuthorization) {
        self.authorization = authorization
    }

    func requestAuthorization() {
        authorizationRequests += 1
    }

    func requestLocation(completion: @escaping (Result<WeatherLocation, LocationFailure>) -> Void) {
        locationRequests += 1
        self.completion = completion
    }

    func cancelLocationRequest() {
        cancelledRequests += 1
        completion = nil
        onCancel?()
    }

    func changeAuthorization(to authorization: LocationAuthorization) {
        self.authorization = authorization
        authorizationDidChange?()
    }

    func complete(with result: Result<WeatherLocation, LocationFailure>) {
        completion?(result)
    }
}
