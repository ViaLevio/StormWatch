"""Run an adapter task submitted by a scheduler, with one active run per feed."""

import hashlib
import json
import logging
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from sqlalchemy import Engine, create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from stormwatch.domain.models import utc
from stormwatch.persistence.repositories import IngestionRunRepository

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Feed:
    provider: str
    product: str


@dataclass(frozen=True)
class RunContext:
    run_id: UUID
    scheduled_at: datetime


class RunOutcome(StrEnum):
    BUSY = "BUSY"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class ScheduledRun:
    outcome: RunOutcome
    run_id: UUID | None


class IngestionLock(Protocol):
    def acquire(self, feed: Feed) -> AbstractContextManager[bool]: ...


class RunReporter(Protocol):
    def start(self, feed: Feed) -> UUID: ...

    def finish(self, run_id: UUID, *, succeeded: bool) -> None: ...


class PostgresIngestionLock:
    def __init__(self, engine: Engine) -> None:
        # Long-lived advisory locks must not occupy the reporter's pooled connections.
        self.engine = create_engine(engine.url, poolclass=NullPool, hide_parameters=True)

    @contextmanager
    def acquire(self, feed: Feed) -> Iterator[bool]:
        identity = json.dumps(("stormwatch:ingestion:v1", feed.provider, feed.product)).encode()
        number = int.from_bytes(hashlib.sha256(identity).digest()[:8], signed=True)
        with self.engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            try:
                acquired = bool(connection.scalar(select(func.pg_try_advisory_lock(number))))
            except BaseException:
                connection.invalidate()
                raise
            try:
                yield acquired
            finally:
                if acquired:
                    try:
                        unlocked = connection.scalar(select(func.pg_advisory_unlock(number)))
                        if not unlocked:
                            raise RuntimeError("Ingestion lock was lost")
                    except BaseException:
                        # Never return a connection that might still hold the session lock.
                        connection.invalidate()
                        raise


class PostgresRunReporter:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def start(self, feed: Feed) -> UUID:
        with Session(self.engine) as session, session.begin():
            return IngestionRunRepository(session).start(feed.provider, feed.product)

    def finish(self, run_id: UUID, *, succeeded: bool) -> None:
        with Session(self.engine) as session, session.begin():
            if not IngestionRunRepository(session).finish(
                run_id, "SUCCEEDED" if succeeded else "FAILED", None if succeeded else "JOB_FAILED"
            ):
                raise RuntimeError("Ingestion run is no longer active")


class IngestionRunner:
    def __init__(self, lock: IngestionLock, reporter: RunReporter) -> None:
        self.lock = lock
        self.reporter = reporter

    def run_once(
        self, feed: Feed, scheduled_at: datetime, execute: Callable[[RunContext], None]
    ) -> ScheduledRun:
        if scheduled_at.utcoffset() is None:
            raise ValueError("scheduled_at must include an offset")
        with self.lock.acquire(feed) as acquired:
            if not acquired:
                return ScheduledRun(RunOutcome.BUSY, None)
            run_id = self.reporter.start(feed)
            try:
                execute(RunContext(run_id, utc(scheduled_at)))
            except Exception as error:
                logger.warning("Ingestion run %s failed (%s)", run_id, type(error).__name__)
                self.reporter.finish(run_id, succeeded=False)
                return ScheduledRun(RunOutcome.FAILED, run_id)
            self.reporter.finish(run_id, succeeded=True)
            return ScheduledRun(RunOutcome.SUCCEEDED, run_id)
