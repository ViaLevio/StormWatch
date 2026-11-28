import asyncio
from datetime import UTC, datetime

import httpx

from stormwatch.providers.sentinel_scenes import SentinelScenes

NOW = datetime(2026, 11, 28, 16, tzinfo=UTC)
ASSET = "https://datahub.creodias.eu/odata/v1/Assets(844c7ed1-ec3f-4db9-adaf-7a5a099e5eed)/$value"


def scene(scene_id, date, cloud, thumbnail=ASSET):
    return {
        "id": scene_id,
        "collection": "sentinel-2-l2a",
        "properties": {"datetime": date, "eo:cloud_cover": cloud},
        "assets": {"thumbnail": {"href": thumbnail}},
    }


def test_catalogue_uses_coarse_area_and_selects_latest_and_clearest():
    def catalogue(request):
        assert request.url.host == "stac.dataspace.copernicus.eu"
        assert request.url.params["bbox"] == "23.2,42.6,23.4,42.8"
        assert request.url.params["collections"] == "sentinel-2-l2a"
        assert "+assets.thumbnail" in request.url.params["fields"]
        return httpx.Response(
            200,
            json={
                "features": [
                    scene("clear", "2026-11-20T09:22:21Z", 5.21),
                    scene(
                        "latest", "2026-11-28T09:23:31Z", 99.99, "https://example.org/unsafe.jpg"
                    ),
                    scene("unknown", "2026-11-23T09:22:19Z", None),
                ]
            },
        )

    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(catalogue)) as client:
            result = await SentinelScenes(client).lookup(42.6977, 23.3219, NOW)
        assert result.latest.id == "latest"
        assert result.latest.thumbnail_url is None
        assert result.clearest.id == "clear"
        assert result.clearest.scene_cloud_cover == 5.21
        assert result.clearest.thumbnail_url == ASSET

    asyncio.run(check())


def test_satellite_route_distinguishes_no_scenes_and_catalogue_failure():
    from stormwatch.main import create_app

    def catalogue(request):
        if request.url.params["bbox"] == "23.2,42.6,23.4,42.8":
            return httpx.Response(200, json={"features": []})
        return httpx.Response(429)

    async def check():
        app = create_app()
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=httpx.MockTransport(catalogue)) as provider_client,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client,
        ):
            app.state.sentinel_scenes = SentinelScenes(provider_client)
            endpoint = "/api/v1/weather/satellite-scenes"
            empty = await client.get(endpoint, params={"latitude": 42.6977, "longitude": 23.3219})
            assert empty.status_code == 200 and empty.json() == {"latest": None, "clearest": None}
            unavailable = await client.get(endpoint, params={"latitude": 42.14, "longitude": 24.75})
            assert unavailable.status_code == 503
            assert unavailable.json()["code"] == "SATELLITE_UNAVAILABLE"

    asyncio.run(check())
