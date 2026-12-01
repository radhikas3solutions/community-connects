"""Near me: map points for directory entries, and when a member's ZIP was last looked up

Profiles already have `location` (and its GIST index) from 0001.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BACKFILL_KIND = "geo.backfill_businesses"  # app/services/near_me.py


def upgrade() -> None:
    op.add_column("profiles", sa.Column("location_checked_at", sa.DateTime(timezone=True)))
    op.add_column(
        "businesses",
        sa.Column(
            "location",
            geoalchemy2.Geography(geometry_type="POINT", srid=4326, spatial_index=False),
        ),
    )
    op.add_column("businesses", sa.Column("location_checked_at", sa.DateTime(timezone=True)))
    op.create_index("idx_businesses_location", "businesses", ["location"], postgresql_using="gist")

    # OpenStreetMap imports already know their point.
    op.execute(
        """
        UPDATE businesses
           SET location = ST_SetSRID(
                   ST_MakePoint((source_data->>'lon')::float8, (source_data->>'lat')::float8),
                   4326
               )::geography
         WHERE source = 'osm'
           AND jsonb_typeof(source_data->'lat') = 'number'
           AND jsonb_typeof(source_data->'lon') = 'number'
        """
    )
    # Everything else is looked up by ZIP / town in the background (rate-limited worker job).
    op.execute(
        f"""
        INSERT INTO jobs (id, kind, payload)
        SELECT gen_random_uuid(), '{BACKFILL_KIND}', '{{}}'::jsonb
         WHERE EXISTS (
               SELECT 1 FROM businesses
                WHERE location IS NULL
                  AND status <> 'removed'
                  AND (zip_code IS NOT NULL OR city IS NOT NULL)
         )
        """
    )


def downgrade() -> None:
    op.execute(f"DELETE FROM jobs WHERE kind = '{BACKFILL_KIND}'")
    op.drop_index("idx_businesses_location", table_name="businesses")
    op.drop_column("businesses", "location_checked_at")
    op.drop_column("businesses", "location")
    op.drop_column("profiles", "location_checked_at")
