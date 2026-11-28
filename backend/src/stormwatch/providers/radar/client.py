"""Retrieve the RainViewer public Weather Maps catalog."""

from datetime import datetime

import httpx

from stormwatch.providers.base import ProviderResponseInvalid
from stormwatch.providers.http import fetch

PROVIDER = "RainViewer"
CATALOG_URL = "https://api.rainviewer.com/public/weather-maps.json"
MAX_CATALOG_BYTES = 256 * 1024


async def weather_maps(
    client: httpx.AsyncClient, *, timeout_seconds: float, now: datetime
) -> bytes:
    body = await fetch(
        client,
        CATALOG_URL,
        provider=PROVIDER,
        params={},
        accept="application/json",
        timeout_seconds=timeout_seconds,
        max_bytes=MAX_CATALOG_BYTES,
        now=now,
    )
    if body.content_type not in {"application/json", ""}:
        raise ProviderResponseInvalid("RainViewer returned an unexpected catalog type")
    return body.content
