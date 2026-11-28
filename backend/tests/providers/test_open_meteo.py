import asyncio
import gzip
import json
import os
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from stormwatch.providers.base import (
    ForecastProvider,
    ProviderAuthenticationError,
    ProviderCoverageUnavailable,
    ProviderResponseInvalid,
    ProviderUnavailable,
    TimeWindow,
)
from stormwatch.providers.open_meteo.adapter import OpenMeteoForecastProvider, OpenMeteoRateLimited

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/providers/open-meteo-hourly.json"
SOFIA = (23.3219, 42.6977)
NOW = datetime(2026, 11, 28, 8, 1, tzinfo=UTC)
WINDOW = TimeWindow(
    datetime(2026, 11, 28, 11, 30, tzinfo=timezone(timedelta(hours=2))),
    datetime(2026, 11, 28, 13, 30, tzinfo=timezone(timedelta(hours=2))),
)


def payload() -> dict:
    return json.loads(FIXTURE.read_text())


def run_forecast(transport, window=WINDOW, point=SOFIA):
    async def forecast():
        async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
            provider: ForecastProvider = OpenMeteoForecastProvider(client, clock=lambda: NOW)
            return await provider.forecast(point, window)

    return asyncio.run(forecast())


def test_maps_open_meteo_hourly_forecast_to_v1_contract() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.host == "api.open-meteo.com"
        assert request.url.path == "/v1/forecast"
        assert dict(request.url.params) == {
            "latitude": "42.6977",
            "longitude": "23.3219",
            "hourly": "temperature_2m,precipitation,wind_speed_10m,visibility",
            "temperature_unit": "celsius",
            "precipitation_unit": "mm",
            "wind_speed_unit": "kmh",
            "timezone": "GMT",
            "timeformat": "iso8601",
            "start_hour": "2026-11-28T10:00",
            "end_hour": "2026-11-28T11:00",
        }
        return httpx.Response(200, json=payload())

    first, second = run_forecast(respond)
    assert first.valid_at == datetime(2026, 11, 28, 10, tzinfo=UTC)
    assert second.valid_at == datetime(2026, 11, 28, 11, tzinfo=UTC)
    assert (
        first.temperature_c,
        first.precipitation_mm_per_hour,
        first.wind_speed_km_per_hour,
        first.visibility_m,
    ) == (5.3, 1.4, 7.9, 850)
    assert second.temperature_c is None and second.visibility_m is None
    assert second.precipitation_mm_per_hour is None and second.wind_speed_km_per_hour == 8.4
    for forecast in (first, second):
        source = forecast.source
        assert source.provider == "Open-Meteo"
        assert source.retrieved_at == NOW
        assert source.license_id == "CC-BY-4.0"
        assert source.observed_at is None and source.model_run_at is None and source.model is None
        assert source.source_url == "https://open-meteo.com/en/docs"


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, ProviderAuthenticationError),
        (403, ProviderAuthenticationError),
        (400, ProviderResponseInvalid),
        (503, ProviderUnavailable),
        (302, ProviderResponseInvalid),
    ],
)
def test_classifies_http_failures_without_payload_or_location(status, error) -> None:
    with pytest.raises(error) as failure:
        run_forecast(lambda _: httpx.Response(status, json={"reason": "private query information"}))
    assert "private query information" not in str(failure.value)


@pytest.mark.parametrize(
    ("header", "seconds"),
    [("12", 12), ("Sat, 28 Nov 2026 08:02:00 GMT", 60), ("invalid", None), (None, None)],
)
def test_exposes_retry_after_without_retrying(header, seconds) -> None:
    count = 0

    def respond(_request: httpx.Request) -> httpx.Response:
        nonlocal count
        count += 1
        return httpx.Response(429, headers={"Retry-After": header} if header else {})

    with pytest.raises(OpenMeteoRateLimited) as failure:
        run_forecast(respond)
    assert count == 1
    assert failure.value.retry_after_seconds == seconds


@pytest.mark.parametrize("failure", [httpx.ReadTimeout, httpx.ConnectError])
def test_classifies_transport_failure(failure) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        raise failure("details must not leak", request=request)

    with pytest.raises(ProviderUnavailable) as error:
        run_forecast(respond)
    assert "details must not leak" not in str(error.value)


