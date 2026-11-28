"""Screen coarse Open-Meteo forecast cells for nearby weather hazards."""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from math import ceil, cos, floor, isfinite, radians
from typing import Annotated, Literal

import httpx
from pydantic import Field, ValidationError

from stormwatch.domain.models import (
    HazardResponse,
    HazardType,
    Polygon,
    Position,
    SourceMetadata,
    WeatherHazard,
)
from stormwatch.geo.distance import distance_km
from stormwatch.intelligence.thresholds import DEFAULT_THRESHOLDS, Levels
from stormwatch.providers.base import ProviderError
from stormwatch.providers.http import check_timeout, fetch
from stormwatch.providers.open_meteo.adapter import ENDPOINT
from stormwatch.providers.open_meteo.normalizer import HOUR, ProviderModel, parse_hour
from stormwatch.services.weather import WeatherQuery

FORECAST_HOURS = 24
MAX_CELLS = 81
BASE_CELL_DEGREES = 0.125
SOURCE = "Open-Meteo forecast risk"
SUPPORTED_TYPES = (
    HazardType.HEAVY_RAIN,
    HazardType.STRONG_WIND,
    HazardType.SNOW,
    HazardType.EXTREME_TEMPERATURE,
)
# StormWatch screening levels for hourly rain (mm), gusts (km/h), snowfall (cm), and heat (°C).
# They give approximate forecast risk and are independent of national warning criteria.
THRESHOLDS = (
    DEFAULT_THRESHOLDS.heavy_rain,
    Levels(65, 85, 110),
    Levels(2, 5, 10),
    Levels(34, 38, 42),
)
METRICS = ("liquid rain", "wind gust", "snowfall", "air temperature")
UNITS = ("mm/h", "km/h", "cm/h", "°C")
NonNegative = Annotated[float, Field(ge=0)]
NonNegativeSeries = Annotated[list[NonNegative | None], Field(max_length=FORECAST_HOURS)]


class HourlyUnits(ProviderModel):
    time: Literal["iso8601"]
    rain: Literal["mm"]
    showers: Literal["mm"]
    wind_gusts_10m: Literal["km/h"]
    snowfall: Literal["cm"]
    temperature_2m: Literal["°C"]


class HourlyRisk(ProviderModel):
    time: list[str] = Field(max_length=FORECAST_HOURS)
    rain: NonNegativeSeries
    showers: NonNegativeSeries
    wind_gusts_10m: NonNegativeSeries
    snowfall: NonNegativeSeries
    temperature_2m: list[float | None] = Field(max_length=FORECAST_HOURS)


class RiskPayload(ProviderModel):
    utc_offset_seconds: Literal[0]
    hourly_units: HourlyUnits
    hourly: HourlyRisk


def nearby_cells(query: WeatherQuery) -> tuple[list[Position], float]:
    radius = query.radius_km if query.radius_km is not None else 25
    latitude, longitude = query.latitude, query.longitude
    if not all(isfinite(number) for number in (radius, latitude, longitude)):
        return [], 0
    if not (1 <= radius <= 100 and abs(latitude) <= 70 and abs(longitude) <= 180):
        return [], 0

    delta_lat = radius / 110
    delta_lon = radius / (110 * cos(radians(abs(latitude) + delta_lat)))
    step = BASE_CELL_DEGREES
    while True:
        half = step / 2
        if abs(longitude) + delta_lon + step > 180:
            return [], step
        rows = range(
            ceil((latitude - delta_lat - half) / step),
            floor((latitude + delta_lat + half) / step) + 1,
        )
        columns = range(
            ceil((longitude - delta_lon - half) / step),
            floor((longitude + delta_lon + half) / step) + 1,
        )
        if len(rows) * len(columns) <= MAX_CELLS:
            break
        step *= 2

    centers: list[Position] = []
    for row in rows:
        for column in columns:
            center = (column * step, row * step)
            near = (
                min(max(longitude, center[0] - half), center[0] + half),
                min(max(latitude, center[1] - half), center[1] + half),
            )
            if distance_km((longitude, latitude), near) <= radius:
                centers.append(center)
    return centers, step


def cell_geometry(center: Position, step: float) -> Polygon:
    longitude, latitude = center
    half = step / 2
    west, east = longitude - half, longitude + half
    south, north = latitude - half, latitude + half
    return Polygon(
        type="Polygon",
        coordinates=[[(west, south), (east, south), (east, north), (west, north), (west, south)]],
    )


