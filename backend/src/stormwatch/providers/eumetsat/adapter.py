"""EUMETView satellite frames behind the shared SatelliteProvider protocol.

Frames are timestamp-specific WMS renderings reprojected by the provider into EPSG:3857.
Browsers receive a server-side tile bridge template; the bridge calls `tile`.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx

from stormwatch.domain.models import Bounds, SourceMetadata, WeatherLayerFrame
from stormwatch.geo.tiles import intersection, mercator_extent, tile_bounds, tile_bounds_mercator
from stormwatch.normalization.times import utc_window
from stormwatch.providers.base import (
    ProviderCoverageUnavailable,
    ProviderLicenseRestricted,
    SatelliteProduct,
    TimeWindow,
)
from stormwatch.providers.eumetsat.client import (
    WMS_URL,
    capabilities,
    get_map,
    get_map_params,
    parse_capabilities,
)
from stormwatch.providers.eumetsat.products import (
    PRODUCTS,
    EumetsatProduct,
    LayerCatalog,
    frame_id,
    parse_frame_id,
)
from stormwatch.providers.http import check_timeout

TILE_TOKENS = ("{frame}", "{z}", "{x}", "{y}")


class EumetsatSatelliteProvider:
    """Redistribution, caching and transformation terms for EUMETView imagery are unconfirmed,
    so composition must confirm deployment terms explicitly."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        deployment_terms_confirmed: bool = False,
        tile_url_template: str | None = None,
        max_zoom: int = 8,
        catalog_ttl: timedelta = timedelta(minutes=1),
        timeout_seconds: float = 15,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if tile_url_template is not None and not all(
            token in tile_url_template for token in TILE_TOKENS
        ):
            raise ValueError("tile_url_template needs {frame}, {z}, {x} and {y}")
        if max_zoom < 0:
            raise ValueError("max_zoom must not be negative")
        self._client = client
        self._terms_confirmed = deployment_terms_confirmed
        self._tile_template = tile_url_template
        self._max_zoom = max_zoom
        self._catalog_ttl = catalog_ttl
        self._timeout = check_timeout(timeout_seconds)
        self._clock = clock
        self._catalog: tuple[datetime, dict[str, LayerCatalog]] | None = None

    @property
    def max_zoom(self) -> int:
        return self._max_zoom

    async def products(self) -> list[SatelliteProduct]:
        return [
            SatelliteProduct(id=product.id, title=product.title) for product in PRODUCTS.values()
        ]

    async def frames(
        self, product_id: str, region: Bounds, window: TimeWindow
    ) -> list[WeatherLayerFrame]:
        product = supported(product_id)
        window = utc_window(window)
        extent = mercator_extent(region)
        if extent is None:
            raise ProviderCoverageUnavailable("The region is outside the Web Mercator map extent")
        now, catalog = await self._layer(product)
        bbox = intersection(extent, catalog.coverage)
        if bbox is None:
            raise ProviderCoverageUnavailable("The satellite product does not cover the region")
        return [self._frame(product, at, bbox, now) for at in catalog.frame_times(window)]

    async def authorized_frame(self, product_id: str, frame_id: str) -> WeatherLayerFrame:
        product = supported(product_id)
        at = frame_time(product, frame_id)
        now, catalog = await self._layer(product)
        if not catalog.advertises(at):
            raise ProviderCoverageUnavailable("The satellite frame is not advertised")
        bbox = mercator_extent(catalog.coverage)
        if bbox is None:
            raise ProviderCoverageUnavailable("The satellite product has no Web Mercator extent")
        return self._frame(product, at, bbox, now)

    async def tile(self, product_id: str, frame_id: str, z: int, x: int, y: int) -> bytes:
        """Fetch one 256 px PNG tile for the server-side tile bridge."""
        product = supported(product_id)
        at = frame_time(product, frame_id)
        if z > self._max_zoom:
            raise ProviderCoverageUnavailable("The tile zoom exceeds the supported maximum")
        bounds = tile_bounds(z, x, y)
        now, catalog = await self._layer(product)
        if intersection(bounds, catalog.coverage) is None:
            raise ProviderCoverageUnavailable("The satellite product does not cover the tile")
        if not catalog.advertises(at):
            raise ProviderCoverageUnavailable("The satellite frame is not advertised")
        params = get_map_params(product.id, at, tile_bounds_mercator(z, x, y))
        return await get_map(self._client, params, timeout_seconds=self._timeout, now=now)

    async def _layer(self, product: EumetsatProduct) -> tuple[datetime, LayerCatalog]:
        if not self._terms_confirmed:
            raise ProviderLicenseRestricted("EUMETSAT deployment terms are not confirmed")
        now = self._clock()
        if self._catalog is None or now - self._catalog[0] >= self._catalog_ttl:
            raw = await capabilities(self._client, timeout_seconds=self._timeout, now=now)
            self._catalog = (now, parse_capabilities(raw, PRODUCTS))
        retrieved_at, catalogs = self._catalog
        catalog = catalogs.get(product.id)
        if catalog is None:
            raise ProviderCoverageUnavailable("EUMETSAT no longer advertises the product")
        return retrieved_at, catalog

    def _frame(
        self, product: EumetsatProduct, at: datetime, bbox: Bounds, retrieved_at: datetime
    ) -> WeatherLayerFrame:
        identity = frame_id(product, at)
        template = (
            None
            if self._tile_template is None
            else self._tile_template.replace("{frame}", identity)
        )
        return WeatherLayerFrame(
            id=identity,
            format="RASTER",
            crs="EPSG:3857",
            bbox=bbox,
            tile_url_template=template,
            endpoint=None if template else wms_endpoint(product, at),
            observed_at=at,
            stale=self._clock() - at > product.stale_after,
            source=SourceMetadata(
                provider="EUMETSAT",
                product=product.title,
                retrieved_at=retrieved_at,
                observed_at=at,
                attribution=product.attribution,
                source_url=product.source_url,
            ),
        )


def supported(product_id: str) -> EumetsatProduct:
    product = PRODUCTS.get(product_id)
    if product is None:
        raise ProviderCoverageUnavailable("The satellite product is not supported")
    return product


def frame_time(product: EumetsatProduct, value: str) -> datetime:
    try:
        return parse_frame_id(product, value)
    except ValueError:
        raise ProviderCoverageUnavailable("The satellite frame is not recognized") from None


def wms_endpoint(product: EumetsatProduct, at: datetime) -> str:
    """A credential-free GetMap template using MapLibre's `{bbox-epsg-3857}` token."""
    params = get_map_params(product.id, at, (0, 0, 0, 0))
    params.pop("bbox")
    return f"{WMS_URL}?{urlencode(params)}&bbox={{bbox-epsg-3857}}"
