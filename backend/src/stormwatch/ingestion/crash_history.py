"""Load the Ministry of the Interior accident history into PostGIS.

Run `python -m stormwatch.ingestion.crash_history` with STORMWATCH_DATABASE_URL set and the
migrations applied. Each run downloads the full dataset and replaces the stored snapshot. A daily
run is enough for trip context; the portal refreshes the file hourly.
"""

import asyncio
import logging
import sys
from datetime import UTC, datetime
from uuid import UUID

import httpx
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from stormwatch.persistence.database import make_engine
from stormwatch.persistence.repositories import CrashRepository
from stormwatch.providers.mvr_crashes import (
    PRODUCT,
    PROVIDER,
    CrashDownload,
    MvrCrashSource,
    ParseResult,
    parse_crashes,
)
from stormwatch.runtime.ingestion import (
    Feed,
    IngestionRunner,
    PostgresIngestionLock,
    PostgresRunReporter,
    RunContext,
    RunOutcome,
)

logger = logging.getLogger(__name__)

FEED = Feed(PROVIDER, PRODUCT)
# A truncated or damaged download must not wipe a good snapshot.
MINIMUM_REPLACEABLE_ROWS = 1_000
MINIMUM_SNAPSHOT_RATIO = 0.5


class SnapshotRejected(RuntimeError):
    pass


def store_snapshot(
    session: Session, run_id: UUID, result: ParseResult, retrieved_at: datetime
) -> int:
    """Replace the stored history. The caller owns the transaction. Returns rows deleted."""
    repository = CrashRepository(session)
    existing = repository.count()
    if existing >= MINIMUM_REPLACEABLE_ROWS and len(result.records) < (
        existing * MINIMUM_SNAPSHOT_RATIO
    ):
        raise SnapshotRejected("New snapshot is much smaller than the stored one")
    return repository.replace_snapshot(run_id, result.records, retrieved_at)


async def download_snapshot() -> CrashDownload:
    async with httpx.AsyncClient() as client:
        return await MvrCrashSource(client).download()


def execute(engine: Engine, context: RunContext) -> None:
    download = asyncio.run(download_snapshot())
    result = parse_crashes(download.content, now=datetime.now(UTC))
    summary = result.summary
    logger.info(
        "Parsed crash snapshot: rows=%d accepted=%d missing_coordinates=%d outside_bulgaria=%d "
        "invalid=%d future=%d duplicates=%d",
        summary.rows,
        summary.accepted,
        summary.missing_coordinates,
        summary.outside_bulgaria,
        summary.invalid,
        summary.future,
        summary.duplicates,
    )
    with Session(engine) as session, session.begin():
        deleted = store_snapshot(session, context.run_id, result, download.retrieved_at)
    logger.info("Stored %d crash records and removed %d stale records", summary.accepted, deleted)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    engine = make_engine()
    try:
        runner = IngestionRunner(PostgresIngestionLock(engine), PostgresRunReporter(engine))
        run = runner.run_once(FEED, datetime.now(UTC), lambda context: execute(engine, context))
    finally:
        engine.dispose()
    if run.outcome is RunOutcome.BUSY:
        logger.info("Another crash history run is active; nothing to do")
        return 0
    return 0 if run.outcome is RunOutcome.SUCCEEDED else 1


if __name__ == "__main__":
    sys.exit(main())
