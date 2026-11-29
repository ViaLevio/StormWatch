import asyncio
from datetime import UTC, datetime

import httpx

from stormwatch.config.settings import Settings
from stormwatch.domain.models import CrashHistory, CrashHotspot, SourceMetadata
from stormwatch.main import create_app
from stormwatch.providers.valhalla import Line, RouteResult, TripRequest, TripResult

AT = datetime(2026, 11, 29, 12, tzinfo=UTC)
TRIP = {
    "origin": {"latitude": 42.6977, "longitude": 23.3219},
    "destination": {"latitude": 42.1354, "longitude": 24.7453},
}


def planned() -> TripResult:
    return TripResult(
        routes=[
            RouteResult(
                distance=145_000,
                duration=6_000,
                geometry=Line(
                    type="LineString", coordinates=[(23.3219, 42.6977), (24.7453, 42.1354)]
                ),
                arrival_at=AT,
                weather="no-severe-found",
            )
        ]
    )


class StubTrips:
    async def plan(self, trip: TripRequest) -> TripResult:
        return planned()


class StubHistory:
    async def enrich(self, result: TripResult) -> TripResult:
        history = CrashHistory(
            period_start=datetime(2024, 11, 29, tzinfo=UTC),
            period_end=AT,
            corridor_meters=250,
            cell_meters=500,
            minimum_accidents=5,
            source=SourceMetadata(
                provider="bg-mvr",
                product="road-crashes",
                attribution="Ministry of the Interior of Bulgaria",
                retrieved_at=AT,
                license_id="CC0-1.0",
            ),
        )
        hotspot = CrashHotspot(
            position=(23.3335, 42.7053), accidents=12, fatalities=1, injuries=7, latest_at=AT
        )
        route = result.routes[0].model_copy(update={"crash_hotspots": [hotspot]})
        return result.model_copy(update={"routes": [route], "crash_history": history})


def post(history: object | None, *, router: object | None = StubTrips()) -> httpx.Response:
    async def call() -> httpx.Response:
        app = create_app(Settings())
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client,
        ):
            app.state.trip_router = router
            app.state.crash_history = history
            return await client.post("/api/v1/routes/plan", json=TRIP)

    return asyncio.run(call())


def test_trip_response_carries_crash_hotspots_with_their_source() -> None:
    response = post(StubHistory())
    assert response.status_code == 200
    payload = response.json()
    (route,) = payload["routes"]
    assert route["crashHotspots"] == [
        {
            "position": [23.3335, 42.7053],
            "accidents": 12,
            "fatalities": 1,
            "injuries": 7,
            "latestAt": "2026-11-29T12:00:00Z",
        }
    ]
    history = payload["crashHistory"]
    assert (history["corridorMeters"], history["cellMeters"]) == (250, 500)
    assert history["minimumAccidents"] == 5
    assert history["source"]["licenseId"] == "CC0-1.0"
    assert route["weather"] == "no-severe-found"


def test_without_crash_history_the_fields_are_null_not_empty() -> None:
    response = post(None)
    assert response.status_code == 200
    payload = response.json()
    assert payload["crashHistory"] is None
    assert payload["routes"][0]["crashHotspots"] is None


def test_routing_errors_are_unchanged_by_crash_history() -> None:
    response = post(StubHistory(), router=None)
    assert response.status_code == 503
    assert response.json()["code"] == "ROUTING_DISABLED"
