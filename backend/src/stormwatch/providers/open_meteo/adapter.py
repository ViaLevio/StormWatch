"""Async non-commercial Open-Meteo forecast adapter for server-side composition."""

import asyncio
from collections.abc import Callable
from contextlib import aclosing
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from math import ceil, isfinite

import httpx

from stormwatch.domain.models import Forecast, Point, Position
from stormwatch.providers.base import (
    ProviderAuthenticationError,
    ProviderRateLimited,
    ProviderResponseInvalid,
    ProviderUnavailable,
    TimeWindow,
)
from stormwatch.providers.open_meteo.normalizer import HOUR, MAX_HOURS, normalize_forecast

ENDPOINT = "https://api.open-meteo.com/v1/forecast"
MAX_RESPONSE_BYTES = 512 * 1024
METRIC_PARAMS = {
    "hourly": "temperature_2m,precipitation,wind_speed_10m,visibility",
    "temperature_unit": "celsius",
    "precipitation_unit": "mm",
    "wind_speed_unit": "kmh",
    "timezone": "GMT",
    "timeformat": "iso8601",
}


class OpenMeteoRateLimited(ProviderRateLimited):
    def __init__(self, retry_after_seconds: int | None) -> None:
        super().__init__("Open-Meteo rate limit reached")
        self.retry_after_seconds = retry_after_seconds


class OpenMeteoForecastProvider:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        timeout_seconds: float = 8,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if not isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be finite and positive")
        self._client = client
        self._timeout = timeout_seconds
        self._clock = clock

    async def forecast(self, point: Position, window: TimeWindow) -> list[Forecast]:
        longitude, latitude = Point(type="Point", coordinates=point).coordinates
        hourly = hourly_window(window)
        if hourly is None:
            return []
        params = {
            **METRIC_PARAMS,
            "latitude": str(latitude),
            "longitude": str(longitude),
            "start_hour": hourly.start.strftime("%Y-%m-%dT%H:%M"),
            "end_hour": hourly.end.strftime("%Y-%m-%dT%H:%M"),
        }
        # Build the request independently of the client's default parameters, headers, and cookies.
        request = httpx.Request(
            "GET",
            ENDPOINT,
            params=params,
            headers={"Accept": "application/json", "Accept-Encoding": "identity"},
            extensions={"timeout": httpx.Timeout(self._timeout).as_dict()},
        )
        try:
            async with (
                asyncio.timeout(self._timeout),
                aclosing(
                    await self._client.send(request, stream=True, auth=None, follow_redirects=False)
                ) as response,
            ):
                self._check_status(response)
                if (
                    response.headers.get("Content-Encoding", "identity").strip().lower()
                    != "identity"
                ):
                    raise ProviderResponseInvalid(
                        "Open-Meteo returned unsupported content encoding"
                    )
                raw = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=64 * 1024):
                    if len(raw) + len(chunk) > MAX_RESPONSE_BYTES:
                        raise ProviderResponseInvalid(
                            "Open-Meteo forecast exceeded the response limit"
                        )
                    raw.extend(chunk)
        except httpx.DecodingError:
            raise ProviderResponseInvalid(
                "Open-Meteo returned an unreadable response body"
            ) from None
        except (httpx.RequestError, TimeoutError):
            raise ProviderUnavailable("Could not reach Open-Meteo") from None

        return normalize_forecast(raw, hourly, self._clock())

    def _check_status(self, response: httpx.Response) -> None:
        if response.is_success:
            return
        status = response.status_code
        if status == 429:
            raise OpenMeteoRateLimited(
                retry_after(response.headers.get("Retry-After"), self._clock())
            )
        if status in {401, 403}:
            raise ProviderAuthenticationError("Open-Meteo denied access")
        if status >= 500:
            raise ProviderUnavailable("Open-Meteo forecast service is unavailable")
        raise ProviderResponseInvalid("Open-Meteo rejected the forecast request")


def hourly_window(window: TimeWindow) -> TimeWindow | None:
    if window.start.utcoffset() is None or window.end.utcoffset() is None:
        raise ValueError("Forecast window timestamps must include an explicit offset")
    start = window.start.astimezone(UTC)
    end = window.end.astimezone(UTC)
    if end < start:
        raise ValueError("Forecast window end must be on or after its start")
    first = start.replace(minute=0, second=0, microsecond=0)
    last = end.replace(minute=0, second=0, microsecond=0)
    if first < start:
        if first >= last:
            return None
        first += HOUR
    if (last - first) // HOUR + 1 > MAX_HOURS:
        raise ValueError("Forecast window exceeds 384 hourly slots")
    return TimeWindow(first, last)


def retry_after(value: str | None, now: datetime) -> int | None:
    if not value:
        return None
    value = value.strip()
    try:
        if value.isascii() and value.isdecimal():
            return int(value)
        deadline = parsedate_to_datetime(value)
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=UTC)
        return max(0, ceil((deadline - now).total_seconds()))
    except (TypeError, ValueError, OverflowError):
        return None
