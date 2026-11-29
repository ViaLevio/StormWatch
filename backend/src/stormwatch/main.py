import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from typing import cast
from uuid import uuid4

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from redis import Redis
from redis.backoff import NoBackoff
from redis.retry import Retry
from sqlalchemy import Engine, select
from sqlalchemy.exc import SQLAlchemyError

from stormwatch.api.errors import ApiError, error_response
from stormwatch.api.v1.admin import router as admin_router
from stormwatch.api.v1.health import router as health_router
from stormwatch.api.v1.installations import router as installation_router
from stormwatch.api.v1.routes import router as routes_router
from stormwatch.api.v1.weather import router as weather_router
from stormwatch.config.settings import Settings
from stormwatch.domain.models import ErrorResponse, Health
from stormwatch.persistence.database import make_engine
from stormwatch.persistence.models import Device
from stormwatch.providers.base import ForecastProvider
from stormwatch.providers.eumetsat.adapter import EumetsatSatelliteProvider
from stormwatch.providers.meteoalarm import MeteoAlarmWarnings
from stormwatch.providers.open_meteo.adapter import OpenMeteoForecastProvider
from stormwatch.providers.open_meteo.risk import OpenMeteoRiskProvider
from stormwatch.providers.radar.adapter import RainViewerRadarProvider
from stormwatch.providers.sentinel_detail import SentinelDetail
from stormwatch.providers.sentinel_scenes import SentinelScenes
from stormwatch.providers.valhalla import Valhalla
from stormwatch.runtime.cache import CachedLayers, CachedWeather, RedisWeatherCache
from stormwatch.runtime.telemetry import RuntimeTelemetry, TelemetryRuntime
from stormwatch.services.crash_history import CrashHistoryService
from stormwatch.services.forecast_only import ForecastOnlyWeather, RiskProvider, WarningProvider
from stormwatch.services.live_layers import LiveImageryLayers
from stormwatch.services.weather import (
    FixtureLayerCatalog,
    FixtureWeatherService,
    LayerCatalog,
    WeatherService,
)

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    weather: WeatherService | None = None,
    layers: LayerCatalog | None = None,
    telemetry: RuntimeTelemetry | None = None,
    forecast_provider: ForecastProvider | None = None,
    risk_provider: RiskProvider | None = None,
    warning_provider: WarningProvider | None = None,
) -> FastAPI:
    config = settings or Settings()
    default_telemetry = telemetry or TelemetryRuntime(export=False).telemetry

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.weather = weather
        app.state.layers = layers
        if weather is None and not config.live_forecasts:
            try:
                app.state.weather = FixtureWeatherService(config.fixture_dir)
            except (OSError, ValidationError):
                logger.error("Weather fixture initialization failed")
        if layers is None and not config.live_forecasts:
            try:
                app.state.layers = FixtureLayerCatalog(config.fixture_dir)
            except (OSError, ValidationError):
                logger.error("Layer fixture initialization failed")
        engine = make_engine(config.database_url) if config.database_url else None
        app.state.database = engine
        app.state.admin_token = config.admin_token
        runtime = (
            TelemetryRuntime(export=True) if config.export_telemetry and telemetry is None else None
        )
        app.state.telemetry = runtime.telemetry if runtime else default_telemetry
        async with AsyncExitStack() as resources:
            client = await resources.enter_async_context(httpx.AsyncClient())
            app.state.flood_client = client
            official_warnings = MeteoAlarmWarnings(client)
            app.state.trip_router = (
                Valhalla(client, config.valhalla_url, official_warnings)
                if config.valhalla_url
                else None
            )
            app.state.crash_history = CrashHistoryService(engine) if engine is not None else None
            app.state.sentinel_scenes = SentinelScenes(client)
            app.state.sentinel_detail = (
                SentinelDetail(client, config.sentinel_client_id, config.sentinel_client_secret)
                if config.sentinel_client_id and config.sentinel_client_secret
                else None
            )
            if config.live_forecasts:
                risk = risk_provider
                warnings = warning_provider
                if config.live_hazard_map:
                    risk = risk or OpenMeteoRiskProvider(client)
                    warnings = warnings or official_warnings
                live_weather = ForecastOnlyWeather(
                    forecast_provider or OpenMeteoForecastProvider(client), risk, warnings
                )
                app.state.weather = live_weather
                app.state.layers = live_weather
            satellite = (
                EumetsatSatelliteProvider(
                    client,
                    deployment_terms_confirmed=True,
                    tile_url_template="/api/v1/weather/geocolour/{frame}/{z}/{x}/{y}.png",
                )
                if config.live_geocolour
                else None
            )
            app.state.geocolour = satellite
            if (config.local_radar or satellite is not None) and layers is None:
                radar = (
                    RainViewerRadarProvider(client, deployment_terms_confirmed=True)
                    if config.local_radar
                    else None
                )
                app.state.layers = LiveImageryLayers(radar=radar, satellite=satellite)
            if engine is not None:
                resources.callback(engine.dispose)
            if runtime is not None:
                resources.callback(runtime.shutdown)
            if engine is not None:
                app.state.telemetry.observe_provider_freshness(engine)
            if config.redis_url and not config.live_forecasts:
                redis = Redis.from_url(
                    config.redis_url,
                    socket_connect_timeout=0.2,
                    socket_timeout=0.2,
                    retry=Retry(NoBackoff(), 0),
                )
                resources.callback(redis.close)
                cache = RedisWeatherCache(redis, config.cache_namespace, config.cache_key)
                if app.state.weather is not None:
                    app.state.weather = CachedWeather(app.state.weather, cache)
                if app.state.layers is not None and not isinstance(
                    app.state.layers, LiveImageryLayers
                ):
                    app.state.layers = CachedLayers(app.state.layers, cache)
            yield

    app = FastAPI(
        title="StormWatch",
        version="0.1.0",
        lifespan=lifespan,
        # The runtime owns instrumentation so native validation logs cannot export request inputs.
        telemetry={
            "tracing": False,
            "metrics": False,
            "logs": False,
            "operation_spans": False,
            "auto_configure": False,
        },
    )
    app.state.telemetry = default_telemetry

    @app.middleware("http")
    async def attach_request_id(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request.state.request_id = uuid4().hex
        instrument = cast(RuntimeTelemetry, request.app.state.telemetry)
        response = await instrument.instrument(request, call_next)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, error: ApiError) -> JSONResponse:
        return error_response(request, error)

    @app.exception_handler(RequestValidationError)
    async def handle_validation(request: Request, error: RequestValidationError) -> JSONResponse:
        return error_response(
            request, ApiError(422, "VALIDATION_ERROR", "Invalid request parameters")
        )

    @app.exception_handler(SQLAlchemyError)
    async def handle_database_error(request: Request, error: SQLAlchemyError) -> JSONResponse:
        logger.error("Persistence request failed (%s)", type(error).__name__)
        return error_response(
            request, ApiError(503, "DATABASE_UNAVAILABLE", "Persistence is unavailable")
        )

    @app.get("/ready", responses={503: {"model": ErrorResponse}})
    def ready(request: Request) -> Health:
        if request.app.state.weather is None or request.app.state.layers is None:
            raise ApiError(503, "NOT_READY", "Weather services are unavailable")
        engine = cast(Engine | None, request.app.state.database)
        if engine is not None:
            try:
                with engine.connect() as connection:
                    connection.execute(select(Device.id).limit(0))
            except SQLAlchemyError as error:
                raise ApiError(503, "NOT_READY", "Persistence is unavailable") from error
        return Health()

    app.include_router(health_router)
    app.include_router(health_router, prefix="/api/v1")
    app.include_router(
        weather_router,
        prefix="/api/v1",
        responses={
            400: {"model": ErrorResponse},
            422: {"model": ErrorResponse},
            429: {"model": ErrorResponse},
            503: {"model": ErrorResponse},
        },
    )
    for router in (installation_router, admin_router, routes_router):
        app.include_router(
            router,
            prefix="/api/v1",
            responses={422: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
        )
    return app


app = create_app()
