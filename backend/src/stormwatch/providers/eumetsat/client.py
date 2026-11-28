"""EUMETView WMS 1.3.0 capability discovery and map tile retrieval."""

from collections.abc import Iterable
from datetime import UTC, datetime
from xml.etree.ElementTree import Element, ParseError, fromstring

import httpx

from stormwatch.geo.tiles import MercatorBounds
from stormwatch.providers.base import ProviderResponseInvalid
from stormwatch.providers.eumetsat.products import LayerCatalog, parse_time_dimension
from stormwatch.providers.http import fetch

PROVIDER = "EUMETSAT"
WMS_URL = "https://view.eumetsat.int/geoserver/wms"
MAX_CAPABILITIES_BYTES = 4 * 1024 * 1024
MAX_TILE_BYTES = 2 * 1024 * 1024
TILE_SIZE = 256
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
WMS = "{http://www.opengis.net/wms}"
EDGES = ("westBoundLongitude", "southBoundLatitude", "eastBoundLongitude", "northBoundLatitude")


async def capabilities(
    client: httpx.AsyncClient, *, timeout_seconds: float, now: datetime
) -> bytes:
    body = await fetch(
        client,
        WMS_URL,
        provider=PROVIDER,
        params={"service": "WMS", "version": "1.3.0", "request": "GetCapabilities"},
        accept="text/xml, application/xml",
        timeout_seconds=timeout_seconds,
        max_bytes=MAX_CAPABILITIES_BYTES,
        now=now,
    )
    return body.content


def parse_capabilities(raw: bytes, product_ids: Iterable[str]) -> dict[str, LayerCatalog]:
    """Return catalogs for the supported products the service advertises."""
    # Capabilities need no document type declarations; refusing them blocks entity expansion.
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise ProviderResponseInvalid("EUMETSAT capabilities contained a document type")
    try:
        root = fromstring(raw)
    except ParseError:
        raise ProviderResponseInvalid("EUMETSAT returned unreadable capabilities") from None
    if root.tag != f"{WMS}WMS_Capabilities":
        raise ProviderResponseInvalid("EUMETSAT returned an unexpected capabilities document")
    wanted = set(product_ids)
    catalogs = {}
    for layer in root.iter(f"{WMS}Layer"):
        name = layer.findtext(f"{WMS}Name")
        if name in wanted:
            try:
                catalogs[name] = layer_catalog(layer)
            except (ValueError, TypeError):
                raise ProviderResponseInvalid(
                    "EUMETSAT advertised an unreadable layer extent or time dimension"
                ) from None
    return catalogs


def layer_catalog(layer: Element) -> LayerCatalog:
    box = layer.find(f"{WMS}EX_GeographicBoundingBox")
    if box is None:
        raise ValueError("Layer has no geographic bounds")
    west, south, east, north = (float(box.findtext(f"{WMS}{edge}", "nan")) for edge in EDGES)
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("Layer bounds are invalid")
    dimension = next(
        (
            node
            for node in layer.findall(f"{WMS}Dimension")
            if node.get("name", "").lower() == "time"
        ),
        None,
    )
    if dimension is None or dimension.get("units") != "ISO8601":
        raise ValueError("Layer has no ISO-8601 time dimension")
    return LayerCatalog(
        (west, south, east, north), tuple(parse_time_dimension(dimension.text or ""))
    )


def get_map_params(layer: str, at: datetime, bbox: MercatorBounds) -> dict[str, str]:
    return {
        "service": "WMS",
        "version": "1.3.0",
        "request": "GetMap",
        "layers": layer,
        "styles": "",
        "time": at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "crs": "EPSG:3857",
        "bbox": ",".join(f"{value:.3f}" for value in bbox),
        "width": str(TILE_SIZE),
        "height": str(TILE_SIZE),
        "format": "image/png",
        "transparent": "true",
    }


async def get_map(
    client: httpx.AsyncClient,
    params: dict[str, str],
    *,
    timeout_seconds: float,
    now: datetime,
) -> bytes:
    body = await fetch(
        client,
        WMS_URL,
        provider=PROVIDER,
        params=params,
        accept="image/png",
        timeout_seconds=timeout_seconds,
        max_bytes=MAX_TILE_BYTES,
        now=now,
    )
    # WMS reports many request errors as an XML exception with HTTP 200.
    if body.content_type != "image/png" or not body.content.startswith(PNG_SIGNATURE):
        raise ProviderResponseInvalid("EUMETSAT did not return PNG imagery")
    return body.content
