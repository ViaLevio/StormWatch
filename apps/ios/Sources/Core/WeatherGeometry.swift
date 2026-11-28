import Foundation

struct GeoPosition: Decodable, Equatable, Sendable {
    let longitude: Double
    let latitude: Double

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

struct GeoPolygon: Decodable, Sendable {
    let rings: [[GeoPosition]]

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

enum WeatherGeometry: Decodable, Sendable {
    case point(GeoPosition)
    case polygon(GeoPolygon)
    case multiPolygon([GeoPolygon])

    private enum CodingKeys: String, CodingKey {
        case type, coordinates
    }

    private enum GeometryType: String, Decodable {
        case point = "Point"
        case polygon = "Polygon"
        case multiPolygon = "MultiPolygon"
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

struct WeatherBounds: Decodable, Sendable {
    let west: Double
    let south: Double
    let east: Double
    let north: Double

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
