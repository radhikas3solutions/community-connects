"""Listings for rent: a fourth listing type next to sell, buy (wanted) and free

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-02
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# op.f(): the name is final; without it the naming convention would prefix it again.
NAME = op.f("ck_listings_listing_type")


def _types(values: list[str]) -> None:
    op.drop_constraint(NAME, "listings", type_="check")
    allowed = ", ".join(repr(v) for v in values)
    op.create_check_constraint(NAME, "listings", f"listing_type IN ({allowed})")


def upgrade() -> None:
    _types(["sell", "buy", "free", "rent"])


def downgrade() -> None:
    op.execute("UPDATE listings SET listing_type = 'sell' WHERE listing_type = 'rent'")
    _types(["sell", "buy", "free"])
