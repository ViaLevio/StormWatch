from datetime import UTC, datetime, timedelta
from typing import cast

from fastapi import APIRouter, Request

from stormwatch.api.errors import ApiError
from stormwatch.providers.base import ProviderError
from stormwatch.providers.valhalla import TripRequest, TripResult, Valhalla
from stormwatch.services.crash_history import CrashHistoryService

router = APIRouter(prefix="/routes", tags=["routes"])


@router.post("/plan")
async def plan_trip(trip: TripRequest, request: Request) -> TripResult:
    service = cast(Valhalla | None, request.app.state.trip_router)
    if trip.origin == trip.destination:
        raise ApiError(422, "VALIDATION_ERROR", "Choose different trip points")
    now = datetime.now(UTC)
    if trip.departure_at and not now - timedelta(minutes=1) <= trip.departure_at <= now + timedelta(
        hours=24
    ):
        raise ApiError(422, "VALIDATION_ERROR", "Choose a departure within the next 24 hours")
    if service is None:
        raise ApiError(503, "ROUTING_DISABLED", "Route provider is not configured")
    try:
        result = await service.plan(trip)
    except ProviderError:
        raise ApiError(503, "ROUTING_UNAVAILABLE", "Route provider is unavailable") from None
    history = cast(CrashHistoryService | None, getattr(request.app.state, "crash_history", None))
    return await history.enrich(result) if history is not None else result
