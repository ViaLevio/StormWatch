import Foundation

struct WeatherLocation: Hashable, Sendable {
    let latitude: Double
    let longitude: Double
    let radiusKm: Double

    init(latitude: Double, longitude: Double, radiusKm: Double = 25) {
        self.latitude = latitude
        self.longitude = longitude
        self.radiusKm = radiusKm
    }

    init?(latitudeText: String, longitudeText: String) {
        guard let latitude = Self.coordinate(from: latitudeText), (-90...90).contains(latitude),
              let longitude = Self.coordinate(from: longitudeText), (-180...180).contains(longitude) else {
            return nil
        }
        self.init(latitude: latitude, longitude: longitude)
    }

    static let sofia = Self(latitude: 42.6977, longitude: 23.3219)

    var isInDemoCoverage: Bool {
        (42.5...42.9).contains(latitude) && (23.1...23.6).contains(longitude)
    }

    private static func coordinate(from text: String) -> Double? {
        Double(text.trimmingCharacters(in: .whitespacesAndNewlines).replacingOccurrences(of: ",", with: "."))
    }
}

struct SourceMetadata: Decodable, Sendable {
    let provider: String
    let product: String
    let retrievedAt: Date
    let attribution: String
    let sourceUrl: String?
    let licenseId: String?
    let observedAt: Date?
    let issuedAt: Date?
    let model: String?
    let modelRunAt: Date?
}

struct WeatherObservation: Decodable, Sendable {
    let observedAt: Date
    let temperatureC: Double?
    let precipitationMmPerHour: Double?
    let visibilityM: Double?
    let windSpeedKmPerHour: Double?
    let source: SourceMetadata
}

struct Forecast: Decodable, Sendable {
    let validAt: Date
    let temperatureC: Double?
    let precipitationMmPerHour: Double?
    let visibilityM: Double?
    let windSpeedKmPerHour: Double?
    let source: SourceMetadata
}

struct CurrentResponse: Decodable, Sendable {
    let stale: Bool
    let partial: Bool
    let unavailableSources: [String]?
    let observation: WeatherObservation?

    private enum CodingKeys: String, CodingKey {
        case stale, partial, unavailableSources, observation
    }
}

extension CurrentResponse {
    init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        stale = try values.decode(Bool.self, forKey: .stale)
        partial = try values.decode(Bool.self, forKey: .partial)
        unavailableSources = try values.decodeIfPresent([String].self, forKey: .unavailableSources)
        observation = try values.decode(WeatherObservation?.self, forKey: .observation)
    }
}

struct ForecastResponse: Decodable, Sendable {
    let stale: Bool
    let partial: Bool
    let unavailableSources: [String]?
    let forecasts: [Forecast]
}

struct HazardResponse: Decodable, Sendable {
    static let maximumPageSize = 100

    let stale: Bool
    let partial: Bool
    let unavailableSources: [String]?
    let hazards: [WeatherHazard]
    let nextOffset: Int?
}

struct SummaryResponse: Decodable, Sendable {
    let stale: Bool
    let partial: Bool
    let unavailableSources: [String]?
    let current: CurrentResponse
    let forecast: ForecastResponse
    let hazards: HazardResponse
}

enum HazardType: String, CaseIterable, Identifiable, Decodable, Sendable {
    case heavyRain = "HEAVY_RAIN"
    case thunderstorm = "THUNDERSTORM"
    case strongWind = "STRONG_WIND"
    case snow = "SNOW"
    case fog = "FOG"
    case hail = "HAIL"
    case flood = "FLOOD"
    case extremeTemperature = "EXTREME_TEMPERATURE"
    case other = "OTHER"

    var id: Self { self }
}

enum HazardStatus: String, Decodable, Sendable {
    case active = "ACTIVE"
    case forecast = "FORECAST"
    case expired = "EXPIRED"
    case cancelled = "CANCELLED"

    var isCurrentOrForecast: Bool { self == .active || self == .forecast }
}

enum HazardSeverity: String, Decodable, Sendable {
    case info = "INFO"
    case moderate = "MODERATE"
    case high = "HIGH"
    case critical = "CRITICAL"
    case unknown = "UNKNOWN"
}

enum HazardOrigin: String, Decodable, Sendable {
    case official = "OFFICIAL"
    case appGenerated = "APP_GENERATED"
}

