import asyncio
from datetime import UTC, datetime, timedelta

import httpx

from stormwatch.domain.models import HazardType
from stormwatch.providers.open_meteo.risk import OpenMeteoRiskProvider
from stormwatch.services.weather import WeatherQuery

NOW = datetime(2026, 11, 28, 12, 30, tzinfo=UTC)
POINT = WeatherQuery(42.1422, 24.7499, 25)


def run_query(handler, query=POINT, types=None):
    async def fetch():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await OpenMeteoRiskProvider(client, clock=lambda: NOW).hazards(
                query, types or []
            )

    return asyncio.run(fetch())


def weather_row(request, *, first_rain=20, first_gust=80, first_snow=4, first_heat=39):
    start = datetime.fromisoformat(request.url.params["start_hour"])
    return {
        "utc_offset_seconds": 0,
        "hourly_units": {
            "time": "iso8601",
            "rain": "mm",
            "showers": "mm",
            "wind_gusts_10m": "km/h",
            "snowfall": "cm",
            "temperature_2m": "°C",
        },
        "hourly": {
            "time": [
                (start + timedelta(hours=index)).isoformat(timespec="minutes")
                for index in range(24)
            ],
            "rain": [first_rain, *([0] * 23)],
            "showers": [0] * 24,
            "wind_gusts_10m": [first_gust, *([0] * 23)],
            "snowfall": [first_snow, *([0] * 23)],
            "temperature_2m": [first_heat, *([20] * 23)],
        },
    }


def test_samples_coarse_grid_and_builds_traceable_polygon_forecasts():
    def respond(request):
        assert str(request.url).startswith("https://api.open-meteo.com/v1/forecast?")
        latitudes = request.url.params["latitude"].split(",")
        longitudes = request.url.params["longitude"].split(",")
        assert 4 <= len(latitudes) == len(longitudes) <= 81
        assert "42.1422" not in latitudes and "24.7499" not in longitudes
        assert request.url.params["start_hour"] == "2026-11-28T13:00"
        assert request.url.params["end_hour"] == "2026-11-29T12:00"
        return httpx.Response(200, json=[weather_row(request)] * len(latitudes))

    first = run_query(respond)
    again = run_query(respond)
    assert not first.partial
    assert first == again
    assert {hazard.type for hazard in first.hazards} == {
        HazardType.HEAVY_RAIN,
        HazardType.STRONG_WIND,
        HazardType.SNOW,
        HazardType.EXTREME_TEMPERATURE,
    }
    assert len({hazard.id for hazard in first.hazards}) == len(first.hazards)
    for hazard in first.hazards:
        assert hazard.origin == "APP_GENERATED"
        assert hazard.status == "FORECAST"
        assert hazard.geometry.type == "Polygon"
        assert hazard.source.provider == "Open-Meteo"
        assert NOW <= hazard.starts_at < hazard.ends_at <= NOW + timedelta(hours=24)


def test_missing_data_qualified_as_partial_and_other_valid_cells_are_kept():
    def respond(request):
        count = len(request.url.params["latitude"].split(","))
        return httpx.Response(
            200,
            json=[
                weather_row(request, first_rain=None),
                *[weather_row(request)] * (count - 1),
            ],
        )

    data = run_query(respond, types=[HazardType.HEAVY_RAIN])
    assert data.partial
    assert data.unavailable_sources == ["Open-Meteo forecast risk"]
    assert data.hazards
    assert {hazard.type for hazard in data.hazards} == {HazardType.HEAVY_RAIN}


def test_no_threshold_hits_is_distinct_from_provider_error():
    def respond(request):
        count = len(request.url.params["latitude"].split(","))
        return httpx.Response(
            200,
            json=[
                weather_row(
                    request,
                    first_rain=0,
                    first_gust=0,
                    first_snow=0,
                    first_heat=25,
                )
            ]
            * count,
        )

    data = run_query(respond)
    assert not data.hazards and not data.partial
    missing = run_query(lambda _: httpx.Response(503))
    assert missing.partial and not missing.hazards


def test_unsupported_geography_and_past_window_do_not_call_provider():
    def fail(_):
        raise AssertionError("Unsupported forecast grid should not contact the provider")

    for query in (
        WeatherQuery(89.999, 20, 25),
        WeatherQuery(46, 179.98, 25),
        WeatherQuery(42.14, 24.75, 25, NOW - timedelta(days=1)),
    ):
        assert run_query(fail, query=query).partial
