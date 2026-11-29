import asyncio
import json
from datetime import UTC, datetime, timedelta

import httpx

from stormwatch.domain.models import (
    OfficialWarning,
    Polygon,
    SourceMetadata,
    WarningFeature,
    WarningResponse,
)
from stormwatch.providers.meteoalarm import MeteoAlarmWarnings
from stormwatch.providers.valhalla import TripRequest, Valhalla

ORIGIN = {"latitude": 42.6977, "longitude": 23.3219}
DESTINATION = {"latitude": 42.1354, "longitude": 24.7453}


def test_live_candidates_assess_severe_warning_only_at_passage():
    async def check():
        now = datetime.now(UTC)
        bounds = Polygon(
            type="Polygon",
            coordinates=[
                [(23.96, 42.23), (24.28, 42.23), (24.28, 42.47), (23.96, 42.47), (23.96, 42.23)]
            ],
        )
        warning = OfficialWarning(
            id="warning",
            type="HEAVY_RAIN",
            origin="OFFICIAL",
            status="ACTIVE",
            severity="HIGH",
            geometry=bounds,
            issued_at=now,
            starts_at=now - timedelta(minutes=1),
            ends_at=now + timedelta(hours=2),
            source=SourceMetadata(
                provider="fixture", product="warnings", attribution="Fixture", retrieved_at=now
            ),
            provider_warning_id="warning",
            issuer="Fixture",
            authority_severity="Severe",
        )

        class Warnings(MeteoAlarmWarnings):
            async def route_warnings(self):
                return WarningResponse(
                    type="FeatureCollection",
                    stale=False,
                    partial=False,
                    features=[WarningFeature(type="Feature", geometry=bounds, properties=warning)],
                )

        def upstream(request):
            data = json.loads(request.content)
            assert data["alternates"] == 2
            assert data["locations"] == [
                {"lat": 42.6977, "lon": 23.3219},
                {"lat": 42.1354, "lon": 24.7453},
            ]
            return httpx.Response(
                200,
                json={
                    "routes": [
                        {
                            "distance": 145000,
                            "duration": 6000,
                            "geometry": {
                                "type": "LineString",
                                "coordinates": [
                                    [23.3219, 42.6977],
                                    [24.12, 42.34],
                                    [24.7453, 42.1354],
                                ],
                            },
                        },
                        {
                            "distance": 165000,
                            "duration": 7200,
                            "geometry": {
                                "type": "LineString",
                                "coordinates": [
                                    [23.3219, 42.6977],
                                    [23.63, 42.27],
                                    [24.0, 42.07],
                                    [24.44, 42.02],
                                    [24.7453, 42.1354],
                                ],
                            },
                        },
                    ]
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as client:
            provider = Valhalla(client, "https://routes.example", Warnings(client))
            request = TripRequest.model_validate({"origin": ORIGIN, "destination": DESTINATION})
            result = await provider.plan(request)
            assert [route.weather for route in result.routes] == ["severe", "no-severe-found"]
            assert result.suggested_index == 1
            result = await provider.plan(
                request.model_copy(
                    update={
                        "departure_at": now + timedelta(hours=3),
                    }
                )
            )
            assert [route.weather for route in result.routes] == ["no-severe-found"] * 2
            assert result.suggested_index is None

    asyncio.run(check())
