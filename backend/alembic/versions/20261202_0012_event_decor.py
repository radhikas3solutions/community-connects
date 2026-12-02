"""Event decor: a directory category and a shop category for decorators and mandap makers

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Same rows as in app/seed.py (kept here so the migration never changes).
# (slug, kind, name_en, name_te, icon, sort_order)
CATEGORIES = [
    ("event-decor", "business", "Event Decor & Mandaps", "వేడుక అలంకరణ & మండపాలు", "🎊", 23),
    ("shop-event-decor", "shop", "Event Decor & Mandaps", "వేడుక అలంకరణ & మండపాలు", "🎊", 38),
]


def upgrade() -> None:
    categories = sa.table(
        "categories",
        sa.column("slug", sa.String),
        sa.column("kind", sa.String),
        sa.column("name_en", sa.String),
        sa.column("name_te", sa.String),
        sa.column("icon", sa.String),
        sa.column("is_community_specific", sa.Boolean),
        sa.column("sort_order", sa.Integer),
    )
    stmt = postgresql.insert(categories).values(
        [
            {
                "slug": slug,
                "kind": kind,
                "name_en": en,
                "name_te": te,
                "icon": icon,
                "is_community_specific": True,
                "sort_order": order,
            }
            for slug, kind, en, te, icon, order in CATEGORIES
        ]
    )
    op.execute(stmt.on_conflict_do_nothing(index_elements=["slug"]))


def downgrade() -> None:
    op.execute("DELETE FROM categories WHERE slug IN ('event-decor', 'shop-event-decor')")
