"""Clothing & Sarees: one marketplace category with subcategories

"Clothing" and "Sarees & Ethnic Wear" were two top-level categories for the same things. Clothing
becomes "Clothing & Sarees" with Sarees, Ethnic Wear, Women, Men and Kids under it (via the
existing categories.parent_id). Saree listings move from Ethnic Wear to Sarees.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Same rows as in app/seed.py (kept here so the migration never changes).
# (slug, name_en, name_te, icon, community_specific, sort_order)
NEW = [
    ("sarees", "Sarees", "చీరలు", "🥻", True, 8),
    ("womens-clothing", "Women", "మహిళల దుస్తులు", "👚", False, 10),
    ("mens-clothing", "Men", "పురుషుల దుస్తులు", "👔", False, 11),
    ("kids-clothing", "Kids", "పిల్లల దుస్తులు", "🧒", False, 12),
]
CHILDREN = ("sarees", "ethnic-wear", "womens-clothing", "mens-clothing", "kids-clothing")
# strpos rather than LIKE: a bare "%" in raw SQL trips the driver's parameter parsing.
SAREE = (
    "(strpos(lower(coalesce(l.title_en, '')), 'saree') > 0 "
    "OR strpos(lower(coalesce(l.title_en, '')), 'sari ') > 0 "
    "OR strpos(coalesce(l.title_te, ''), 'చీర') > 0)"
)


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
                "kind": "marketplace",
                "name_en": en,
                "name_te": te,
                "icon": icon,
                "is_community_specific": special,
                "sort_order": order,
            }
            for slug, en, te, icon, special, order in NEW
        ]
    )
    op.execute(stmt.on_conflict_do_nothing(index_elements=["slug"]))
    op.execute(
        "UPDATE categories SET name_en = 'Clothing & Sarees', name_te = 'దుస్తులు & చీరలు', "
        "sort_order = 7 WHERE slug = 'clothing'"
    )
    op.execute(
        "UPDATE categories SET name_en = 'Ethnic Wear', name_te = 'సంప్రదాయ దుస్తులు', "
        "icon = '👘', sort_order = 9 WHERE slug = 'ethnic-wear'"
    )
    children = ", ".join(repr(s) for s in CHILDREN)
    op.execute(
        "UPDATE categories SET parent_id = (SELECT id FROM categories WHERE slug = 'clothing') "
        f"WHERE slug IN ({children})"
    )
    op.execute(
        "UPDATE listings l SET category_id = (SELECT id FROM categories WHERE slug = 'sarees') "
        "FROM categories c WHERE l.category_id = c.id AND c.slug = 'ethnic-wear' "
        f"AND {SAREE}"
    )


def downgrade() -> None:
    # Everything goes back under the two old top-level categories.
    op.execute(
        "UPDATE listings SET category_id = (SELECT id FROM categories WHERE slug = 'ethnic-wear') "
        "WHERE category_id = (SELECT id FROM categories WHERE slug = 'sarees')"
    )
    op.execute(
        "UPDATE listings SET category_id = (SELECT id FROM categories WHERE slug = 'clothing') "
        "WHERE category_id IN (SELECT id FROM categories "
        "WHERE slug IN ('womens-clothing', 'mens-clothing', 'kids-clothing'))"
    )
    op.execute(
        "DELETE FROM categories "
        "WHERE slug IN ('sarees', 'womens-clothing', 'mens-clothing', 'kids-clothing')"
    )
    op.execute("UPDATE categories SET parent_id = NULL WHERE slug = 'ethnic-wear'")
    op.execute(
        "UPDATE categories SET name_en = 'Sarees & Ethnic Wear', "
        "name_te = 'చీరలు & సంప్రదాయ దుస్తులు', icon = '🥻' WHERE slug = 'ethnic-wear'"
    )
    op.execute(
        "UPDATE categories SET name_en = 'Clothing', name_te = 'దుస్తులు' WHERE slug = 'clothing'"
    )
