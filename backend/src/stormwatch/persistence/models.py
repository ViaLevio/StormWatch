"""PostGIS storage records. Public response shapes live in stormwatch.domain."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from geoalchemy2 import Geography, Geometry
from geoalchemy2.elements import WKBElement
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, UniqueConstraint, cast, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Device(Base):
    __tablename__ = "devices"
    __table_args__ = (
        CheckConstraint("platform IN ('IOS', 'ANDROID')", name="ck_devices_platform"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    installation_key_hash: Mapped[str] = mapped_column(unique=True)
    platform: Mapped[str]
    push_token: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MonitoringLocation(Base):
    __tablename__ = "monitoring_locations"
    __table_args__ = (
        CheckConstraint("radius_km BETWEEN 1 AND 100", name="ck_location_radius"),
        Index("ix_monitoring_locations_position", "position", postgresql_using="gist"),
        Index("ix_monitoring_locations_updated_at", "updated_at"),
    )

    device_id: Mapped[UUID] = mapped_column(
        ForeignKey("devices.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[WKBElement] = mapped_column(Geography("POINT", srid=4326, spatial_index=False))
    radius_km: Mapped[float]
    consented_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AlertPreference(Base):
    __tablename__ = "alert_preferences"

    device_id: Mapped[UUID] = mapped_column(
        ForeignKey("devices.id", ondelete="CASCADE"), primary_key=True
    )
    enabled: Mapped[bool]
    hazard_types: Mapped[list[str]] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class HazardRecord(Base):
    __tablename__ = "weather_hazards"
    __table_args__ = (
        UniqueConstraint(
            "provider", "product", "provider_item_id", name="uq_weather_hazards_source_item"
        ),
        CheckConstraint(
            "ends_at IS NULL OR ends_at >= starts_at", name="ck_weather_hazards_interval"
        ),
        CheckConstraint("ST_IsValid(area::geometry)", name="ck_weather_hazards_geometry"),
        Index("ix_weather_hazards_area", "area", postgresql_using="gist"),
        Index("ix_weather_hazards_validity", "starts_at", "ends_at"),
        Index("ix_weather_hazards_retrieved_at", "retrieved_at"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    provider: Mapped[str]
    product: Mapped[str]
    provider_item_id: Mapped[str]
    area: Mapped[WKBElement] = mapped_column(Geography("GEOMETRY", srid=4326, spatial_index=False))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)


class OfficialWarningRecord(Base):
    __tablename__ = "official_warnings"
    __table_args__ = (
        UniqueConstraint(
            "provider", "product", "provider_warning_id", name="uq_official_warnings_source_item"
        ),
        CheckConstraint(
            "ends_at IS NULL OR ends_at >= starts_at", name="ck_official_warnings_interval"
        ),
        CheckConstraint("ST_IsValid(area::geometry)", name="ck_official_warnings_geometry"),
        Index("ix_official_warnings_area", "area", postgresql_using="gist"),
        Index("ix_official_warnings_validity", "starts_at", "ends_at"),
        Index("ix_official_warnings_retrieved_at", "retrieved_at"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    provider: Mapped[str]
    product: Mapped[str]
    provider_warning_id: Mapped[str]
    area: Mapped[WKBElement] = mapped_column(Geography("GEOMETRY", srid=4326, spatial_index=False))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)


class WeatherObservation(Base):
    __tablename__ = "weather_observations"
    __table_args__ = (
        UniqueConstraint(
            "provider", "product", "provider_item_id", name="uq_weather_observations_source_item"
        ),
        CheckConstraint("kind IN ('OBSERVATION', 'FORECAST')", name="ck_weather_observations_kind"),
        Index("ix_weather_observations_valid_at", "valid_at"),
        Index("ix_weather_observations_retrieved_at", "retrieved_at"),
        Index("ix_weather_observations_position", "position", postgresql_using="gist"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    provider: Mapped[str]
    product: Mapped[str]
    provider_item_id: Mapped[str]
    kind: Mapped[str]
    position: Mapped[WKBElement] = mapped_column(Geography("POINT", srid=4326, spatial_index=False))
    valid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)


class WeatherLayerFrameRecord(Base):
    __tablename__ = "weather_layer_frames"
    __table_args__ = (
        UniqueConstraint(
            "provider", "product", "frame_id", name="uq_weather_layer_frames_source_item"
        ),
        Index("ix_weather_layer_frames_layer_valid_at", "layer_id", "valid_at"),
        Index("ix_weather_layer_frames_retrieved_at", "retrieved_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    layer_id: Mapped[str]
    frame_id: Mapped[str]
    provider: Mapped[str]
    product: Mapped[str]
    valid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)


class RoadCrash(Base):
    """One accident from the Ministry of the Interior open dataset. Replaced as a snapshot."""

    __tablename__ = "road_crashes"
    __table_args__ = (
        CheckConstraint(
            "fatalities >= 0 AND injuries >= 0 AND participants >= 0", name="ck_road_crashes_counts"
        ),
        Index("ix_road_crashes_position", "position", postgresql_using="gist"),
        Index("ix_road_crashes_occurred_at", "occurred_at"),
        Index("ix_road_crashes_ingestion_run_id", "ingestion_run_id"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    position: Mapped[WKBElement] = mapped_column(Geography("POINT", srid=4326, spatial_index=False))
    fatalities: Mapped[int]
    injuries: Mapped[int]
    participants: Mapped[int]
    crash_type: Mapped[str]
    road_class: Mapped[str | None]
    region: Mapped[str]
    municipality: Mapped[str]
    is_major: Mapped[bool]
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ingestion_run_id: Mapped[UUID]


class ProviderIngestionRun(Base):
    __tablename__ = "provider_ingestion_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('RUNNING', 'SUCCEEDED', 'FAILED')", name="ck_ingestion_run_status"
        ),
        CheckConstraint(
            "finished_at IS NULL OR finished_at >= started_at", name="ck_ingestion_run_interval"
        ),
        Index("ix_ingestion_provider_product_started", "provider", "product", "started_at"),
        Index("ix_ingestion_started_at", "started_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    provider: Mapped[str]
    product: Mapped[str]
    status: Mapped[str]
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None]


class NotificationDelivery(Base):
    __tablename__ = "notification_deliveries"
    __table_args__ = (
        UniqueConstraint("device_id", "delivery_key", name="uq_notification_delivery_device_key"),
        CheckConstraint(
            "status IN ('QUEUED', 'SENT', 'FAILED')", name="ck_notification_delivery_status"
        ),
        Index("ix_notification_deliveries_status_created", "status", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    device_id: Mapped[UUID] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    delivery_key: Mapped[str]
    status: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# The geometry expression serves map bounds. The geography index serves meter distances.
Index(
    "ix_weather_hazards_bbox",
    cast(HazardRecord.area, Geometry(geometry_type=None, spatial_index=False)),
    postgresql_using="gist",
)
