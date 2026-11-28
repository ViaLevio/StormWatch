from dataclasses import dataclass
from typing import Protocol

from stormwatch.domain.models import (
    Bounds,
    Forecast,
    OfficialWarning,
    Position,
    Timestamp,
    WeatherLayerFrame,
)


@dataclass(frozen=True)
class TimeWindow:
    start: Timestamp
    end: Timestamp


@dataclass(frozen=True)
class SatelliteProduct:
    id: str
    title: str


class ForecastProvider(Protocol):
    async def forecast(self, point: Position, window: TimeWindow) -> list[Forecast]: ...


class SatelliteProvider(Protocol):
    async def products(self) -> list[SatelliteProduct]: ...

    async def frames(
        self, product_id: str, region: Bounds, window: TimeWindow
    ) -> list[WeatherLayerFrame]: ...

    async def authorized_frame(self, product_id: str, frame_id: str) -> WeatherLayerFrame: ...


class RadarProvider(Protocol):
    async def radar_frames(self, region: Bounds, window: TimeWindow) -> list[WeatherLayerFrame]: ...


class WarningProvider(Protocol):
    async def warnings(self, region: Bounds, window: TimeWindow) -> list[OfficialWarning]: ...


class ProviderError(Exception):
    """Base class for a provider failure safe to classify at the service boundary."""


class ProviderUnavailable(ProviderError): ...


class ProviderAuthenticationError(ProviderError): ...


class ProviderRateLimited(ProviderError): ...


class ProviderResponseInvalid(ProviderError): ...


class ProviderCoverageUnavailable(ProviderError): ...


class ProviderLicenseRestricted(ProviderError): ...
