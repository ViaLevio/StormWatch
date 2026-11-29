"""Database operations. The caller owns the session and transaction boundary."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from geoalchemy2 import Geography, Geometry
from sqlalchemy import ColumnElement, Text, cast, delete, func, literal, or_, select, update
from sqlalchemy.dialects.postgresql import ARRAY, insert
from sqlalchemy.engine import ScalarResult
from sqlalchemy.orm import Session, aliased

from stormwatch.domain import models as domain
from stormwatch.domain.crashes import CrashPoint, CrashRecord
from stormwatch.persistence import models as records

WGS84 = Geometry(geometry_type=None, spatial_index=False)


def point_geography(position: domain.Position) -> ColumnElement[Any]:
    point = domain.Point(type="Point", coordinates=position)
    return cast(func.ST_SetSRID(func.ST_MakePoint(*point.coordinates), 4326), Geography())


def shape_geography(shape: domain.Geometry) -> ColumnElement[Any]:
    return cast(func.ST_GeomFromGeoJSON(shape.model_dump_json()), Geography())


def chunk_wkt(line: Sequence[domain.Position], vertices: int) -> list[str]:
    """Split a route into overlapping LINESTRING chunks so that no gap opens between them."""
    chunks = []
    for start in range(0, len(line) - 1, vertices - 1):
        part = line[start : start + vertices]
        chunks.append("LINESTRING(" + ",".join(f"{lon:.6f} {lat:.6f}" for lon, lat in part) + ")")
    return chunks


def aware(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise ValueError("Timestamps must include a UTC offset")
    return domain.utc(value)


@dataclass(frozen=True)
class StoredLocation:
    device_id: UUID
    position: domain.Position
    radius_km: float
    consented_at: datetime
    updated_at: datetime


class DeviceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def register(
        self, platform: Literal["IOS", "ANDROID"], installation_key_hash: str
    ) -> records.Device:
        device = records.Device(platform=platform, installation_key_hash=installation_key_hash)
        self.session.add(device)
        self.session.flush()
        return device

    def by_installation_key(self, key_hash: str) -> records.Device | None:
        return self.session.scalar(
            select(records.Device).where(records.Device.installation_key_hash == key_hash)
        )

    def set_push_token(self, device_id: UUID, token: str | None) -> bool:
        result = self.session.scalar(
            update(records.Device)
            .where(records.Device.id == device_id)
            .values(push_token=token)
            .returning(records.Device.id)
        )
        return result is not None

    def delete(self, device_id: UUID) -> None:
        self.session.execute(delete(records.Device).where(records.Device.id == device_id))


class LocationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def put(
        self, device_id: UUID, position: domain.Position, radius_km: float, consented_at: datetime
    ) -> None:
        if not 1 <= radius_km <= 100:
            raise ValueError("radius_km must be between 1 and 100")
        stmt = insert(records.MonitoringLocation).values(
            device_id=device_id,
            position=point_geography(position),
            radius_km=radius_km,
            consented_at=aware(consented_at),
        )
        self.session.execute(
            stmt.on_conflict_do_update(
                index_elements=[records.MonitoringLocation.device_id],
                set_=dict(
                    position=stmt.excluded.position,
                    radius_km=stmt.excluded.radius_km,
                    updated_at=func.now(),
                ),
            )
        )

    def get(self, device_id: UUID) -> StoredLocation | None:
        location = records.MonitoringLocation
        geom = cast(location.position, WGS84)
        row = self.session.execute(
            select(
                location.device_id,
                func.ST_X(geom),
                func.ST_Y(geom),
                location.radius_km,
                location.consented_at,
                location.updated_at,
            ).where(location.device_id == device_id)
        ).one_or_none()
        if row is None:
            return None
        return StoredLocation(row[0], (row[1], row[2]), row[3], row[4], row[5])

    def delete(self, device_id: UUID) -> None:
        self.session.execute(
            delete(records.MonitoringLocation).where(
                records.MonitoringLocation.device_id == device_id
            )
        )


class AlertPreferenceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, device_id: UUID) -> records.AlertPreference | None:
        record = records.AlertPreference
        return self.session.scalar(select(record).where(record.device_id == device_id))

    def put(self, device_id: UUID, enabled: bool, hazard_types: list[domain.HazardType]) -> None:
        stmt = insert(records.AlertPreference).values(
            device_id=device_id, enabled=enabled, hazard_types=list(dict.fromkeys(hazard_types))
        )
        self.session.execute(
            stmt.on_conflict_do_update(
                index_elements=[records.AlertPreference.device_id],
                set_=dict(
                    enabled=stmt.excluded.enabled,
                    hazard_types=stmt.excluded.hazard_types,
                    updated_at=func.now(),
                ),
            ).returning(records.AlertPreference),
            execution_options={"populate_existing": True},
        ).scalar_one()


def weather_values(item: domain.WeatherHazard) -> dict[str, Any]:
    return {
        "id": item.id,
        "provider": item.source.provider,
        "product": item.source.product,
        "area": shape_geography(item.geometry),
        "starts_at": aware(item.starts_at),
        "ends_at": aware(item.ends_at) if item.ends_at is not None else None,
        "retrieved_at": aware(item.source.retrieved_at),
        "payload": item.model_dump(mode="json", by_alias=True),
    }


class HazardRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def put(self, provider_item_id: str, item: domain.WeatherHazard) -> bool:
        record = records.HazardRecord
        stmt = insert(record).values(**weather_values(item), provider_item_id=provider_item_id)
        accepted = self.session.scalar(
            stmt.on_conflict_do_update(
                constraint="uq_weather_hazards_source_item",
                set_={
                    name: stmt.excluded[name]
                    for name in ("area", "starts_at", "ends_at", "retrieved_at", "payload")
                },
                where=(record.id == stmt.excluded.id)
                & (record.retrieved_at <= stmt.excluded.retrieved_at),
            ).returning(record.id)
        )
        return accepted is not None

    def get(self, hazard_id: str) -> domain.WeatherHazard | None:
        record = records.HazardRecord
        payload = self.session.scalar(select(record.payload).where(record.id == hazard_id))
        return domain.WeatherHazard.model_validate(payload) if payload is not None else None

    def covering(
        self, position: domain.Position, *, at: datetime | None = None, limit: int = 100
    ) -> list[domain.WeatherHazard]:
        return self._search(
            func.ST_Intersects(records.HazardRecord.area, point_geography(position)), at, limit
        )

    def nearby(
        self,
        position: domain.Position,
        radius_km: float,
        *,
        at: datetime | None = None,
        limit: int = 100,
    ) -> list[domain.WeatherHazard]:
        if not 1 <= radius_km <= 100:
            raise ValueError("radius_km must be between 1 and 100")
        return self._search(
            func.ST_DWithin(records.HazardRecord.area, point_geography(position), radius_km * 1000),
            at,
            limit,
        )

    def in_bounds(
        self, bounds: domain.Bounds, *, at: datetime | None = None, limit: int = 100
    ) -> list[domain.WeatherHazard]:
        west, south, east, north = bounds
        domain.Point(type="Point", coordinates=(west, south))
        domain.Point(type="Point", coordinates=(east, north))
        if south >= north or west == east:
            raise ValueError("Bounds must have nonzero width and ordered latitudes")
        area = cast(records.HazardRecord.area, WGS84)
        predicate: ColumnElement[bool]
        if west < east:
            predicate = func.ST_Intersects(
                area, func.ST_MakeEnvelope(west, south, east, north, 4326)
            )
        else:
            predicate = or_(
                func.ST_Intersects(area, func.ST_MakeEnvelope(west, south, 180, north, 4326)),
                func.ST_Intersects(area, func.ST_MakeEnvelope(-180, south, east, north, 4326)),
            )
        return self._search(predicate, at, limit)

    def _search(
        self, predicate: ColumnElement[bool], at: datetime | None, limit: int
    ) -> list[domain.WeatherHazard]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        record = records.HazardRecord
        stmt = select(record.payload).where(predicate)
        if at is not None:
            timestamp = aware(at)
            stmt = stmt.where(
                record.starts_at <= timestamp,
                or_(record.ends_at.is_(None), record.ends_at >= timestamp),
            )
        payloads: ScalarResult[dict[str, Any]] = self.session.scalars(
            stmt.order_by(record.starts_at.desc(), record.id).limit(limit)
        )
        return [domain.WeatherHazard.model_validate(payload) for payload in payloads]


class OfficialWarningRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def put(self, item: domain.OfficialWarning) -> bool:
        record = records.OfficialWarningRecord
        stmt = insert(record).values(
            **weather_values(item), provider_warning_id=item.provider_warning_id
        )
        accepted = self.session.scalar(
            stmt.on_conflict_do_update(
                constraint="uq_official_warnings_source_item",
                set_={
                    name: stmt.excluded[name]
                    for name in ("area", "starts_at", "ends_at", "retrieved_at", "payload")
                },
                where=(record.id == stmt.excluded.id)
                & (record.retrieved_at <= stmt.excluded.retrieved_at),
            ).returning(record.id)
        )
        return accepted is not None

    def get(self, warning_id: str) -> domain.OfficialWarning | None:
        record = records.OfficialWarningRecord
        payload = self.session.scalar(select(record.payload).where(record.id == warning_id))
        return domain.OfficialWarning.model_validate(payload) if payload is not None else None


class WeatherProductRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def put_conditions(
        self,
        provider_item_id: str,
        position: domain.Position,
        value: domain.Observation | domain.Forecast,
    ) -> UUID | None:
        observed = isinstance(value, domain.Observation)
        record = records.WeatherObservation
        stmt = insert(record).values(
            provider=value.source.provider,
            product=value.source.product,
            provider_item_id=provider_item_id,
            kind="OBSERVATION" if observed else "FORECAST",
            position=point_geography(position),
            valid_at=aware(
                value.observed_at if isinstance(value, domain.Observation) else value.valid_at
            ),
            retrieved_at=aware(value.source.retrieved_at),
            payload=value.model_dump(mode="json", by_alias=True),
        )
        return self.session.scalar(
            stmt.on_conflict_do_update(
                constraint="uq_weather_observations_source_item",
                set_={
                    name: stmt.excluded[name]
                    for name in ("position", "valid_at", "retrieved_at", "payload")
                },
                where=(record.kind == stmt.excluded.kind)
                & (record.retrieved_at <= stmt.excluded.retrieved_at),
            ).returning(record.id)
        )

    def conditions(self, entry_id: UUID) -> domain.Observation | domain.Forecast | None:
        record = records.WeatherObservation
        row = self.session.execute(
            select(record.kind, record.payload).where(record.id == entry_id)
        ).one_or_none()
        if row is None:
            return None
        model = domain.Observation if row.kind == "OBSERVATION" else domain.Forecast
        return model.model_validate(row.payload)

    def put_layer_frame(self, layer_id: str, frame: domain.WeatherLayerFrame) -> UUID | None:
        timestamp = frame.observed_at or frame.valid_at
        if timestamp is None:
            raise ValueError("A layer frame requires a timestamp")
        record = records.WeatherLayerFrameRecord
        stmt = insert(record).values(
            layer_id=layer_id,
            frame_id=frame.id,
            provider=frame.source.provider,
            product=frame.source.product,
            valid_at=aware(timestamp),
            retrieved_at=aware(frame.source.retrieved_at),
            payload=frame.model_dump(mode="json", by_alias=True),
        )
        return self.session.scalar(
            stmt.on_conflict_do_update(
                constraint="uq_weather_layer_frames_source_item",
                set_={
                    name: stmt.excluded[name] for name in ("valid_at", "retrieved_at", "payload")
                },
                where=(record.layer_id == stmt.excluded.layer_id)
                & (record.retrieved_at <= stmt.excluded.retrieved_at),
            ).returning(record.id)
        )

    def layer_frame(self, entry_id: UUID) -> domain.WeatherLayerFrame | None:
        record = records.WeatherLayerFrameRecord
        payload = self.session.scalar(select(record.payload).where(record.id == entry_id))
        return domain.WeatherLayerFrame.model_validate(payload) if payload is not None else None


class IngestionRunRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def start(self, provider: str, product: str) -> UUID:
        record = records.ProviderIngestionRun
        return self.session.execute(
            insert(record)
            .values(
                provider=provider,
                product=product,
                status="RUNNING",
                started_at=func.clock_timestamp(),
            )
            .returning(record.id)
        ).scalar_one()

    def status_by_product(self) -> list[tuple[records.ProviderIngestionRun, datetime | None]]:
        record = records.ProviderIngestionRun
        partition = (record.provider, record.product)
        ranked = select(
            record,
            func.row_number()
            .over(partition_by=partition, order_by=(record.started_at.desc(), record.id.desc()))
            .label("rank"),
            func.max(record.finished_at)
            .filter(record.status == "SUCCEEDED")
            .over(partition_by=partition)
            .label("last_success"),
        ).subquery()
        latest = aliased(record, ranked)
        rows = self.session.execute(
            select(latest, ranked.c.last_success)
            .where(ranked.c.rank == 1)
            .order_by(latest.provider, latest.product)
        )
        return [(row[0], row[1]) for row in rows]

    def finish(
        self, run_id: UUID, status: Literal["SUCCEEDED", "FAILED"], error_code: str | None = None
    ) -> bool:
        record = records.ProviderIngestionRun
        return (
            self.session.scalar(
                update(record)
                .where(record.id == run_id, record.status == "RUNNING")
                .values(status=status, finished_at=func.clock_timestamp(), error_code=error_code)
                .returning(record.id)
            )
            is not None
        )


class CrashRepository:
    """Road accident history. A new snapshot replaces the old one in the caller's transaction."""

    MAX_LINE_VERTICES = 20_000
    CHUNK_VERTICES = 32

    def __init__(self, session: Session) -> None:
        self.session = session

    def count(self) -> int:
        return self.session.scalar(select(func.count()).select_from(records.RoadCrash)) or 0

    def latest_retrieval(self) -> datetime | None:
        return self.session.scalar(select(func.max(records.RoadCrash.retrieved_at)))

    def replace_snapshot(
        self,
        run_id: UUID,
        items: Sequence[CrashRecord],
        retrieved_at: datetime,
        *,
        batch_size: int = 5_000,
    ) -> int:
        """Upsert every item, then delete rows the snapshot no longer contains.

        Returns the number of rows deleted. The source corrects and removes records, so the
        latest complete snapshot is authoritative.
        """
        stamp = aware(retrieved_at)
        record = records.RoadCrash
        for start in range(0, len(items), batch_size):
            rows = [
                {
                    "id": item.id,
                    "occurred_at": aware(item.occurred_at),
                    "position": f"SRID=4326;POINT({item.longitude!r} {item.latitude!r})",
                    "fatalities": item.fatalities,
                    "injuries": item.injuries,
                    "participants": item.participants,
                    "crash_type": item.crash_type,
                    "road_class": item.road_class,
                    "region": item.region,
                    "municipality": item.municipality,
                    "is_major": item.is_major,
                    "retrieved_at": stamp,
                    "ingestion_run_id": run_id,
                }
                for item in items[start : start + batch_size]
            ]
            stmt = insert(record)
            self.session.execute(
                stmt.on_conflict_do_update(
                    index_elements=[record.id],
                    set_={
                        name: stmt.excluded[name]
                        for name in (
                            "occurred_at",
                            "position",
                            "fatalities",
                            "injuries",
                            "participants",
                            "crash_type",
                            "road_class",
                            "region",
                            "municipality",
                            "is_major",
                            "retrieved_at",
                            "ingestion_run_id",
                        )
                    },
                ),
                rows,
            )
        deleted = self.session.execute(delete(record).where(record.ingestion_run_id != run_id))
        return int(deleted.rowcount or 0)  # type: ignore[attr-defined]

    def near_line(
        self,
        line: Sequence[domain.Position],
        *,
        within_meters: float,
        since: datetime,
        limit: int = 200_000,
    ) -> list[CrashPoint]:
        """Accidents since `since` within `within_meters` of a route, newest first.

        A long route has a huge bounding box, so one distance test against the whole line makes
        the spatial index return most of the country. The route is split into short chunks and
        each chunk probes the index on its own. Measured on 99,000 records, a 506 km route takes
        about 0.5 s this way against 6.8 s for a single geography. Chunk geographies are
        materialized once so PostgreSQL does not re-parse the text for every candidate row.
        """
        if not 2 <= len(line) <= self.MAX_LINE_VERTICES:
            raise ValueError("line must have between 2 and 20000 vertices")
        if not 0 < within_meters <= 5_000:
            raise ValueError("within_meters must be between 0 and 5000")
        if not 1 <= limit <= 500_000:
            raise ValueError("limit must be between 1 and 500000")
        for longitude, latitude in line:
            domain.Point(type="Point", coordinates=(longitude, latitude))
        record = records.RoadCrash
        chunks = (
            select(
                func.ST_GeogFromText(
                    func.unnest(literal(chunk_wkt(line, self.CHUNK_VERTICES), ARRAY(Text)))
                ).label("route_chunk")
            )
            .cte("route_chunks")
            .prefix_with("MATERIALIZED")
        )
        nearby = (
            select(record.id)
            .select_from(chunks)
            .join(record, func.ST_DWithin(record.position, chunks.c.route_chunk, within_meters))
            .where(record.occurred_at >= aware(since))
        )
        geom = cast(record.position, WGS84)
        rows = self.session.execute(
            select(
                func.ST_X(geom),
                func.ST_Y(geom),
                record.occurred_at,
                record.fatalities,
                record.injuries,
            )
            .where(record.id.in_(nearby))
            .order_by(record.occurred_at.desc(), record.id)
            .limit(limit)
        )
        return [CrashPoint(row[0], row[1], row[2], row[3], row[4]) for row in rows]


class NotificationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def enqueue(self, device_id: UUID, delivery_key: str) -> UUID | None:
        record = records.NotificationDelivery
        stmt = insert(record).values(
            device_id=device_id, delivery_key=delivery_key, status="QUEUED"
        )
        return self.session.scalar(
            stmt.on_conflict_do_nothing(constraint="uq_notification_delivery_device_key").returning(
                record.id
            )
        )