struct WeatherHazard: Decodable, Identifiable, Sendable {
    let id: String
    let type: HazardType
    let status: HazardStatus
    let severity: HazardSeverity
    let origin: HazardOrigin
    let geometry: WeatherGeometry
    let issuedAt: Date
    let startsAt: Date
    let endsAt: Date?
    let source: SourceMetadata
    let observedAt: Date?
    let confidence: Double?
    let distanceKm: Double?
    let estimatedArrival: Date?
    let visibilityM: Double?
    let description: String?

    private enum CodingKeys: String, CodingKey {
        case id, type, status, severity, origin, geometry, issuedAt, startsAt, endsAt, source
        case observedAt, confidence, distanceKm, estimatedArrival, visibilityM, description
    }

    init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        id = try values.decode(String.self, forKey: .id)
        type = try values.decode(HazardType.self, forKey: .type)
        status = try values.decode(HazardStatus.self, forKey: .status)
        severity = try values.decode(HazardSeverity.self, forKey: .severity)
        origin = try values.decode(HazardOrigin.self, forKey: .origin)
        geometry = try values.decode(WeatherGeometry.self, forKey: .geometry)
        issuedAt = try values.decode(Date.self, forKey: .issuedAt)
        startsAt = try values.decode(Date.self, forKey: .startsAt)
        endsAt = try values.decode(Date?.self, forKey: .endsAt)
        source = try values.decode(SourceMetadata.self, forKey: .source)
        observedAt = try values.decodeIfPresent(Date.self, forKey: .observedAt)
        confidence = try values.decodeIfPresent(Double.self, forKey: .confidence)
        distanceKm = try values.decodeIfPresent(Double.self, forKey: .distanceKm)
        estimatedArrival = try values.decodeIfPresent(Date.self, forKey: .estimatedArrival)
        visibilityM = try values.decodeIfPresent(Double.self, forKey: .visibilityM)
        description = try values.decodeIfPresent(String.self, forKey: .description)
    }
}

struct OfficialWarning: Decodable, Identifiable, Sendable {
    let hazard: WeatherHazard
    let providerWarningId: String
    let issuer: String
    let authoritySeverity: String

    var id: String { hazard.id }

    private enum CodingKeys: String, CodingKey {
        case origin, providerWarningId, issuer, authoritySeverity
    }

    init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        hazard = try WeatherHazard(from: decoder)
        guard hazard.origin == .official else {
            throw DecodingError.dataCorruptedError(
                forKey: .origin, in: values, debugDescription: "Expected an official warning."
            )
        }
        providerWarningId = try values.decode(String.self, forKey: .providerWarningId)
        issuer = try values.decode(String.self, forKey: .issuer)
        authoritySeverity = try values.decode(String.self, forKey: .authoritySeverity)
    }
}

struct WarningFeature: Decodable, Identifiable, Sendable {
    enum FeatureType: String, Decodable, Sendable {
        case feature = "Feature"
    }

    let type: FeatureType
    let geometry: WeatherGeometry
    let properties: OfficialWarning

    var id: String { properties.id }
}

struct WarningResponse: Decodable, Sendable {
    enum CollectionType: String, Decodable, Sendable {
        case featureCollection = "FeatureCollection"
    }

    let stale: Bool
    let partial: Bool
    let unavailableSources: [String]?
    let type: CollectionType
    let features: [WarningFeature]
}

struct WeatherLayer: Decodable, Identifiable, Sendable {
    enum LayerType: String, Decodable, Sendable {
        case satellite = "SATELLITE"
        case radar = "RADAR"
        case forecast = "FORECAST"
        case warning = "WARNING"
        case visibility = "VISIBILITY"
    }

    let id: String
    let type: LayerType
    let title: String
    let frames: [WeatherLayerFrame]
    let attribution: String
}

struct WeatherLayerFrame: Decodable, Identifiable, Sendable {
    enum Format: String, Decodable, Sendable {
        case raster = "RASTER"
        case vector = "VECTOR"
    }

    let id: String
    let format: Format
    let crs: String
    let bbox: WeatherBounds
    let tileUrlTemplate: String?
    let endpoint: String?
    let observedAt: Date?
    let validAt: Date?
    let expiresAt: Date?
    let source: SourceMetadata
    let stale: Bool
}

struct LayerResponse: Decodable, Sendable {
    let stale: Bool
    let partial: Bool
    let unavailableSources: [String]?
    let layers: [WeatherLayer]
}
