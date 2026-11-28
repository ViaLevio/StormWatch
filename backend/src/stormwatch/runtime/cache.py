import hashlib
import hmac
import json
import secrets
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import cast

from pydantic import ValidationError
from redis import Redis
from redis.exceptions import RedisError

from stormwatch.domain import models
from stormwatch.services.weather import LayerCatalog, WeatherQuery, WeatherService

# Durations in seconds. The response TTL is also bounded by source and frame deadlines.
POLICY = {
    "current": (30, 600),
    "forecast": (120, 1800),
    "hazards": (30, 300),
    "hazard": (30, 300),
    "warnings": (15, 120),
    "layers": (30, 300),
}


def freshness_deadline(
    value: models.Availability | models.WeatherHazard, now: datetime
) -> datetime | None:
    if isinstance(value, models.Availability) and (value.stale or value.partial):
        return None
    if isinstance(value, models.SummaryResponse):
        deadlines = [
            freshness_deadline(item, now) for item in (value.current, value.forecast, value.hazards)
        ]
        if any(deadline is None for deadline in deadlines):
            return None
        return min(deadline for deadline in deadlines if deadline is not None)

    sources: list[models.SourceMetadata]
    boundaries: list[datetime] = []
    match value:
        case models.CurrentResponse(observation=observation) if observation is not None:
            product = "current"
            if observation.observed_at > now:
                return None
            sources = [observation.source]
            boundaries.append(observation.observed_at + timedelta(seconds=POLICY[product][1]))
        case models.ForecastResponse(forecasts=forecasts):
            product = "forecast"
            sources = [item.source for item in forecasts]
        case models.HazardResponse(hazards=hazards):
            product = "hazards"
            sources = [hazard.source for hazard in hazards]
            boundaries.extend(hazard.ends_at for hazard in hazards if hazard.ends_at is not None)
            boundaries.extend(hazard.starts_at for hazard in hazards if hazard.starts_at > now)
        case models.WeatherHazard(source=source, ends_at=ends_at):
            product = "hazard"
            sources = [source]
            if value.starts_at > now:
                boundaries.append(value.starts_at)
            if ends_at is not None:
                boundaries.append(ends_at)
        case models.WarningResponse(features=features):
            product = "warnings"
            sources = [feature.properties.source for feature in features]
            boundaries.extend(
                feature.properties.starts_at
                for feature in features
                if feature.properties.starts_at > now
            )
            boundaries.extend(
                feature.properties.ends_at
                for feature in features
                if feature.properties.ends_at is not None
            )
        case models.LayerResponse(layers=layers):
            product = "layers"
            frames = [frame for layer in layers for frame in layer.frames]
            if any(frame.stale for frame in frames):
                return None
            sources = [frame.source for frame in frames]
            boundaries.extend(frame.expires_at for frame in frames if frame.expires_at is not None)
            boundaries.extend(
                frame.observed_at + timedelta(seconds=POLICY[product][1])
                for frame in frames
                if frame.observed_at is not None
            )
        case _:
            return None
    if not sources or any(source.retrieved_at > now for source in sources):
        return None
    boundaries.extend(
        source.retrieved_at + timedelta(seconds=POLICY[product][1]) for source in sources
    )
    return min(boundaries)


class RedisWeatherCache:
    def __init__(
        self,
        client: Redis,
        namespace: str,
        secret: str | None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.client = client
        self.namespace = namespace
        self.key = secret.encode() if secret else secrets.token_bytes(32)
        self.clock = clock

    def key_for(self, product: str, query: WeatherQuery | None, filters: tuple[object, ...]) -> str:
        bucket = int(self.clock().timestamp()) // 60
        point = None
        if query is not None:
            cell = (int((query.latitude + 90) * 10), int((query.longitude + 180) * 10))
            point = (cell, query.latitude, query.longitude, query.radius_km, query.at)
        data = json.dumps((self.namespace, product, bucket, point, filters), default=str).encode()
        fingerprint = hmac.new(self.key, data, hashlib.sha256).hexdigest()
        return f"stormwatch:weather:v1:{product}:{fingerprint}"

    def read_through[Result: models.Availability | models.WeatherHazard](
        self,
        product: str,
        query: WeatherQuery | None,
        filters: tuple[object, ...],
        model: type[Result],
        load: Callable[[], Result | None],
    ) -> Result | None:
        key = self.key_for(product, query, filters)
        try:
            cached = self.client.get(key)
        except RedisError:
            return load()
        if isinstance(cached, bytes | str):
            try:
                cached_value = cast(Result, model.model_validate_json(cached))
                now = self.clock()
                deadline = freshness_deadline(cached_value, now)
                if deadline is not None and deadline > now:
                    return cached_value
            except ValidationError:
                pass
        value = load()
        if value is None:
            return None
        now = self.clock()
        deadline = freshness_deadline(value, now)
        if deadline is not None:
            max_ttl = 30 if product == "summary" else POLICY[product][0]
            ttl = min(max_ttl, int((deadline - now).total_seconds()))
            if ttl >= 1:
                try:
                    self.client.set(key, value.model_dump_json(by_alias=True), ex=ttl)
                except RedisError:
                    pass
        return value

    def required[Result: models.Availability](
        self,
        product: str,
        query: WeatherQuery,
        filters: tuple[object, ...],
        model: type[Result],
        load: Callable[[], Result],
    ) -> Result:
        result = self.read_through(product, query, filters, model, load)
        assert result is not None
        return result


class CachedWeather:
    def __init__(self, upstream: WeatherService, cache: RedisWeatherCache) -> None:
        self.upstream = upstream
        self.cache = cache

    def current(self, query: WeatherQuery) -> models.CurrentResponse:
        return self.cache.required(
            "current", query, (), models.CurrentResponse, lambda: self.upstream.current(query)
        )

    def forecast(
        self, query: WeatherQuery, start: datetime | None, end: datetime | None
    ) -> models.ForecastResponse:
        return self.cache.required(
            "forecast",
            query,
            (start, end),
            models.ForecastResponse,
            lambda: self.upstream.forecast(query, start, end),
        )

    def summary(self, query: WeatherQuery) -> models.SummaryResponse:
        return self.cache.required(
            "summary", query, (), models.SummaryResponse, lambda: self.upstream.summary(query)
        )

    def hazards(self, query: WeatherQuery, types: list[models.HazardType]) -> models.HazardResponse:
        return self.cache.required(
            "hazards",
            query,
            tuple(sorted(set(types))),
            models.HazardResponse,
            lambda: self.upstream.hazards(query, types),
        )

    def hazard(self, hazard_id: str) -> models.WeatherHazard | None:
        return self.cache.read_through(
            "hazard",
            None,
            (hazard_id,),
            models.WeatherHazard,
            lambda: self.upstream.hazard(hazard_id),
        )

    def warnings(self, query: WeatherQuery) -> models.WarningResponse:
        return self.cache.required(
            "warnings", query, (), models.WarningResponse, lambda: self.upstream.warnings(query)
        )


class CachedLayers:
    def __init__(self, upstream: LayerCatalog, cache: RedisWeatherCache) -> None:
        self.upstream = upstream
        self.cache = cache

    def layers(self, query: WeatherQuery) -> models.LayerResponse:
        return self.cache.required(
            "layers", query, (), models.LayerResponse, lambda: self.upstream.layers(query)
        )
