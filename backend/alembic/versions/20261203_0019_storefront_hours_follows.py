"""Storefront upgrades: opening hours on shops, and members following shops

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    # {"mon": [["09:00", "18:00"]], ...}; null = the shop hasn't set hours.
    op.add_column("vendors", sa.Column("hours", postgresql.JSONB))
    op.add_column("vendors", sa.Column("hours_note", sa.String(200)))
    op.create_table(
        "vendor_follows",
        sa.Column("vendor_id", UUID, nullable=False),
        sa.Column("profile_id", UUID, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("vendor_id", "profile_id", name=op.f("pk_vendor_follows")),
        sa.ForeignKeyConstraint(
            ["vendor_id"],
            ["vendors.id"],
            ondelete="CASCADE",
            name="fk_vendor_follows_vendor_id_vendors",
        ),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["profiles.id"],
            ondelete="CASCADE",
            name="fk_vendor_follows_profile_id_profiles",
        ),
    )
    op.create_index(
        "ix_vendor_follows_profile_created", "vendor_follows", ["profile_id", "created_at"]
    )
    op.execute("ALTER TABLE vendor_follows ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("vendor_follows")
    op.drop_column("vendors", "hours_note")
    op.drop_column("vendors", "hours")
