from datetime import UTC, date, datetime, timedelta
from typing import Annotated, cast

import httpx
from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from stormwatch.api.errors import ApiError
from stormwatch.domain import models
from stormwatch.providers.base import ProviderError
from stormwatch.providers.eumetsat.adapter import EumetsatSatelliteProvider
from stormwatch.providers.flood_monitoring import FloodLayer, flood_tile
from stormwatch.providers.sentinel_detail import SatelliteAreaMetrics, SentinelDetail
from stormwatch.providers.sentinel_scenes import SentinelObservations, SentinelScenes
from stormwatch.services.forecast_only import ForecastOnlyWeather
from stormwatch.services.live_layers import GEOCOLOUR, LiveImageryLayers
from stormwatch.services.weather import LayerCatalog, WeatherQuery, WeatherService

router = APIRouter(prefix="/weather", tags=["weather"])
Latitude = Annotated[float, Query(ge=-90, le=90)]
Longitude = Annotated[float, Query(ge=-180, le=180)]
Radius = Annotated[float | None, Query(alias="radiusKm", ge=1, le=100)]
At = Annotated[models.Timestamp | None, Query()]


def get_weather(request: Request) -> WeatherService | ForecastOnlyWeather:
    service = cast(WeatherService | ForecastOnlyWeather | None, request.app.state.weather)
    if service is None:
        raise ApiError(503, "WEATHER_UNAVAILABLE", "Weather data is unavailable")
    return service


def get_layers(request: Request) -> LayerCatalog | LiveImageryLayers:
    service = cast(LayerCatalog | LiveImageryLayers | None, request.app.state.layers)
    if service is None:
        raise ApiError(503, "LAYERS_UNAVAILABLE", "Weather layers are unavailable")
    return service


Weather = Annotated[WeatherService | ForecastOnlyWeather, Depends(get_weather)]
Layers = Annotated[LayerCatalog | LiveImageryLayers, Depends(get_layers)]


class GeoJSONResponse(JSONResponse):
    media_type = "application/geo+json"


@router.get("/current")
def current(latitude: Latitude, longitude: Longitude, service: Weather) -> models.CurrentResponse:
    return service.current(WeatherQuery(latitude, longitude))


@router.get("/forecast")
async def forecast(
    latitude: Latitude,
    longitude: Longitude,
    service: Weather,
    start: Annotated[models.Timestamp | None, Query(alias="startsAt")] = None,
    end: Annotated[models.Timestamp | None, Query(alias="endsAt")] = None,
) -> models.ForecastResponse:
    if start is not None and end is not None and start > end:
        raise ApiError(422, "VALIDATION_ERROR", "startsAt must be on or before endsAt")
    query = WeatherQuery(latitude, longitude)
    if isinstance(service, ForecastOnlyWeather):
        try:
            return await service.forecast(query, start, end)
        except (ValueError, OverflowError):
            raise ApiError(422, "VALIDATION_ERROR", "Invalid forecast time window") from None
        except ProviderError:
            raise ApiError(503, "WEATHER_UNAVAILABLE", "Weather data is unavailable") from None
    return await run_in_threadpool(service.forecast, query, start, end)


@router.get("/summary")
async def summary(
    latitude: Latitude, longitude: Longitude, service: Weather, radius: Radius = None
) -> models.SummaryResponse:
    query = WeatherQuery(latitude, longitude, radius)
    if isinstance(service, ForecastOnlyWeather):
        try:
            return await service.summary(query)
        except ProviderError:
            raise ApiError(503, "WEATHER_UNAVAILABLE", "Weather data is unavailable") from None
    return await run_in_threadpool(service.summary, query)


