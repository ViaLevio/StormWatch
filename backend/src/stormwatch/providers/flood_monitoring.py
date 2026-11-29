"""Fixed Copernicus GFM WMS adapter for dated flood observations."""

from datetime import UTC, date, datetime
from typing import Literal

import httpx

from stormwatch.geo.tiles import tile_bounds_mercator
from stormwatch.providers.base import ProviderResponseInvalid
from stormwatch.providers.http import fetch

WMS = "https://geoserver.gfm.eodc.eu/geoserver/gfm/wms"
MIN_DATE = date(2021, 11, 7)
MAX_ZOOM = 13
FloodLayer = Literal["extent", "footprint"]


async def flood_tile(
    client: httpx.AsyncClient, layer: FloodLayer, day: date, z: int, x: int, y: int
) -> bytes:
    now = datetime.now(UTC)
    if not MIN_DATE <= day <= now.date() or not 0 <= z <= MAX_ZOOM:
        raise ValueError("Unsupported flood observation date or zoom")
    bounds = tile_bounds_mercator(z, x, y)
    dataset = "observed_flood_extent"
    if layer == "footprint":
        dataset += "_footprint"
    body = await fetch(
        client,
        WMS,
        provider="Copernicus Global Flood Monitoring",
        params={
            "service": "WMS",
            "version": "1.3.0",
            "request": "GetMap",
            "layers": dataset,
            "styles": "",
            "format": "image/png",
            "transparent": "true",
            "crs": "EPSG:3857",
            "bbox": ",".join(f"{value:.6f}" for value in bounds),
            "width": "256",
            "height": "256",
            "time": day.isoformat(),
        },
        accept="image/png",
        timeout_seconds=10,
        max_bytes=1_048_576,
        now=now,
    )
    if body.content_type != "image/png" or not body.content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ProviderResponseInvalid("Flood service did not return a PNG")
    return body.content
