import asyncio
from datetime import UTC, datetime

import httpx

from stormwatch.domain.models import WeatherLayerFrame
from stormwatch.providers.base import ProviderUnavailable
from stormwatch.providers.eumetsat.adapter import EumetsatSatelliteProvider
from stormwatch.providers.radar.adapter import RainViewerRadarProvider
from stormwatch.services.live_layers import GEOCOLOUR, LiveImageryLayers
from stormwatch.services.weather import WeatherQuery


def test_satellite_frames_remain_available_when_radar_fails():
    class Radar(RainViewerRadarProvider):
        async def radar_frames(self, region, window):
            raise ProviderUnavailable("fixture outage")

    class Satellite(EumetsatSatelliteProvider):
        async def frames(self, product_id, region, window):
            assert product_id == GEOCOLOUR
            assert region == (20, 40, 26, 44)
            return [
                WeatherLayerFrame(
                    id="fixture",
                    format="RASTER",
                    crs="EPSG:3857",
                    bbox=region,
                    observed_at=window.end,
                    stale=False,
                    tile_url_template="/tiles/{z}/{x}/{y}.png",
                    source={
                        "provider": "EUMETSAT",
                        "product": "GeoColour",
                        "retrievedAt": window.end,
                        "attribution": "EUMETSAT / NASA",
                    },
                )
            ]

    async def check():
        async with httpx.AsyncClient() as client:
            provider = LiveImageryLayers(Radar(client), Satellite(client))
            result = await provider.layers(WeatherQuery(42, 23, at=datetime.now(UTC)))
            assert result.partial and result.unavailable_sources == ["RainViewer"]
            assert result.layers[0].type == "SATELLITE"

    asyncio.run(check())
