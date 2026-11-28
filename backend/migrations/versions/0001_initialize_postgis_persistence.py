"""Initialize PostGIS persistence

Revision ID: 0001
Revises: None
"""

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.create_table(
        "devices",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("installation_key_hash", sa.String(), nullable=False),
        sa.Column("platform", sa.String(), nullable=False),
        sa.Column("push_token", sa.String(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("platform IN ('IOS', 'ANDROID')", name="ck_devices_platform"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("installation_key_hash"),
    )
    op.create_table(
        "official_warnings",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("product", sa.String(), nullable=False),
        sa.Column("provider_warning_id", sa.String(), nullable=False),
        sa.Column(
            "area",
            Geography(
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeogFromText",
                name="geography",
                nullable=False,
            ),
            nullable=False,
        ),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint(
            "ends_at IS NULL OR ends_at >= starts_at", name="ck_official_warnings_interval"
        ),
        sa.CheckConstraint("ST_IsValid(area::geometry)", name="ck_official_warnings_geometry"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "provider", "product", "provider_warning_id", name="uq_official_warnings_source_item"
        ),
    )
    op.create_index(
        "ix_official_warnings_area",
        "official_warnings",
        ["area"],
        unique=False,
        postgresql_using="gist",
    )
    op.create_index(
        "ix_official_warnings_retrieved_at", "official_warnings", ["retrieved_at"], unique=False
    )
    op.create_index(
        "ix_official_warnings_validity", "official_warnings", ["starts_at", "ends_at"], unique=False
    )
    op.create_table(
        "provider_ingestion_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("product", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_code", sa.String(), nullable=True),
        sa.CheckConstraint(
            "status IN ('RUNNING', 'SUCCEEDED', 'FAILED')", name="ck_ingestion_run_status"
        ),
        sa.CheckConstraint(
            "finished_at IS NULL OR finished_at >= started_at", name="ck_ingestion_run_interval"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_ingestion_provider_product_started",
        "provider_ingestion_runs",
        ["provider", "product", "started_at"],
        unique=False,
    )
    op.create_index(
        "ix_ingestion_started_at", "provider_ingestion_runs", ["started_at"], unique=False
    )
    op.create_table(
        "weather_hazards",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("product", sa.String(), nullable=False),
        sa.Column("provider_item_id", sa.String(), nullable=False),
        sa.Column(
            "area",
            Geography(
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeogFromText",
                name="geography",
                nullable=False,
            ),
            nullable=False,
        ),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint(
            "ends_at IS NULL OR ends_at >= starts_at", name="ck_weather_hazards_interval"
        ),
        sa.CheckConstraint("ST_IsValid(area::geometry)", name="ck_weather_hazards_geometry"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "provider", "product", "provider_item_id", name="uq_weather_hazards_source_item"
        ),
    )
    op.create_index(
        "ix_weather_hazards_area",
        "weather_hazards",
        ["area"],
        unique=False,
        postgresql_using="gist",
    )
    op.create_index(
        "ix_weather_hazards_bbox",
        "weather_hazards",
        [sa.literal_column("CAST(area AS geometry)")],
        unique=False,
        postgresql_using="gist",
    )
    op.create_index(
        "ix_weather_hazards_retrieved_at", "weather_hazards", ["retrieved_at"], unique=False
    )
    op.create_index(
        "ix_weather_hazards_validity", "weather_hazards", ["starts_at", "ends_at"], unique=False
    )
    op.create_table(
        "weather_layer_frames",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("layer_id", sa.String(), nullable=False),
        sa.Column("frame_id", sa.String(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("product", sa.String(), nullable=False),
        sa.Column("valid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "provider", "product", "frame_id", name="uq_weather_layer_frames_source_item"
        ),
    )
    op.create_index(
        "ix_weather_layer_frames_layer_valid_at",
        "weather_layer_frames",
        ["layer_id", "valid_at"],
        unique=False,
    )
    op.create_index(
        "ix_weather_layer_frames_retrieved_at",
        "weather_layer_frames",
        ["retrieved_at"],
        unique=False,
    )
    op.create_table(
        "weather_observations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("product", sa.String(), nullable=False),
        sa.Column("provider_item_id", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column(
            "position",
            Geography(
                geometry_type="POINT",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeogFromText",
                name="geography",
                nullable=False,
            ),
            nullable=False,
        ),
        sa.Column("valid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint(
            "kind IN ('OBSERVATION', 'FORECAST')", name="ck_weather_observations_kind"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "provider", "product", "provider_item_id", name="uq_weather_observations_source_item"
        ),
    )
    op.create_index(
        "ix_weather_observations_position",
        "weather_observations",
        ["position"],
        unique=False,
        postgresql_using="gist",
    )
    op.create_index(
        "ix_weather_observations_retrieved_at",
        "weather_observations",
        ["retrieved_at"],
        unique=False,
    )
    op.create_index(
        "ix_weather_observations_valid_at", "weather_observations", ["valid_at"], unique=False
    )
    op.create_table(
        "alert_preferences",
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("hazard_types", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("device_id"),
    )
    op.create_table(
        "monitoring_locations",
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column(
            "position",
            Geography(
                geometry_type="POINT",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeogFromText",
                name="geography",
                nullable=False,
            ),
            nullable=False,
        ),
        sa.Column("radius_km", sa.Double(), nullable=False),
        sa.Column("consented_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("radius_km BETWEEN 1 AND 100", name="ck_location_radius"),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("device_id"),
    )
    op.create_index(
        "ix_monitoring_locations_position",
        "monitoring_locations",
        ["position"],
        unique=False,
        postgresql_using="gist",
    )
    op.create_index(
        "ix_monitoring_locations_updated_at", "monitoring_locations", ["updated_at"], unique=False
    )
    op.create_table(
        "notification_deliveries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column("delivery_key", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('QUEUED', 'SENT', 'FAILED')", name="ck_notification_delivery_status"
        ),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "device_id", "delivery_key", name="uq_notification_delivery_device_key"
        ),
    )
    op.create_index(
        "ix_notification_deliveries_status_created",
        "notification_deliveries",
        ["status", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    # PostGIS is shared infrastructure and can predate this revision.
    op.drop_table("notification_deliveries")
    op.drop_table("monitoring_locations")
    op.drop_table("alert_preferences")
    op.drop_table("weather_observations")
    op.drop_table("weather_layer_frames")
    op.drop_table("weather_hazards")
    op.drop_table("provider_ingestion_runs")
    op.drop_table("official_warnings")
    op.drop_table("devices")
