import asyncio
import json
from datetime import UTC, datetime

import httpx

from stormwatch.providers.sentinel_detail import SentinelDetail


def test_detail_requests_a_new_crop_and_reuses_oauth_token():
    calls = []

    def upstream(request):
        calls.append(request.url.host)
        if request.url.host == "identity.dataspace.copernicus.eu":
            return httpx.Response(200, json={"access_token": "fixture", "expires_in": 600})
        params = json.loads(request.content)
        assert request.headers["Authorization"] == "Bearer fixture"
        assert params["output"]["width"] == 512
        west, south, east, north = params["input"]["bounds"]["bbox"]
        assert west < 23.3219 < east and south < 42.6977 < north
        assert params["input"]["data"][0]["dataFilter"]["timeRange"]["from"].startswith(
            "2026-11-28T09:21"
        )
        return httpx.Response(200, content=b"\x89PNG\r\n\x1a\nfixture")

    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as client:
            provider = SentinelDetail(client, "test-client", "test-secret")
            for _ in range(2):
                assert await provider.crop(
                    42.6977, 23.3219, datetime(2026, 11, 28, 9, 23, tzinfo=UTC)
                )
        assert calls.count("identity.dataspace.copernicus.eu") == 1
        assert calls.count("sh.dataspace.copernicus.eu") == 2

    asyncio.run(check())
