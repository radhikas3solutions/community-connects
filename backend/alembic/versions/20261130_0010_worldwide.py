"""Worldwide: shop street addresses on the map, international postcodes, country columns

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ZIP_TABLES = ("vendors", "listings", "profiles", "businesses")


def upgrade() -> None:
    op.add_column("vendors", sa.Column("address_line1", sa.String(200)))
    op.add_column("vendors", sa.Column("address_line2", sa.String(200)))
    op.add_column("vendors", sa.Column("region", sa.String(80)))
    op.add_column("vendors", sa.Column("country", sa.String(2)))
    op.add_column("vendors", sa.Column("formatted_address", sa.String(300)))
    op.add_column(
        "vendors",
        sa.Column(
            "location",
            geoalchemy2.Geography(geometry_type="POINT", srid=4326, spatial_index=False),
        ),
    )
    op.add_column("vendors", sa.Column("address_verified_at", sa.DateTime(timezone=True)))
    op.add_column(
        "vendors",
        sa.Column("show_exact_address", sa.Boolean, server_default="true", nullable=False),
    )
    op.create_index("idx_vendors_location", "vendors", ["location"], postgresql_using="gist")
    op.create_index("ix_vendors_country", "vendors", ["country"])
    # Map boxes compare 2-D lng/lat boxes (location::geometry && envelope), see listings.in_bbox.
    for table in ("listings", "vendors"):
        op.execute(
            f"CREATE INDEX idx_{table}_location_geom ON {table} USING gist ((location::geometry))"
        )

    for table in ZIP_TABLES:
        op.alter_column(
            table, "zip_code", type_=sa.String(16), existing_type=sa.String(10), nullable=True
        )
    op.add_column("listings", sa.Column("country", sa.String(2)))
    op.create_index("ix_listings_country", "listings", ["country"])
    op.add_column("profiles", sa.Column("country", sa.String(2)))


def downgrade() -> None:
    op.drop_column("profiles", "country")
    op.drop_index("ix_listings_country", table_name="listings")
    op.drop_column("listings", "country")
    for table in ZIP_TABLES:
        op.alter_column(
            table,
            "zip_code",
            type_=sa.String(10),
            existing_type=sa.String(16),
            nullable=True,
            postgresql_using="left(zip_code, 10)",
        )
    for table in ("listings", "vendors"):
        op.execute(f"DROP INDEX IF EXISTS idx_{table}_location_geom")
    op.drop_index("ix_vendors_country", table_name="vendors")
    op.drop_index("idx_vendors_location", table_name="vendors")
    for column in (
        "show_exact_address",
        "address_verified_at",
        "location",
        "formatted_address",
        "country",
        "region",
        "address_line2",
        "address_line1",
    ):
        op.drop_column("vendors", column)