class OpenMeteoRiskProvider:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        timeout_seconds: float = 8,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._client = client
        self._timeout = check_timeout(timeout_seconds)
        self._clock = clock

    async def hazards(self, query: WeatherQuery, types: list[HazardType]) -> HazardResponse:
        requested = [
            index
            for index, hazard_type in enumerate(SUPPORTED_TYPES)
            if not types or hazard_type in types
        ]
        if not requested:
            return risk_response([], partial=False)

        now = self._clock()
        end = now + FORECAST_HOURS * HOUR
        if query.at is not None and not now <= query.at < end:
            return risk_response([], partial=True)
        centers, step = nearby_cells(query)
        if not centers:
            return risk_response([], partial=True)

        next_hour = now.replace(minute=0, second=0, microsecond=0) + HOUR
        hours = [next_hour + index * HOUR for index in range(FORECAST_HOURS)]
        params = {
            "latitude": ",".join(str(latitude) for _, latitude in centers),
            "longitude": ",".join(str(longitude) for longitude, _ in centers),
            "hourly": "rain,showers,wind_gusts_10m,snowfall,temperature_2m",
            "temperature_unit": "celsius",
            "precipitation_unit": "mm",
            "wind_speed_unit": "kmh",
            "timezone": "GMT",
            "timeformat": "iso8601",
            "start_hour": hours[0].strftime("%Y-%m-%dT%H:%M"),
            "end_hour": hours[-1].strftime("%Y-%m-%dT%H:%M"),
        }
        try:
            result = await fetch(
                self._client,
                ENDPOINT,
                provider="Open-Meteo",
                params=params,
                accept="application/json",
                timeout_seconds=self._timeout,
                max_bytes=512 * 1024,
                now=now,
            )
            payload = json.loads(result.content)
        except (ProviderError, ValueError, RecursionError):
            return risk_response([], partial=True)
        if len(centers) == 1 and isinstance(payload, dict):
            payload = [payload]
        if not isinstance(payload, list) or len(payload) != len(centers):
            return risk_response([], partial=True)

        retrieved = self._clock()
        source = SourceMetadata(
            provider="Open-Meteo",
            product="Hourly forecasts for StormWatch risk screening",
            retrieved_at=retrieved,
            attribution="Weather data by Open-Meteo.com",
            source_url="https://open-meteo.com/en/docs",
            license_id="CC-BY-4.0",
        )
        hazards: list[WeatherHazard] = []
        partial = False
        for center, row in zip(centers, payload, strict=True):
            try:
                series = RiskPayload.model_validate(row).hourly
                if [parse_hour(timestamp) for timestamp in series.time] != hours:
                    raise ValueError("Incomplete forecast window")
                liquid_rain = [
                    rain + shower if rain is not None and shower is not None else None
                    for rain, shower in zip(series.rain, series.showers, strict=True)
                ]
            except (ValidationError, ValueError):
                partial = True
                continue
            values = (liquid_rain, series.wind_gusts_10m, series.snowfall, series.temperature_2m)
            for index in requested:
                forecasts = values[index]
                if len(forecasts) != len(hours):
                    partial = True
                    continue
                partial |= any(value is None for value in forecasts)
                hazard = self._risk_for_cell(
                    index, forecasts, hours, now, end, query.at, center, step, source
                )
                if hazard is not None:
                    hazards.append(hazard)
        hazards.sort(key=lambda hazard: (hazard.starts_at, hazard.id))
        return risk_response(hazards, partial=partial)

    @staticmethod
    def _risk_for_cell(
        index: int,
        forecasts: list[float | None],
        hours: list[datetime],
        now: datetime,
        end: datetime,
        at: datetime | None,
        center: Position,
        step: float,
        source: SourceMetadata,
    ) -> WeatherHazard | None:
        # Each cell shows its strongest qualifying hour per hazard. Pick the earliest tie.
        strongest: tuple[float, datetime, datetime, datetime] | None = None
        for valid_at, value in zip(hours, forecasts, strict=True):
            is_temperature = SUPPORTED_TYPES[index] is HazardType.EXTREME_TEMPERATURE
            lower, upper = (
                (valid_at, valid_at + HOUR)
                if is_temperature
                else (
                    valid_at - HOUR,
                    valid_at,
                )
            )
            start, finish = max(now, lower), min(end, upper)
            if start >= finish or (at is not None and not start <= at < finish):
                continue
            if value is not None and (strongest is None or value > strongest[0]):
                strongest = (value, valid_at, start, finish)

        if strongest is None:
            return None
        value, valid_at, start, finish = strongest
        severity = THRESHOLDS[index].severity(value)
        if severity is None:
            return None
        kind = SUPPORTED_TYPES[index]
        longitude, latitude = center
        return WeatherHazard(
            id=f"forecast-risk:{kind}:{step}:{latitude}:{longitude}:{valid_at:%Y%m%dT%H}",
            type=kind,
            temperature_kind="HEAT" if kind is HazardType.EXTREME_TEMPERATURE else None,
            status="FORECAST",
            severity=severity,
            origin="APP_GENERATED",
            geometry=cell_geometry(center, step),
            issued_at=source.retrieved_at,
            starts_at=start,
            ends_at=finish,
            source=source,
            description=(
                f"Forecast {METRICS[index]} of {value:g} {UNITS[index]} at the sampled cell. "
                "The shaded area is approximate."
            ),
        )


def risk_response(hazards: list[WeatherHazard], *, partial: bool) -> HazardResponse:
    return HazardResponse(
        hazards=hazards,
        stale=False,
        partial=partial,
        unavailable_sources=[SOURCE] if partial else [],
    )
