"""Render a true-color Sentinel-2 crop near a selected point."""

import asyncio
from datetime import datetime, timedelta
from math import cos, radians
from time import monotonic

import httpx

from stormwatch.providers.base import ProviderUnavailable

TOKEN = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
PROCESS = "https://sh.dataspace.copernicus.eu/api/v1/process"
PNG = b"\x89PNG\r\n\x1a\n"
EVALSCRIPT = """//VERSION=3
function setup() {
  return {input: ["B04", "B03", "B02", "dataMask"], output: {bands: 4}};
}
function evaluatePixel(s) {
  return [2.5*s.B04, 2.5*s.B03, 2.5*s.B02, s.dataMask];
}
"""


class SentinelDetail:
    def __init__(self, client: httpx.AsyncClient, client_id: str, secret: str) -> None:
        self.client = client
        self.client_id = client_id
        self.secret = secret
        self.lock = asyncio.Lock()
        self.token: str | None = None
        self.expires = 0.0

    async def _post(
        self,
        url: str,
        limit: int,
        *,
        data: dict[str, str] | None = None,
        payload: dict[str, object] | None = None,
        headers: dict[str, str] | None = None,
    ) -> bytes:
        try:
            async with (
                asyncio.timeout(12),
                self.client.stream(
                    "POST", url, data=data, json=payload, headers=headers, follow_redirects=False
                ) as response,
            ):
                response.raise_for_status()
                body = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=64 * 1024):
                    body.extend(chunk)
                    if len(body) > limit:
                        raise ProviderUnavailable("Sentinel Hub response exceeded its size limit")
                return bytes(body)
        except (httpx.HTTPError, TimeoutError) as exc:
            if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 401:
                self.expires = 0
            raise ProviderUnavailable("Sentinel Hub request failed") from None

    async def _access_token(self) -> str:
        import json

        async with self.lock:
            if self.token is not None and monotonic() < self.expires:
                return self.token
            raw = await self._post(
                TOKEN,
                16_384,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self.client_id,
                    "client_secret": self.secret,
                },
            )
            try:
                token = json.loads(raw)
                value, seconds = token["access_token"], int(token["expires_in"])
                if not isinstance(value, str) or not value or seconds <= 0:
                    raise ValueError
            except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
                raise ProviderUnavailable("Sentinel Hub returned invalid credentials") from None
            self.expires = monotonic() + min(86_400, max(0, seconds - 30))
            self.token = value
            return value

    async def crop(self, latitude: float, longitude: float, captured: datetime) -> bytes:
        # A 512-pixel image of roughly 5 km keeps sampling close to native RGB resolution.
        half_lat = 2.56 / 111.2
        half_lon = half_lat / cos(radians(latitude))
        delta = timedelta(minutes=2)
        image = await self._post(
            PROCESS,
            2 * 1024 * 1024,
            headers={
                "Authorization": f"Bearer {await self._access_token()}",
                "Accept": "image/png",
            },
            payload={
                "input": {
                    "bounds": {
                        "bbox": [
                            max(-180, longitude - half_lon),
                            latitude - half_lat,
                            min(180, longitude + half_lon),
                            latitude + half_lat,
                        ]
                    },
                    "data": [
                        {
                            "type": "sentinel-2-l2a",
                            "dataFilter": {
                                "timeRange": {
                                    "from": (captured - delta).isoformat(),
                                    "to": (captured + delta).isoformat(),
                                }
                            },
                        }
                    ],
                },
                "output": {
                    "width": 512,
                    "height": 512,
                    "responses": [{"identifier": "default", "format": {"type": "image/png"}}],
                },
                "evalscript": EVALSCRIPT,
            },
        )
        if not image.startswith(PNG):
            raise ProviderUnavailable("Sentinel Hub did not return a PNG")
        return image
