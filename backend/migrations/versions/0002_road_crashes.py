"""Add road crash history

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "road_crashes",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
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
        sa.Column("fatalities", sa.Integer(), nullable=False),
        sa.Column("injuries", sa.Integer(), nullable=False),
        sa.Column("participants", sa.Integer(), nullable=False),
        sa.Column("crash_type", sa.String(), nullable=False),
        sa.Column("road_class", sa.String(), nullable=True),
        sa.Column("region", sa.String(), nullable=False),
        sa.Column("municipality", sa.String(), nullable=False),
        sa.Column("is_major", sa.Boolean(), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingestion_run_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "fatalities >= 0 AND injuries >= 0 AND participants >= 0",
            name="ck_road_crashes_counts",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_road_crashes_position",
        "road_crashes",
        ["position"],
        unique=False,
        postgresql_using="gist",
    )
    op.create_index("ix_road_crashes_occurred_at", "road_crashes", ["occurred_at"], unique=False)
    op.create_index(
        "ix_road_crashes_ingestion_run_id", "road_crashes", ["ingestion_run_id"], unique=False
    )


def downgrade() -> None:
    op.drop_table("road_crashes")
