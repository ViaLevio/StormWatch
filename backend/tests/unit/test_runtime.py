import asyncio
import json
import logging
from datetime import UTC, datetime

import httpx
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from redis import Redis
from redis.exceptions import ConnectionError as RedisConnectionError

from stormwatch.config.settings import Settings
from stormwatch.domain.models import CurrentResponse
from stormwatch.main import create_app
from stormwatch.runtime.cache import RedisWeatherCache
from stormwatch.runtime.telemetry import RuntimeTelemetry
from stormwatch.services.weather import WeatherQuery


def test_cache_uses_origin_when_redis_is_unavailable(monkeypatch) -> None:
    def unavailable(_key: str) -> bytes:
        raise RedisConnectionError("test connection failed")

    client = Redis()
    monkeypatch.setattr(client, "get", unavailable)
    cache = RedisWeatherCache(client, "test", None, lambda: datetime.now(UTC))
    query = WeatherQuery(42.7, 23.3)
    expected = CurrentResponse(stale=False, partial=False, observation=None)
    assert cache.required("current", query, (), CurrentResponse, lambda: expected) is expected


def test_http_metrics_and_traces_use_route_templates_without_request_data(caplog) -> None:
    spans = InMemorySpanExporter()
    traces = TracerProvider()
    traces.add_span_processor(SimpleSpanProcessor(spans))
    metric_reader = InMemoryMetricReader()
    meters = MeterProvider(metric_readers=[metric_reader])
    telemetry = RuntimeTelemetry(traces.get_tracer("test"), meters.get_meter("test"))
    app = create_app(Settings(export_telemetry=False, redis_url=None), telemetry=telemetry)

    async def check() -> None:
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
            ) as client,
        ):
            result = await client.get(
                "/api/v1/weather/hazards/private-location-id",
                params={"latitude": "42.697700001"},
                headers={
                    "Authorization": "Bearer synthetic-private-token",
                    "traceparent": "00-11111111111111111111111111111111-2222222222222222-01",
                    "tracestate": "vendor=private-trace-metadata",
                },
            )
            assert result.status_code == 404
            assert result.headers["x-request-id"]

    try:
        with caplog.at_level(logging.INFO, logger="uvicorn.error.stormwatch"):
            asyncio.run(check())
        (span,) = spans.get_finished_spans()
        assert span.name == "GET /api/v1/weather/hazards/{id}"
        assert span.context is not None
        assert span.context.trace_id == int("1" * 32, 16)
        assert not span.context.trace_state
        event = next(
            json.loads(record.message)
            for record in caplog.records
            if record.message.startswith('{"event": "http.request"')
        )
        assert event["route"] == "/api/v1/weather/hazards/{id}"
        data = metric_reader.get_metrics_data()
        assert data is not None
        histogram = data.resource_metrics[0].scope_metrics[0].metrics[0]
        assert histogram.name == "http.server.request.duration"
        assert histogram.data.data_points[0].attributes["http.route"] == event["route"]
        for secret in ("42.697700001", "private-location-id", "synthetic-private-token"):
            assert secret not in caplog.text
            assert secret not in str(span.attributes)
            assert secret not in str(histogram.data)
    finally:
        traces.shutdown()
        meters.shutdown()
