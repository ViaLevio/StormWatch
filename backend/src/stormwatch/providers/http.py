"""Bounded HTTP retrieval and failure classification shared by provider clients."""

import asyncio
from collections.abc import Mapping
from contextlib import aclosing
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from math import ceil, isfinite

import httpx

from stormwatch.providers.base import (
    ProviderAuthenticationError,
    ProviderRateLimited,
    ProviderResponseInvalid,
    ProviderUnavailable,
)


class ProviderThrottled(ProviderRateLimited):
    def __init__(self, provider: str, retry_after_seconds: int | None) -> None:
        super().__init__(f"{provider} rate limit reached")
        self.retry_after_seconds = retry_after_seconds


@dataclass(frozen=True)
class Body:
    content: bytes
    content_type: str


def check_timeout(timeout_seconds: float) -> float:
    if not isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be finite and positive")
    return timeout_seconds


async def fetch(
    client: httpx.AsyncClient,
    url: str,
    *,
    provider: str,
    params: Mapping[str, str],
    accept: str,
    timeout_seconds: float,
    max_bytes: int,
    now: datetime,
    method: str = "GET",
    json_body: object | None = None,
) -> Body:
    # Build the request independently of the client's default parameters, headers, and cookies.
    request = httpx.Request(
        method,
        url,
        params=dict(params),
        json=json_body,
        headers={"Accept": accept, "Accept-Encoding": "identity"},
        extensions={"timeout": httpx.Timeout(timeout_seconds).as_dict()},
    )
    try:
        async with (
            asyncio.timeout(timeout_seconds),
            aclosing(
                await client.send(request, stream=True, auth=None, follow_redirects=False)
            ) as response,
        ):
            check_status(response, provider, now)
            if response.headers.get("Content-Encoding", "identity").strip().lower() != "identity":
                raise ProviderResponseInvalid(f"{provider} returned unsupported content encoding")
            raw = bytearray()
            async for chunk in response.aiter_bytes(chunk_size=64 * 1024):
                if len(raw) + len(chunk) > max_bytes:
                    raise ProviderResponseInvalid(f"{provider} exceeded the response limit")
                raw.extend(chunk)
            content_type = response.headers.get("Content-Type", "")
    except httpx.DecodingError:
        raise ProviderResponseInvalid(f"{provider} returned an unreadable response body") from None
    except (httpx.RequestError, TimeoutError):
        raise ProviderUnavailable(f"Could not reach {provider}") from None
    return Body(bytes(raw), content_type.split(";", 1)[0].strip().lower())


def check_status(response: httpx.Response, provider: str, now: datetime) -> None:
    if response.is_success:
        return
    status = response.status_code
    if status == 429:
        raise ProviderThrottled(provider, retry_after(response.headers.get("Retry-After"), now))
    if status in {401, 403}:
        raise ProviderAuthenticationError(f"{provider} denied access")
    if status >= 500:
        raise ProviderUnavailable(f"{provider} is unavailable")
    raise ProviderResponseInvalid(f"{provider} rejected the request")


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
