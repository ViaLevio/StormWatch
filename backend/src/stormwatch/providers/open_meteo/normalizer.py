"""Validate Open-Meteo hourly data before mapping it to the shared forecast contract."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from stormwatch.domain.models import Forecast, SourceMetadata
from stormwatch.providers.base import (
    ProviderCoverageUnavailable,
    ProviderResponseInvalid,
    TimeWindow,
)

MAX_HOURS = 16 * 24
HOUR = timedelta(hours=1)
NonNegative = Annotated[float, Field(ge=0)]


class ProviderModel(BaseModel):
    model_config = ConfigDict(strict=True, allow_inf_nan=False)


class HourlyUnits(ProviderModel):
    time: Literal["iso8601"]
    temperature_2m: Literal["°C"]
    precipitation: Literal["mm"]
    wind_speed_10m: Literal["km/h"]
    visibility: Literal["m"]


class HourlySeries(ProviderModel):
    time: list[str] = Field(max_length=MAX_HOURS)
    temperature_2m: list[float | None] = Field(max_length=MAX_HOURS)
    precipitation: list[NonNegative | None] = Field(max_length=MAX_HOURS)
    wind_speed_10m: list[NonNegative | None] = Field(max_length=MAX_HOURS)
    visibility: list[NonNegative | None] = Field(max_length=MAX_HOURS)


class ForecastPayload(ProviderModel):
    utc_offset_seconds: Literal[0]
    hourly_units: HourlyUnits
    hourly: HourlySeries


def parse_hour(timestamp: str) -> datetime:
    # The API omits offsets in local-time strings. The envelope must declare zero offset.
    if len(timestamp) < 16 or timestamp[10] != "T":
        raise ValueError("Expected an ISO-8601 timestamp")
    parsed = datetime.fromisoformat(timestamp)
    if parsed.minute or parsed.second or parsed.microsecond:
        raise ValueError("Expected an hourly timestamp")
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    if parsed.utcoffset() != timedelta(0):
        raise ValueError("Expected an hourly UTC timestamp")
    return parsed.astimezone(UTC)


def normalize_forecast(
    raw: bytes | bytearray, window: TimeWindow, retrieved_at: datetime
) -> list[Forecast]:
    try:
        series = ForecastPayload.model_validate_json(raw).hourly
        hours = [parse_hour(timestamp) for timestamp in series.time]
        if any(right - left != HOUR for left, right in zip(hours, hours[1:], strict=False)):
            raise ValueError("Expected consecutive hourly timestamps")
        rows = list(
            zip(
                hours,
                series.temperature_2m,
                series.precipitation,
                series.wind_speed_10m,
                series.visibility,
                strict=True,
            )
        )
    except (ValidationError, ValueError):
        raise ProviderResponseInvalid("Open-Meteo returned invalid hourly forecast data") from None

    source = SourceMetadata(
        provider="Open-Meteo",
        product="Hourly weather forecast",
        retrieved_at=retrieved_at,
        attribution="Weather data by Open-Meteo.com",
        source_url="https://open-meteo.com/en/docs",
        license_id="CC-BY-4.0",
    )
    forecasts = [
        Forecast(
            valid_at=timestamp,
            temperature_c=temperature,
            precipitation_mm_per_hour=precipitation,
            wind_speed_km_per_hour=wind,
            visibility_m=visibility,
            source=source,
        )
        for timestamp, temperature, precipitation, wind, visibility in rows
        if window.start <= timestamp <= window.end
    ]
    if not any(
        any(
            value is not None
            for value in (
                forecast.temperature_c,
                forecast.precipitation_mm_per_hour,
                forecast.wind_speed_km_per_hour,
                forecast.visibility_m,
            )
        )
        for forecast in forecasts
    ):
        raise ProviderCoverageUnavailable(
            "Open-Meteo supplied no forecast for the requested window"
        )
    return forecasts
