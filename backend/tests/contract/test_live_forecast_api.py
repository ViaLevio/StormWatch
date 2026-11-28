import asyncio
from datetime import UTC, datetime, timedelta

import httpx

from stormwatch.config.settings import Settings
from stormwatch.domain.models import Forecast, Position, SourceMetadata
from stormwatch.main import create_app
from stormwatch.providers.base import (
    ProviderCoverageUnavailable,
    ProviderError,
    ProviderUnavailable,
    TimeWindow,
)

AT = datetime(2026, 11, 28, 12, tzinfo=UTC)
POINT = {"latitude": 42.1422, "longitude": 24.7499}


class StubForecast:
    def __init__(self) -> None:
        self.calls: list[tuple[Position, TimeWindow]] = []
        self.failure: ProviderError | None = None

    async def forecast(self, point: Position, window: TimeWindow) -> list[Forecast]:
        self.calls.append((point, window))
        if self.failure is not None:
            raise self.failure
        time = window.start.replace(minute=0, second=0, microsecond=0)
        if time < window.start:
            time += timedelta(hours=1)
        return [
            Forecast(
                valid_at=time,
                temperature_c=12.5,
                source=SourceMetadata(
                    provider="Open-Meteo",
                    product="Hourly forecast",
                    attribution="Weather data by Open-Meteo.com",
                    retrieved_at=AT,
                ),
            )
        ]


def test_opt_in_forecast_api_serves_device_coordinates_outside_sofia() -> None:
    async def check() -> None:
        provider = StubForecast()
        app = create_app(Settings(live_forecasts=True), forecast_provider=provider)
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
            ) as client,
        ):
            summary = await client.get("/api/v1/weather/summary", params=POINT)
            assert summary.status_code == 200
            payload = summary.json()
            assert payload["current"]["observation"] is None
            assert payload["hazards"]["hazards"] == []
            assert payload["forecast"]["forecasts"][0]["temperatureC"] == 12.5
            assert payload["forecast"]["partial"] is True
            assert provider.calls[-1][0] == (24.7499, 42.1422)
            for route, items in (("warnings", "features"), ("layers", "layers")):
                response = await client.get(f"/api/v1/weather/{route}", params=POINT)
                assert response.json()["partial"] and response.json()[items] == []
            forecast = await client.get(
                "/api/v1/weather/forecast",
                params={
                    **POINT,
                    "startsAt": AT.isoformat(),
                    "endsAt": AT.isoformat(),
                },
            )
            assert forecast.status_code == 200
            assert forecast.json()["partial"] is False
            provider.failure = ProviderCoverageUnavailable("fixture coverage unavailable")
            missing = await client.get("/api/v1/weather/forecast", params=POINT)
            assert missing.status_code == 200
            assert missing.json()["forecasts"] == []
            assert missing.json()["partial"] is True
            assert missing.json()["unavailableSources"] == ["Open-Meteo"]
            provider.failure = ProviderUnavailable("fixture upstream unavailable")
            failure = await client.get("/api/v1/weather/forecast", params=POINT)
            assert failure.status_code == 503
            assert failure.json()["code"] == "WEATHER_UNAVAILABLE"

    asyncio.run(check())


def test_live_overlay_routes_are_independent_from_point_forecast() -> None:
    from stormwatch.domain.models import HazardResponse, HazardType, WarningResponse
    from stormwatch.services.weather import WeatherQuery

    class Risk:
        async def hazards(self, query: WeatherQuery, types: list[HazardType]) -> HazardResponse:
            assert query.radius_km == 25
            assert types == [HazardType.SNOW]
            return HazardResponse(hazards=[], stale=False, partial=False)

    class Warnings:
        async def warnings(self, query: WeatherQuery) -> WarningResponse:
            assert query.latitude == POINT["latitude"]
            raise ProviderUnavailable("fixture warning outage")

    async def check() -> None:
        provider = StubForecast()
        provider.failure = ProviderUnavailable("fixture point forecast outage")
        app = create_app(
            Settings(live_forecasts=True),
            forecast_provider=provider,
            risk_provider=Risk(),
            warning_provider=Warnings(),
        )
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
            ) as client,
        ):
            params = {**POINT, "radiusKm": 25}
            forecast = await client.get("/api/v1/weather/summary", params=params)
            assert forecast.status_code == 503
            risk = await client.get("/api/v1/weather/hazards", params={**params, "types": "SNOW"})
            assert risk.status_code == 200 and not risk.json()["partial"]
            warnings = await client.get("/api/v1/weather/warnings", params=params)
            assert warnings.status_code == 200 and warnings.json()["partial"]
            assert warnings.json()["unavailableSources"] == ["official warnings"]

    asyncio.run(check())