@pytest.mark.parametrize(
    "corrupt",
    [
        lambda response: response["hourly_units"].update(precipitation="inch"),
        lambda response: response.update(utc_offset_seconds=7200),
        lambda response: response["hourly"]["visibility"].pop(),
        lambda response: response["hourly"]["time"].__setitem__(1, "2026-11-28T09:00"),
        lambda response: response["hourly"]["time"].__setitem__(1, "2026-11-28T10:30"),
        lambda response: response["hourly"]["precipitation"].__setitem__(1, -1),
        lambda response: response["hourly"]["wind_speed_10m"].__setitem__(1, "7.9"),
    ],
)
def test_rejects_untrustworthy_hourly_data(corrupt) -> None:
    response = payload()
    corrupt(response)
    with pytest.raises(ProviderResponseInvalid):
        run_forecast(lambda _: httpx.Response(200, json=response))


def test_distinguishes_missing_coverage_from_bad_json() -> None:
    with pytest.raises(ProviderResponseInvalid):
        run_forecast(lambda _: httpx.Response(200, content=b"{truncated"))
    for no_rows in (True, False):
        response = payload()
        for name, values in response["hourly"].items():
            if no_rows:
                response["hourly"][name] = []
            elif name != "time":
                response["hourly"][name] = [None] * len(values)
        with pytest.raises(ProviderCoverageUnavailable):
            run_forecast(lambda _: httpx.Response(200, json=response))


def test_refuses_oversized_body() -> None:
    with pytest.raises(ProviderResponseInvalid):
        run_forecast(lambda _: httpx.Response(200, content=b" " * (512 * 1024 + 1)))


def test_rejects_invalid_inputs_without_contacting_provider() -> None:
    def unexpected(_request: httpx.Request) -> httpx.Response:
        pytest.fail("The request must be checked before calling Open-Meteo")

    bad_windows = [
        TimeWindow(NOW.replace(tzinfo=None), NOW),
        TimeWindow(NOW, NOW - timedelta(hours=1)),
        TimeWindow(NOW, NOW + timedelta(days=17)),
    ]
    for window in bad_windows:
        with pytest.raises(ValueError):
            run_forecast(unexpected, window)
    with pytest.raises(ValueError):
        run_forecast(unexpected, point=(181, 43))
    assert run_forecast(unexpected, TimeWindow(NOW, NOW + timedelta(minutes=10))) == []


@pytest.mark.skipif(
    os.environ.get("STORMWATCH_TEST_OPEN_METEO_LIVE") != "1",
    reason="Explicit opt-in for a single non-commercial Sofia forecast query",
)
def test_open_meteo_live_sofia() -> None:
    async def smoke() -> None:
        at = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        async with httpx.AsyncClient() as client:
            provider = OpenMeteoForecastProvider(client)
            forecasts = await provider.forecast(SOFIA, TimeWindow(at, at + timedelta(hours=2)))
        assert [forecast.valid_at for forecast in forecasts] == [
            at,
            at + timedelta(hours=1),
            at + timedelta(hours=2),
        ]
        assert any(forecast.temperature_c is not None for forecast in forecasts)

    asyncio.run(smoke())


def test_total_timeout_bounds_a_slow_response() -> None:
    async def respond(_request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(1)
        return httpx.Response(200, json=payload())

    async def forecast() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            provider = OpenMeteoForecastProvider(client, timeout_seconds=0.01, clock=lambda: NOW)
            with pytest.raises(ProviderUnavailable):
                await provider.forecast(SOFIA, WINDOW)

    asyncio.run(forecast())


def test_ignores_shared_client_credentials_and_requests_identity_encoding() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert "authorization" not in request.headers
        assert "cookie" not in request.headers
        assert "apikey" not in request.url.params
        assert request.headers["accept-encoding"] == "identity"
        return httpx.Response(200, json=payload())

    async def forecast() -> None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(respond),
            auth=("test-user", "test-password"),
            headers={"cookie": "synthetic=yes"},
            params={"apikey": "synthetic-key"},
        ) as client:
            provider = OpenMeteoForecastProvider(client, clock=lambda: NOW)
            assert await provider.forecast(SOFIA, WINDOW)

    asyncio.run(forecast())


def test_rejects_encoded_response_before_normalizing() -> None:
    body = gzip.compress(FIXTURE.read_bytes())
    with pytest.raises(ProviderResponseInvalid, match="encoding"):
        run_forecast(
            lambda _: httpx.Response(200, headers={"content-encoding": "gzip"}, content=body)
        )


def test_preserves_usable_hours_when_provider_returns_partial_window() -> None:
    response = payload()
    for field, values in response["hourly"].items():
        response["hourly"][field] = values[2:]
    forecasts = run_forecast(lambda _: httpx.Response(200, json=response))
    assert [forecast.valid_at.hour for forecast in forecasts] == [11]
