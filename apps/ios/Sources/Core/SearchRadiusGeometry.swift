import Foundation

enum SearchRadiusGeometry {
    static let mercatorLatitudeLimit = 85.05112878

    struct Position: Equatable {
        let latitude: Double
        let longitude: Double
    }

    static func isRenderable(_ location: WeatherLocation) -> Bool {
        abs(location.latitude) <= mercatorLatitudeLimit
    }

    static func rings(around center: WeatherLocation, radius: WeatherRadius) -> [[Position]] {
        guard isRenderable(center) else { return [] }
        let radians = Double.pi / 180
        let latitude = center.latitude * radians
        let angularDistance = Double(radius.rawValue) / 6_371.0088
        let points = stride(from: 0, to: 360, by: 5).map { degrees in
            let bearing = Double(degrees) * radians
            let targetLatitude = asin(
                sin(latitude) * cos(angularDistance) + cos(latitude) * sin(angularDistance) * cos(bearing)
            )
            let longitudeOffset = atan2(
                sin(bearing) * sin(angularDistance) * cos(latitude),
                cos(angularDistance) - sin(latitude) * sin(targetLatitude)
            )
            return Position(
                latitude: min(max(targetLatitude / radians, -mercatorLatitudeLimit), mercatorLatitudeLimit),
                longitude: center.longitude + longitudeOffset / radians
            )
        }

        // Clip shifted copies at the antimeridian so no fill wraps across the world.
        return [-360.0, 0, 360].compactMap { offset in
            let shifted = points.map { Position(latitude: $0.latitude, longitude: $0.longitude + offset) }
            let west = clip(shifted, edge: -180, keep: { $0 >= -180 })
            let ring = clip(west, edge: 180, keep: { $0 <= 180 })
            guard ring.count >= 3, let first = ring.first else { return nil }
            return ring + [first]
        }
    }

    private static func clip(_ positions: [Position], edge: Double, keep: (Double) -> Bool) -> [Position] {
        guard var previous = positions.last else { return [] }
        var result: [Position] = []
        for current in positions {
            let enters = keep(current.longitude)
            if enters != keep(previous.longitude) {
                let ratio = (edge - previous.longitude) / (current.longitude - previous.longitude)
                let latitude = previous.latitude + ratio * (current.latitude - previous.latitude)
                result.append(Position(latitude: latitude, longitude: edge))
            }
            if enters { result.append(current) }
            previous = current
        }
        return result
    }
}
