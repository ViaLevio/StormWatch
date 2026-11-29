from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
)
from pydantic.alias_generators import to_camel


def utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


def timestamp_input(value: object) -> object:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and len(value) >= 20 and value[10] in "Tt":
        return value
    raise ValueError("Use an ISO-8601 timestamp with an explicit offset")


Timestamp = Annotated[AwareDatetime, BeforeValidator(timestamp_input), AfterValidator(utc)]
Longitude = Annotated[float, Field(ge=-180, le=180)]
Latitude = Annotated[float, Field(ge=-90, le=90)]
Position = tuple[Longitude, Latitude]
Bounds = tuple[Longitude, Latitude, Longitude, Latitude]
Ring = Annotated[list[Position], Field(min_length=4)]


class ContractModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class Point(ContractModel):
    type: Literal["Point"]
    coordinates: Position


class Polygon(ContractModel):
    type: Literal["Polygon"]
    coordinates: Annotated[list[Ring], Field(min_length=1)]

    @model_validator(mode="after")
    def check_closed_rings(self) -> Self:
        if any(ring[0] != ring[-1] for ring in self.coordinates):
            raise ValueError("Polygon rings must be closed")
        return self


class MultiPolygon(ContractModel):
    type: Literal["MultiPolygon"]
    coordinates: Annotated[list[Annotated[list[Ring], Field(min_length=1)]], Field(min_length=1)]

    @model_validator(mode="after")
    def check_closed_rings(self) -> Self:
        for polygon in self.coordinates:
            Polygon(type="Polygon", coordinates=polygon)
        return self


Geometry = Annotated[Point | Polygon | MultiPolygon, Field(discriminator="type")]


class HazardType(StrEnum):
    HEAVY_RAIN = "HEAVY_RAIN"
    THUNDERSTORM = "THUNDERSTORM"
    STRONG_WIND = "STRONG_WIND"
    SNOW = "SNOW"
    FOG = "FOG"
    HAIL = "HAIL"
    FLOOD = "FLOOD"
    EXTREME_TEMPERATURE = "EXTREME_TEMPERATURE"
    OTHER = "OTHER"


class SourceMetadata(ContractModel):
    provider: str
    product: str
    retrieved_at: Timestamp
    attribution: str
    model: str | None = None
    model_run_at: Timestamp | None = None
    observed_at: Timestamp | None = None
    issued_at: Timestamp | None = None
    source_url: str | None = None
    license_id: str | None = None


class WeatherHazard(ContractModel):
    id: str
    type: HazardType
    temperature_kind: Literal["HEAT", "COLD"] | None = None
    status: Literal["ACTIVE", "FORECAST", "EXPIRED", "CANCELLED"]
    severity: Literal["INFO", "MODERATE", "HIGH", "CRITICAL", "UNKNOWN"]
    origin: Literal["OFFICIAL", "APP_GENERATED"]
    geometry: Geometry
    issued_at: Timestamp
    starts_at: Timestamp
    ends_at: Timestamp | None
    source: SourceMetadata
    distance_km: float | None = Field(default=None, ge=0)
    estimated_arrival: Timestamp | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    description: str | None = None
    observed_at: Timestamp | None = None
    visibility_m: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def check_interval(self) -> Self:
        if self.ends_at is not None and self.ends_at < self.starts_at:
            raise ValueError("endsAt must be on or after startsAt")
        return self


class OfficialWarning(WeatherHazard):
    origin: Literal["OFFICIAL"]
    provider_warning_id: str
    issuer: str
    authority_severity: str


class WarningFeature(ContractModel):
    type: Literal["Feature"]
    geometry: Geometry
    properties: OfficialWarning

    @model_validator(mode="after")
    def check_geometry(self) -> Self:
        if self.geometry != self.properties.geometry:
            raise ValueError("Warning geometry must match the feature geometry")
        return self


class WeatherLayerFrame(ContractModel):
    id: str
    format: Literal["RASTER", "VECTOR"]
    crs: Literal["EPSG:3857", "EPSG:4326"]
    bbox: Bounds
    tile_url_template: str | None = None
    endpoint: str | None = None
    observed_at: Timestamp | None = None
    valid_at: Timestamp | None = None
    expires_at: Timestamp | None = None
    stale: bool
    source: SourceMetadata

    @model_validator(mode="after")
    def check_frame(self) -> Self:
        if (self.observed_at is None) == (self.valid_at is None):
            raise ValueError("Provide exactly one of observedAt and validAt")
        if not (self.tile_url_template or self.endpoint):
            raise ValueError("Provide a tile template or an endpoint")
        if self.bbox[1] > self.bbox[3]:
            raise ValueError("The southern latitude must precede the northern latitude")
        return self


class WeatherLayer(ContractModel):
    id: str
    type: Literal["SATELLITE", "RADAR", "FORECAST", "WARNING", "VISIBILITY"]
    title: str
    frames: list[WeatherLayerFrame]
    attribution: str


class Availability(ContractModel):
    stale: bool
    partial: bool
    unavailable_sources: list[str] = Field(default_factory=list)


class Conditions(ContractModel):
    temperature_c: float | None = None
    precipitation_mm_per_hour: float | None = Field(default=None, ge=0)
    wind_speed_km_per_hour: float | None = Field(default=None, ge=0)
    visibility_m: float | None = Field(default=None, ge=0)
    source: SourceMetadata


class Observation(Conditions):
    observed_at: Timestamp


class Forecast(Conditions):
    valid_at: Timestamp


class CurrentResponse(Availability):
    observation: Observation | None


class ForecastResponse(Availability):
    forecasts: list[Forecast]


class HazardResponse(Availability):
    hazards: list[WeatherHazard]
    next_offset: int | None = Field(default=None, ge=0)


class WarningResponse(Availability):
    type: Literal["FeatureCollection"]
    features: list[WarningFeature]


class LayerResponse(Availability):
    layers: list[WeatherLayer]


class SummaryResponse(Availability):
    current: CurrentResponse
    forecast: ForecastResponse
    hazards: HazardResponse


class CrashHotspot(ContractModel):
    """A concentration of recorded accidents near a route. Context only, never an alert."""

    position: Position
    accidents: Annotated[int, Field(ge=1)]
    fatalities: Annotated[int, Field(ge=0)]
    injuries: Annotated[int, Field(ge=0)]
    latest_at: Timestamp


class CrashHistory(ContractModel):
    """How a trip's crash hotspots were found, so clients can describe them accurately."""

    period_start: Timestamp
    period_end: Timestamp
    corridor_meters: Annotated[int, Field(ge=1)]
    cell_meters: Annotated[int, Field(ge=1)]
    minimum_accidents: Annotated[int, Field(ge=1)]
    source: SourceMetadata


class ErrorResponse(ContractModel):
    code: str
    message: str
    request_id: str
    details: dict[str, object] | None = None


class Health(ContractModel):
    status: Literal["ok"] = "ok"
