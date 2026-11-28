import Foundation

struct GeoPosition: Codable, Equatable, Sendable {
    let longitude: Double
    let latitude: Double

    func encode(to encoder: Encoder) throws {
        var values = encoder.unkeyedContainer()
        try values.encode(longitude)
        try values.encode(latitude)
    }

    init(from decoder: Decoder) throws {
        var values = try decoder.unkeyedContainer()
        longitude = try values.decode(Double.self)
        latitude = try values.decode(Double.self)
        guard values.isAtEnd, (-180...180).contains(longitude), (-90...90).contains(latitude) else {
            throw DecodingError.dataCorruptedError(
                in: values, debugDescription: "Expected a longitude and latitude in WGS84."
            )
        }
    }
}

struct GeoPolygon: Codable, Sendable {
    let rings: [[GeoPosition]]

    func encode(to encoder: Encoder) throws {
        var value = encoder.singleValueContainer()
        try value.encode(rings)
    }

    init(from decoder: Decoder) throws {
        let values = try decoder.singleValueContainer()
        rings = try values.decode([[GeoPosition]].self)
        guard !rings.isEmpty, rings.allSatisfy({ $0.count >= 4 && $0.first == $0.last }) else {
            throw DecodingError.dataCorruptedError(
                in: values, debugDescription: "Expected closed polygon rings with at least four positions."
            )
        }
    }
}

enum WeatherGeometry: Codable, Sendable {
    case point(GeoPosition)
    case polygon(GeoPolygon)
    case multiPolygon([GeoPolygon])

    private enum CodingKeys: String, CodingKey {
        case type, coordinates
    }

    private enum GeometryType: String, Codable {
        case point = "Point"
        case polygon = "Polygon"
        case multiPolygon = "MultiPolygon"
    }

    func encode(to encoder: Encoder) throws {
        var values = encoder.container(keyedBy: CodingKeys.self)
        switch self {
        case .point(let point):
            try values.encode(GeometryType.point, forKey: .type)
            try values.encode(point, forKey: .coordinates)
        case .polygon(let polygon):
            try values.encode(GeometryType.polygon, forKey: .type)
            try values.encode(polygon, forKey: .coordinates)
        case .multiPolygon(let polygons):
            try values.encode(GeometryType.multiPolygon, forKey: .type)
            try values.encode(polygons, forKey: .coordinates)
        }
    }

    init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        switch try values.decode(GeometryType.self, forKey: .type) {
        case .point:
            self = .point(try values.decode(GeoPosition.self, forKey: .coordinates))
        case .polygon:
            self = .polygon(try values.decode(GeoPolygon.self, forKey: .coordinates))
        case .multiPolygon:
            let polygons = try values.decode([GeoPolygon].self, forKey: .coordinates)
            guard !polygons.isEmpty else {
                throw DecodingError.dataCorruptedError(
                    forKey: .coordinates, in: values, debugDescription: "Expected at least one polygon."
                )
            }
            self = .multiPolygon(polygons)
        }
    }
}

struct WeatherBounds: Decodable, Equatable, Sendable {
    let west: Double
    let south: Double
    let east: Double
    let north: Double

    init(west: Double, south: Double, east: Double, north: Double) {
        self.west = west
        self.south = south
        self.east = east
        self.north = north
    }

    func contains(_ point: WeatherLocation) -> Bool {
        guard (south...north).contains(point.latitude) else { return false }
        if west > east { return point.longitude >= west || point.longitude <= east }
        return (west...east).contains(point.longitude)
    }

    var segments: [Self] {
        let limit = SearchRadiusGeometry.mercatorLatitudeLimit
        let bottom = max(south, -limit)
        let top = min(north, limit)
        guard bottom < top, west != east else { return [] }
        let intervals = west > east ? [(west, 180.0), (-180.0, east)] : [(west, east)]
        return intervals.compactMap { left, right in
            guard left < right else { return nil }
            return Self(west: left, south: bottom, east: right, north: top)
        }
    }

    init(from decoder: Decoder) throws {
        var values = try decoder.unkeyedContainer()
        west = try values.decode(Double.self)
        south = try values.decode(Double.self)
        east = try values.decode(Double.self)
        north = try values.decode(Double.self)
        guard values.isAtEnd, (-180...180).contains(west), (-180...180).contains(east),
              (-90...90).contains(south), (-90...90).contains(north), south <= north else {
            throw DecodingError.dataCorruptedError(
                in: values, debugDescription: "Expected west, south, east and north bounds in WGS84."
            )
        }
    }
}
