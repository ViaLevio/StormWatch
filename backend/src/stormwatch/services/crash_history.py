"""Attach historical accident hotspots to planned routes.

Crash history is supplementary context. Missing, stale, or unreachable data leaves the trip
unchanged, which clients read as "unknown", never as "no hotspots".
"""

import asyncio
import logging
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from stormwatch.domain.models import CrashHistory, CrashHotspot, Position, SourceMetadata
from stormwatch.intelligence.crash_hotspots import DEFAULT_POLICY, HotspotPolicy, find_hotspots
from stormwatch.persistence.repositories import CrashRepository
from stormwatch.providers.mvr_crashes import ATTRIBUTION, LICENSE_ID, PRODUCT, PROVIDER, SOURCE_URL
from stormwatch.providers.valhalla import TripResult

logger = logging.getLogger(__name__)

# The ingestion job runs daily. Three days without a snapshot means the job is failing.
DEFAULT_MAX_AGE = timedelta(hours=72)


class CrashHistoryService:
    def __init__(
        self,
        engine: Engine,
        policy: HotspotPolicy = DEFAULT_POLICY,
        *,
        max_age: timedelta = DEFAULT_MAX_AGE,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.engine = engine
        self.policy = policy
        self.max_age = max_age
        self.clock = clock

    async def enrich(self, result: TripResult) -> TripResult:
        if not result.routes:
            return result
        try:
            history = await run_in_threadpool(self._history)
            if history is None:
                return result
            found = await asyncio.gather(
                *(
                    run_in_threadpool(self._hotspots, route.geometry.coordinates, history)
                    for route in result.routes
                )
            )
        except SQLAlchemyError as error:
            logger.warning("Crash history unavailable (%s)", type(error).__name__)
            return result
        routes = [
            route.model_copy(update={"crash_hotspots": spots})
            for route, spots in zip(result.routes, found, strict=True)
        ]
        return result.model_copy(update={"routes": routes, "crash_history": history})

    def _history(self) -> CrashHistory | None:
        with Session(self.engine) as session:
            retrieved_at = CrashRepository(session).latest_retrieval()
        now = self.clock()
        if retrieved_at is None or now - retrieved_at > self.max_age:
            return None
        return CrashHistory(
            period_start=now - timedelta(days=self.policy.window_days),
            period_end=retrieved_at,
            corridor_meters=self.policy.corridor_meters,
            cell_meters=self.policy.cell_meters,
            minimum_accidents=self.policy.minimum_accidents,
            source=SourceMetadata(
                provider=PROVIDER,
                product=PRODUCT,
                retrieved_at=retrieved_at,
                attribution=ATTRIBUTION,
                source_url=SOURCE_URL,
                license_id=LICENSE_ID,
            ),
        )

    def _hotspots(self, line: Sequence[Position], history: CrashHistory) -> list[CrashHotspot]:
        with Session(self.engine) as session:
            points = CrashRepository(session).near_line(
                line, within_meters=self.policy.corridor_meters, since=history.period_start
            )
        return [
            CrashHotspot(
                position=(spot.longitude, spot.latitude),
                accidents=spot.accidents,
                fatalities=spot.fatalities,
                injuries=spot.injuries,
                latest_at=spot.latest_at,
            )
            for spot in find_hotspots(points, self.policy)
        ]
