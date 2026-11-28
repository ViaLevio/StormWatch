import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from redis import Redis

from stormwatch.domain.models import CurrentResponse, Observation, SourceMetadata
from stormwatch.runtime.cache import RedisWeatherCache
from stormwatch.services.weather import WeatherQuery

TIME = datetime(2026, 11, 28, 12, tzinfo=UTC)


def test_weather_cache_isolation_and_freshness_on_redis() -> None:
    url = os.environ.get("STORMWATCH_TEST_REDIS_URL")
    if not url:
        pytest.skip("STORMWATCH_TEST_REDIS_URL is required for Redis integration tests")

    now = TIME
    location = WeatherQuery(42.6977, 23.3219, 25)
    nearby_point = WeatherQuery(42.6978, 23.3219, 25)
    source = SourceMetadata(
        provider="fixture",
        product="current",
        attribution="synthetic",
        retrieved_at=TIME - timedelta(seconds=595),
    )
    payload = CurrentResponse(
        stale=False,
        partial=False,
        observation=Observation(observed_at=source.retrieved_at, temperature_c=7, source=source),
    )
    calls = 0

    def load() -> CurrentResponse:
        nonlocal calls
        calls += 1
        return payload

    with Redis.from_url(url, socket_timeout=2) as redis:
        cache = RedisWeatherCache(redis, uuid4().hex, None, lambda: now)
        key = cache.key_for("current", location, ())
        other_key = cache.key_for("current", nearby_point, ())
        assert key != other_key
        assert "42.6977" not in key and "23.3219" not in key
        try:
            assert cache.required("current", location, (), CurrentResponse, load) == payload
            assert 1 <= redis.ttl(key) <= 5
            assert cache.required("current", location, (), CurrentResponse, load) == payload
            assert calls == 1
            assert cache.required("current", nearby_point, (), CurrentResponse, load) == payload
            assert calls == 2
            # Keep the entry in Redis to show that a stale cache hit is explicitly rejected.
            redis.persist(key)
            now += timedelta(seconds=6)
            assert cache.required("current", location, (), CurrentResponse, load) == payload
            assert calls == 3
            redis.delete(key)
            payload = payload.model_copy(update={"partial": True})
            cache.required("current", location, (), CurrentResponse, load)
            assert redis.get(key) is None
        finally:
            redis.delete(key, other_key)