@router.get("/hazards")
async def hazards(
    latitude: Latitude,
    longitude: Longitude,
    service: Weather,
    radius: Radius = None,
    at: At = None,
    types: Annotated[list[models.HazardType] | None, Query(max_length=20)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> models.HazardResponse:
    query = WeatherQuery(latitude, longitude, radius, at)
    if isinstance(service, ForecastOnlyWeather):
        results = await service.hazards(query, types or [])
    else:
        results = await run_in_threadpool(service.hazards, query, types or [])
    end = offset + limit
    return results.model_copy(
        update={
            "hazards": results.hazards[offset:end],
            "next_offset": end if end < len(results.hazards) and end <= 10_000 else None,
        }
    )


@router.get("/hazards/{id}", responses={404: {"model": models.ErrorResponse}})
def hazard(id: str, service: Weather) -> models.WeatherHazard:
    result = service.hazard(id)
    if result is None:
        raise ApiError(404, "HAZARD_NOT_FOUND", "Hazard not found")
    return result


@router.get("/warnings", response_class=GeoJSONResponse)
async def warnings(
    latitude: Latitude,
    longitude: Longitude,
    service: Weather,
    radius: Radius = None,
    at: At = None,
) -> models.WarningResponse:
    query = WeatherQuery(latitude, longitude, radius, at)
    if isinstance(service, ForecastOnlyWeather):
        return await service.warnings(query)
    return await run_in_threadpool(service.warnings, query)


@router.get("/layers")
async def layers(
    latitude: Latitude, longitude: Longitude, service: Layers, at: At = None
) -> models.LayerResponse:
    query = WeatherQuery(latitude, longitude, at=at)
    if isinstance(service, LiveImageryLayers):
        return await service.layers(query)
    return await run_in_threadpool(service.layers, query)


@router.get("/satellite-scenes")
async def satellite_scenes(
    latitude: Latitude, longitude: Longitude, request: Request
) -> SentinelObservations:
    provider = cast(SentinelScenes, request.app.state.sentinel_scenes)
    try:
        return await provider.lookup(latitude, longitude)
    except ProviderError:
        raise ApiError(503, "SATELLITE_UNAVAILABLE", "Satellite catalogue is unavailable") from None


def get_sentinel_detail(request: Request) -> SentinelDetail:
    provider = cast(SentinelDetail | None, request.app.state.sentinel_detail)
    if provider is None:
        raise ApiError(
            503, "SATELLITE_DETAIL_DISABLED", "Sentinel Hub credentials are not configured"
        )
    return provider


def validate_capture(latitude: float, captured_at: datetime) -> None:
    now = datetime.now(UTC)
    if not now - timedelta(days=30) <= captured_at <= now or not -80 <= latitude <= 84:
        raise ApiError(422, "VALIDATION_ERROR", "Unsupported satellite location or capture time")


@router.get(
    "/satellite-detail", response_class=Response, responses={200: {"content": {"image/png": {}}}}
)
async def satellite_detail(
    latitude: Latitude,
    longitude: Longitude,
    captured_at: Annotated[models.Timestamp, Query(alias="capturedAt")],
    request: Request,
) -> Response:
    provider = get_sentinel_detail(request)
    validate_capture(latitude, captured_at)
    try:
        image = await provider.crop(latitude, longitude, captured_at)
    except ProviderError:
        raise ApiError(503, "SATELLITE_UNAVAILABLE", "Detailed imagery unavailable") from None
    return Response(image, media_type="image/png", headers={"Cache-Control": "private, no-store"})


@router.get("/satellite-metrics")
async def satellite_metrics(
    latitude: Latitude,
    longitude: Longitude,
    captured_at: Annotated[models.Timestamp, Query(alias="capturedAt")],
    request: Request,
) -> SatelliteAreaMetrics:
    provider = get_sentinel_detail(request)
    validate_capture(latitude, captured_at)
    try:
        return await provider.metrics(latitude, longitude, captured_at)
    except ProviderError:
        raise ApiError(503, "SATELLITE_UNAVAILABLE", "Satellite metrics unavailable") from None


@router.get(
    "/flood-tiles/{layer}/{day}/{z}/{x}/{y}.png",
    response_class=Response,
    responses={200: {"content": {"image/png": {}}}},
)
async def observed_flood_tile(
    layer: FloodLayer, day: date, z: int, x: int, y: int, request: Request
) -> Response:
    client = cast(httpx.AsyncClient, request.app.state.flood_client)
    try:
        image = await flood_tile(client, layer, day, z, x, y)
    except ValueError:
        raise ApiError(422, "VALIDATION_ERROR", "Invalid flood tile or observation date") from None
    except ProviderError:
        raise ApiError(503, "FLOOD_IMAGERY_UNAVAILABLE", "Flood imagery is unavailable") from None
    return Response(image, media_type="image/png")


@router.get(
    "/geocolour/{frame}/{z}/{x}/{y}.png",
    response_class=Response,
    responses={200: {"content": {"image/png": {}}}},
)
async def geocolour_tile(frame: str, z: int, x: int, y: int, request: Request) -> Response:
    provider = cast(EumetsatSatelliteProvider | None, request.app.state.geocolour)
    if provider is None:
        raise ApiError(503, "SATELLITE_UNAVAILABLE", "Weather satellite imagery is disabled")
    try:
        image = await provider.tile(GEOCOLOUR, frame, z, x, y)
    except ValueError:
        raise ApiError(422, "VALIDATION_ERROR", "Invalid weather satellite tile") from None
    except ProviderError:
        raise ApiError(503, "SATELLITE_UNAVAILABLE", "Weather satellite tile unavailable") from None
    return Response(image, media_type="image/png", headers={"Cache-Control": "public, max-age=600"})
