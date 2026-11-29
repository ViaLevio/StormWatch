import asyncio
from datetime import date

import httpx
import pytest

from stormwatch.providers.flood_monitoring import flood_tile


def test_flood_tile_uses_fixed_provider_and_requested_date():
    def upstream(request):
        assert request.url.host == "geoserver.gfm.eodc.eu"
        assert request.url.params["time"] == "2022-09-16"
        assert request.url.params["layers"] == "observed_flood_extent_footprint"
        assert request.url.params["crs"] == "EPSG:3857"
        assert len(request.url.params["bbox"].split(",")) == 4
        return httpx.Response(
            200, content=b"\x89PNG\r\n\x1a\nfixture", headers={"Content-Type": "image/png"}
        )

    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as client:
            assert await flood_tile(client, "footprint", date(2022, 9, 16), 9, 350, 200)
            with pytest.raises(ValueError, match="coordinates"):
                await flood_tile(client, "extent", date(2022, 9, 16), 9, 512, 200)

    asyncio.run(check())
