"""Serve live forecasts and optional hazard overlays."""

from datetime import UTC, datetime, timedelta
from typing import Protocol

from stormwatch.domain import models
from stormwatch.providers.base import (
    ForecastProvider,
    ProviderCoverageUnavailable,
    ProviderError,
    TimeWindow,
)
from stormwatch.services.weather import WeatherQuery

HOUR = timedelta(hours=1)
WINDOW = timedelta(hours=24)


class RiskProvider(Protocol):
    async def hazards(
        self, query: WeatherQuery, types: list[models.HazardType]
    ) -> models.HazardResponse: ...


class WarningProvider(Protocol):
    async def warnings(self, query: WeatherQuery) -> models.WarningResponse: ...


class ForecastOnlyWeather:
    def __init__(
        self,
        provider: ForecastProvider,
        risk_provider: RiskProvider | None = None,
        warning_provider: WarningProvider | None = None,
    ) -> None:
        self.provider = provider
        self.risk_provider = risk_provider
        self.warning_provider = warning_provider

    async def forecast(
        self, query: WeatherQuery, start: datetime | None, end: datetime | None
    ) -> models.ForecastResponse:
        first = start or (end - WINDOW if end is not None else datetime.now(UTC))
        last = end or first + WINDOW
        window = TimeWindow(first, last)
        try:
            forecasts = await self.provider.forecast((query.longitude, query.latitude), window)
        except ProviderCoverageUnavailable:
            forecasts = []
        first_hour = first.replace(minute=0, second=0, microsecond=0)
        if first_hour < first:
            first_hour += HOUR
        expected = max(0, (last - first_hour) // HOUR + 1)
        usable_hours = {
            item.valid_at
            for item in forecasts
            if first_hour <= item.valid_at <= last
            and any(
                value is not None
                for value in (
                    item.temperature_c,
                    item.precipitation_mm_per_hour,
                    item.wind_speed_km_per_hour,
                    item.visibility_m,
                )
            )
        }
        partial = len(usable_hours) < expected
        return models.ForecastResponse(
            forecasts=forecasts,
            stale=False,
            partial=partial,
            unavailable_sources=["Open-Meteo"] if partial else [],
        )

    async def summary(self, query: WeatherQuery) -> models.SummaryResponse:
        forecast = await self.forecast(query, None, None)
        return models.SummaryResponse(
            current=self.current(query),
            forecast=forecast,
            hazards=self.unavailable_hazards(),
            stale=forecast.stale,
            partial=True,
            unavailable_sources=["observations", "hazards", *forecast.unavailable_sources],
        )

    def current(self, query: WeatherQuery) -> models.CurrentResponse:
        return models.CurrentResponse(
            observation=None,
            stale=False,
            partial=True,
            unavailable_sources=["observations"],
        )

    async def hazards(
        self, query: WeatherQuery, types: list[models.HazardType]
    ) -> models.HazardResponse:
        if self.risk_provider is not None:
            try:
                return await self.risk_provider.hazards(query, types)
            except ProviderError:
                pass
        return self.unavailable_hazards()

    @staticmethod
    def unavailable_hazards() -> models.HazardResponse:
        return models.HazardResponse(
            hazards=[],
            stale=False,
            partial=True,
            unavailable_sources=["hazards"],
        )

    def hazard(self, hazard_id: str) -> models.WeatherHazard | None:
        return None

    async def warnings(self, query: WeatherQuery) -> models.WarningResponse:
        if self.warning_provider is not None:
            try:
                return await self.warning_provider.warnings(query)
            except ProviderError:
                pass
        return models.WarningResponse(
            type="FeatureCollection",
            features=[],
            stale=False,
            partial=True,
            unavailable_sources=["official warnings"],
        )

    def layers(self, query: WeatherQuery) -> models.LayerResponse:
        return models.LayerResponse(
            layers=[],
            stale=False,
            partial=True,
            unavailable_sources=["imagery"],
        )
