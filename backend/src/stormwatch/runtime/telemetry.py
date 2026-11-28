"""HTTP telemetry with route templates and provider freshness metrics."""

import json
import logging
from collections.abc import Awaitable, Callable, Iterable
from datetime import UTC, datetime
from time import perf_counter

from fastapi import Request, Response
from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.metrics import CallbackOptions, Meter, Observation
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import SpanKind, StatusCode, Tracer
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from stormwatch.api.errors import ApiError, error_response
from stormwatch.persistence.repositories import IngestionRunRepository

logger = logging.getLogger("uvicorn.error.stormwatch")
METHODS = frozenset({"GET", "POST", "PUT", "DELETE", "HEAD", "OPTIONS", "PATCH"})
propagator = TraceContextTextMapPropagator()


class RuntimeTelemetry:
    def __init__(self, tracer: Tracer, meter: Meter) -> None:
        self.tracer = tracer
        self.meter = meter
        self.http_duration = meter.create_histogram(
            "http.server.request.duration", unit="s", description="API request duration"
        )

    def observe_provider_freshness(self, engine: Engine) -> None:
        def provider_age(_options: CallbackOptions) -> Iterable[Observation]:
            try:
                with Session(engine) as session:
                    products = IngestionRunRepository(session).status_by_product()
                now = datetime.now(UTC)
                return [
                    Observation(
                        max(0.0, (now - last_success).total_seconds()),
                        {"stormwatch.provider": run.provider, "stormwatch.product": run.product},
                    )
                    for run, last_success in products
                    if last_success is not None
                ]
            except SQLAlchemyError:
                logger.warning("Provider freshness metrics are unavailable")
                return []

        self.meter.create_observable_gauge(
            "stormwatch.provider.last_success.age",
            callbacks=[provider_age],
            unit="s",
            description="Age of the latest successful ingestion run",
        )

    async def instrument(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        started = perf_counter()
        method = request.method if request.method in METHODS else "_OTHER"
        context = propagator.extract({"traceparent": request.headers.get("traceparent", "")})
        with self.tracer.start_as_current_span(
            method,
            context=context,
            kind=SpanKind.SERVER,
            record_exception=False,
            set_status_on_exception=False,
        ) as span:
            try:
                response = await call_next(request)
            except Exception as error:
                logger.error("Unhandled API error (%s)", type(error).__name__)
                response = error_response(
                    request, ApiError(500, "INTERNAL_ERROR", "Internal server error")
                )
            # Included routers can have a prefix absent from the original route object.
            effective = request.scope.get("fastapi", {}).get("effective_route_context")
            route = getattr(effective, "path_format", None) or getattr(
                request.scope.get("route"), "path_format", None
            )
            duration = perf_counter() - started
            attributes: dict[str, str | int] = {
                "http.request.method": method,
                "http.response.status_code": response.status_code,
            }
            if route is not None:
                attributes["http.route"] = route
                span.update_name(f"{method} {route}")
            span.set_attributes(attributes)
            if response.status_code >= 500:
                span.set_status(StatusCode.ERROR)
            self.http_duration.record(duration, attributes)
            logger.info(
                "%s",
                json.dumps(
                    {
                        "event": "http.request",
                        "requestId": request.state.request_id,
                        "method": method,
                        "route": route,
                        "status": response.status_code,
                        "durationMs": round(duration * 1000, 2),
                    }
                ),
            )
            return response


class TelemetryRuntime:
    def __init__(self, *, export: bool) -> None:
        self.tracer_provider: TracerProvider | None = None
        self.meter_provider: MeterProvider | None = None
        if export:
            resource = Resource.create({"service.name": "stormwatch-backend"})
            self.tracer_provider = TracerProvider(resource=resource)
            self.tracer_provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
            self.meter_provider = MeterProvider(
                resource=resource,
                metric_readers=[PeriodicExportingMetricReader(OTLPMetricExporter())],
            )
        tracer_provider = self.tracer_provider or trace.get_tracer_provider()
        meter_provider = self.meter_provider or metrics.get_meter_provider()
        self.telemetry = RuntimeTelemetry(
            tracer_provider.get_tracer("stormwatch"), meter_provider.get_meter("stormwatch")
        )

    def shutdown(self) -> None:
        if self.tracer_provider is not None:
            self.tracer_provider.shutdown()
        if self.meter_provider is not None:
            self.meter_provider.shutdown()
