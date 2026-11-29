"""Render a true-color Sentinel-2 crop near a selected point."""

import asyncio
import json
from datetime import datetime, timedelta
from math import cos, radians
from time import monotonic

import httpx

from stormwatch.domain.models import ContractModel
from stormwatch.providers.base import ProviderUnavailable

TOKEN = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
PROCESS = "https://sh.dataspace.copernicus.eu/api/v1/process"
STATISTICS = "https://sh.dataspace.copernicus.eu/api/v1/statistics"
PNG = b"\x89PNG\r\n\x1a\n"
EVALSCRIPT = """//VERSION=3
function setup() {
  return {input: ["B04", "B03", "B02", "dataMask"], output: {bands: 4}};
}
function evaluatePixel(s) {
  return [2.5*s.B04, 2.5*s.B03, 2.5*s.B02, s.dataMask];
}
"""


AREA_SCRIPT = """//VERSION=3
function setup() {
  return {
    input: ["SCL", "dataMask"], mosaicking: "TILE",
    output: [{id: "areas", bands: 3}, {id: "dataMask", bands: 1}]
  };
}
function preProcessScenes(collections) {
  collections.scenes.tiles = collections.scenes.tiles.filter(tile => {
    const time = new Date(tile.date).getTime();
    return time >= CAPTURE_START && time <= CAPTURE_END;
  });
  return collections;
}
function evaluatePixel(samples) {
  const s = samples.find(sample => sample.dataMask && sample.SCL !== 0 && sample.SCL !== 1);
  if (!s) return {areas: [0, 0, 0], dataMask: [0]};
  const cloud = [8, 9, 10].includes(s.SCL);
  const usable = [4, 5, 6, 11].includes(s.SCL);
  return {
    areas: [Number(cloud), Number(usable), Number(s.SCL === 11)],
    dataMask: [1]
  };
}
"""


class SatelliteAreaMetrics(ContractModel):
    cloud_cover_percent: float | None = None
    snow_cover_percent: float | None = None
    usable_coverage_percent: float = 0


def parse_area_metrics(raw: bytes) -> SatelliteAreaMetrics:
    try:
        payload = json.loads(raw)
        if payload["status"] != "OK":
            raise ValueError
        if payload["data"] == []:
            return SatelliteAreaMetrics()
        bands = payload["data"][0]["outputs"]["areas"]["bands"]
        cloud, usable, snow = (bands[f"B{i}"]["stats"] for i in range(3))
        sample_count, no_data_count = cloud["sampleCount"], cloud["noDataCount"]
        if not 0 <= no_data_count <= sample_count:
            raise ValueError
        if sample_count == no_data_count:
            return SatelliteAreaMetrics()
        if not (0 <= snow["mean"] <= usable["mean"] <= 1 and 0 <= cloud["mean"] <= 1):
            raise ValueError
        coverage = usable["mean"] * (sample_count - no_data_count) / sample_count
        return SatelliteAreaMetrics(
            cloud_cover_percent=round(100 * cloud["mean"], 1),
            snow_cover_percent=round(100 * snow["mean"] / usable["mean"], 1)
            if coverage >= 0.2
            else None,
            usable_coverage_percent=round(100 * coverage, 1),
        )
    except (ValueError, TypeError, KeyError, IndexError, RecursionError):
        raise ProviderUnavailable("Sentinel Hub returned invalid area metrics") from None


def detail_bounds(latitude: float, longitude: float) -> list[float]:
    half_lat = 2.56 / 111.2
    half_lon = half_lat / cos(radians(latitude))
    return [
        max(-180, longitude - half_lon),
        latitude - half_lat,
        min(180, longitude + half_lon),
        latitude + half_lat,
    ]


def capture_window(captured: datetime) -> dict[str, str]:
    # STAC sensing timestamps and Sentinel Hub tile times can differ by several minutes.
    delta = timedelta(minutes=10)
    return {"from": (captured - delta).isoformat(), "to": (captured + delta).isoformat()}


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
        image = await self._post(
            PROCESS,
            2 * 1024 * 1024,
            headers={
                "Authorization": f"Bearer {await self._access_token()}",
                "Accept": "image/png",
            },
            payload={
                "input": {
                    "bounds": {"bbox": detail_bounds(latitude, longitude)},
                    "data": [
                        {
                            "type": "sentinel-2-l2a",
                            "dataFilter": {"timeRange": capture_window(captured)},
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

    async def metrics(
        self, latitude: float, longitude: float, captured: datetime
    ) -> SatelliteAreaMetrics:
        bbox = detail_bounds(latitude, longitude)
        west, south, east, north = bbox
        midnight = captured.replace(hour=0, minute=0, second=0, microsecond=0)
        window = capture_window(captured)
        script = AREA_SCRIPT.replace(
            "CAPTURE_START", str(int(datetime.fromisoformat(window["from"]).timestamp() * 1000))
        ).replace("CAPTURE_END", str(int(datetime.fromisoformat(window["to"]).timestamp() * 1000)))
        raw = await self._post(
            STATISTICS,
            128 * 1024,
            headers={"Authorization": f"Bearer {await self._access_token()}"},
            payload={
                "input": {
                    "bounds": {"bbox": bbox},
                    "data": [
                        {
                            "type": "sentinel-2-l2a",
                            "processing": {"upsampling": "NEAREST", "downsampling": "NEAREST"},
                        }
                    ],
                },
                "aggregation": {
                    "timeRange": {
                        "from": midnight.isoformat(),
                        "to": (midnight + timedelta(days=1)).isoformat(),
                    },
                    "aggregationInterval": {"of": "P1D"},
                    "resx": (east - west) / 256,
                    "resy": (north - south) / 256,
                    "evalscript": script,
                },
            },
        )
        return parse_area_metrics(raw)
