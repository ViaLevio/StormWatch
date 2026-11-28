import CoreLocation

@MainActor
final class CoreLocationService: NSObject, LocationService, @preconcurrency CLLocationManagerDelegate {
    private let manager = CLLocationManager()
    private var completion: ((Result<DeviceLocationFix, LocationFailure>) -> Void)?
    var authorizationDidChange: (() -> Void)?

    override init() {
        super.init()
        manager.desiredAccuracy = kCLLocationAccuracyKilometer
        manager.delegate = self
    }

    var authorization: LocationAuthorization {
        switch manager.authorizationStatus {
        case .notDetermined: .notDetermined
        case .authorizedAlways, .authorizedWhenInUse: .authorized
        case .denied: .denied
        case .restricted: .restricted
        @unknown default: .restricted
        }
    }

    var isReducedAccuracy: Bool {
        manager.accuracyAuthorization == .reducedAccuracy
    }

    func requestAuthorization() {
        manager.requestWhenInUseAuthorization()
    }

    func requestLocation(completion: @escaping (Result<DeviceLocationFix, LocationFailure>) -> Void) {
        self.completion = completion
        manager.requestLocation()
    }

    func cancelLocationRequest() {
        completion = nil
        manager.stopUpdatingLocation()
    }

    func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        authorizationDidChange?()
    }

    func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        guard let fix = locations.last,
              fix.horizontalAccuracy >= 0,
              CLLocationCoordinate2DIsValid(fix.coordinate),
              abs(fix.timestamp.timeIntervalSinceNow) < 120 else {
            finish(.failure(.unavailable))
            return
        }
        let location = WeatherLocation(latitude: fix.coordinate.latitude, longitude: fix.coordinate.longitude)
        finish(.success(DeviceLocationFix(
            location: location,
            horizontalAccuracyMeters: fix.horizontalAccuracy,
            isReducedAccuracy: isReducedAccuracy
        )))
    }

    func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) {
        if (error as? CLError)?.code == .denied {
            finish(.failure(authorization == .restricted ? .restricted : .denied))
        } else {
            finish(.failure(.unavailable))
        }
    }

    private func finish(_ result: Result<DeviceLocationFix, LocationFailure>) {
        let callback = completion
        completion = nil
        callback?(result)
    }
}
