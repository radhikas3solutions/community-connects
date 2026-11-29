"""Vendor marketplace: storefronts, members, products, product photos, inquiries; shop categories

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

VENDOR_SEARCH_SQL = (
    "setweight(to_tsvector('english', coalesce(name, '')), 'A') || "
    "setweight(to_tsvector('english', coalesce(tagline, '')), 'B') || "
    "setweight(to_tsvector('english', coalesce(about_en, '')), 'C')"
)
PRODUCT_SEARCH_SQL = (
    "setweight(to_tsvector('english', coalesce(title_en, '')), 'A') || "
    "setweight(to_tsvector('english', coalesce(description_en, '')), 'B')"
)

OLD_KINDS = ["marketplace", "business", "community"]
NEW_KINDS = [*OLD_KINDS, "shop"]

# Same rows as SHOP_CATEGORIES in app/seed.py (kept here so the migration never changes).
SHOP_CATEGORIES = [
    ("shop-clothing", "Clothing & Sarees", "దుస్తులు & చీరలు", "🥻", True),
    ("shop-jewelry", "Jewelry", "ఆభరణాలు", "💍", True),
    ("shop-decor", "Home & Festival Decor", "ఇల్లు & పండుగ అలంకరణ", "🪔", True),
    ("shop-books", "Books", "పుస్తకాలు", "📚", False),
    ("shop-restaurants", "Restaurants", "రెస్టారెంట్లు", "🍽️", False),
    ("shop-caterers", "Caterers", "క్యాటరర్లు", "🥘", True),
    ("shop-sweets", "Sweets, Snacks & Pickles", "స్వీట్లు, స్నాక్స్ & పచ్చళ్ళు", "🍬", True),
    ("shop-pooja", "Pooja Items", "పూజా సామగ్రి", "🕉️", True),
    ("shop-gifts", "Gifts & Return Gifts", "బహుమతులు & రిటర్న్ గిఫ్ట్‌లు", "🎁", True),
    ("shop-beauty", "Beauty & Mehndi", "బ్యూటీ & మెహందీ", "💅", True),
    ("shop-other", "Other Shops", "ఇతర దుకాణాలు", "🛍️", False),
]


def _enum_check(column: str, values: list[str]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def _kind_constraint(kinds: list[str]) -> None:
    # op.f(): the name is final; without it the naming convention would prefix it again.
    name = op.f("ck_categories_category_kind")
    op.drop_constraint(name, "categories", type_="check")
    op.create_check_constraint(name, "categories", _enum_check("kind", kinds))


def upgrade() -> None:
    _kind_constraint(NEW_KINDS)

    op.create_table(
        "vendors",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), server_default="pending_review", nullable=False),
        sa.Column("category_id", sa.Integer),
        sa.Column("business_id", postgresql.UUID(as_uuid=True)),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("name_te", sa.String(240)),
        sa.Column("tagline", sa.String(160)),
        sa.Column("about_en", sa.Text),
        sa.Column("about_te", sa.Text),
        sa.Column("logo_path", sa.String(255)),
        sa.Column("banner_path", sa.String(255)),
        sa.Column("phone", sa.String(32)),
        sa.Column("whatsapp", sa.String(32)),
        sa.Column("email", sa.String(320)),
        sa.Column("website", sa.String(500)),
        sa.Column("instagram", sa.String(100)),
        sa.Column("facebook", sa.String(500)),
        sa.Column("city", sa.String(80)),
        sa.Column("zip_code", sa.String(10)),
        sa.Column("service_area", sa.String(200)),
        sa.Column("offers_pickup", sa.Boolean, server_default="true", nullable=False),
        sa.Column("offers_delivery", sa.Boolean, server_default="false", nullable=False),
        sa.Column("offers_shipping", sa.Boolean, server_default="false", nullable=False),
        sa.Column("policies", sa.Text),
        sa.Column("is_verified", sa.Boolean, server_default="false", nullable=False),
        sa.Column("review_note", sa.String(500)),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "search_vector", postgresql.TSVECTOR, sa.Computed(VENDOR_SEARCH_SQL, persisted=True)
        ),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            ondelete="SET NULL",
            name="fk_vendors_category_id_categories",
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            ondelete="SET NULL",
            name="fk_vendors_business_id_businesses",
        ),
        sa.UniqueConstraint("business_id", name="uq_vendors_business_id"),
        sa.CheckConstraint(
            _enum_check("status", ["pending_review", "active", "rejected", "suspended"]),
            name=op.f("ck_vendors_vendor_status"),
        ),
    )
    op.create_index("ix_vendors_slug", "vendors", ["slug"], unique=True)
    op.create_index("ix_vendors_category_id", "vendors", ["category_id"])
    op.create_index("ix_vendors_status_name", "vendors", ["status", "name"])
    op.create_index(
        "ix_vendors_search_vector", "vendors", ["search_vector"], postgresql_using="gin"
    )
    op.create_index(
        "ix_vendors_name_trgm",
        "vendors",
        ["name"],
        postgresql_using="gin",
        postgresql_ops={"name": "gin_trgm_ops"},
    )

    op.create_table(
        "vendor_members",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("vendor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(32), server_default="owner", nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["vendor_id"],
            ["vendors.id"],
            ondelete="CASCADE",
            name="fk_vendor_members_vendor_id_vendors",
        ),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["profiles.id"],
            ondelete="CASCADE",
            name="fk_vendor_members_profile_id_profiles",
        ),
        sa.UniqueConstraint("vendor_id", "profile_id", name="uq_vendor_members_pair"),
        sa.CheckConstraint(
            _enum_check("role", ["owner", "staff"]), name=op.f("ck_vendor_members_vendor_role")
        ),
    )
    op.create_index("ix_vendor_members_vendor_id", "vendor_members", ["vendor_id"])
    op.create_index("ix_vendor_members_profile_id", "vendor_members", ["profile_id"])

    op.create_table(
        "products",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("vendor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category_id", sa.Integer),
        sa.Column("kind", sa.String(32), server_default="product", nullable=False),
        sa.Column("status", sa.String(32), server_default="draft", nullable=False),
        sa.Column("sale_mode", sa.String(32), server_default="contact", nullable=False),
        sa.Column("title_en", sa.String(140)),
        sa.Column("title_te", sa.String(280)),
        sa.Column("description_en", sa.Text),
        sa.Column("description_te", sa.Text),
        sa.Column("price_cents", sa.Integer),
        sa.Column("compare_at_cents", sa.Integer),
        sa.Column("currency", sa.String(3), server_default="USD", nullable=False),
        sa.Column("price_unit", sa.String(40)),
        sa.Column("min_order_qty", sa.Integer),
        sa.Column("stock_qty", sa.Integer),
        sa.Column("is_vegetarian", sa.Boolean),
        sa.Column("position", sa.Integer, server_default="0", nullable=False),
        sa.Column("review_note", sa.String(500)),
        sa.Column(
            "search_vector", postgresql.TSVECTOR, sa.Computed(PRODUCT_SEARCH_SQL, persisted=True)
        ),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["vendor_id"], ["vendors.id"], ondelete="CASCADE", name="fk_products_vendor_id_vendors"
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            ondelete="SET NULL",
            name="fk_products_category_id_categories",
        ),
        sa.CheckConstraint(
            "price_cents IS NULL OR price_cents >= 0", name=op.f("ck_products_price_non_negative")
        ),
        sa.CheckConstraint(
            "compare_at_cents IS NULL OR compare_at_cents >= 0",
            name=op.f("ck_products_compare_at_non_negative"),
        ),
        sa.CheckConstraint(
            "stock_qty IS NULL OR stock_qty >= 0", name=op.f("ck_products_stock_non_negative")
        ),
        sa.CheckConstraint(
            "title_en IS NOT NULL OR title_te IS NOT NULL", name=op.f("ck_products_has_title")
        ),
        sa.CheckConstraint(
            _enum_check("kind", ["product", "ad", "menu_item", "catering_package", "service"]),
            name=op.f("ck_products_product_kind"),
        ),
        sa.CheckConstraint(
            _enum_check(
                "status", ["draft", "active", "hidden", "sold_out", "taken_down", "removed"]
            ),
            name=op.f("ck_products_product_status"),
        ),
        sa.CheckConstraint(
            _enum_check("sale_mode", ["contact", "checkout", "both"]),
            name=op.f("ck_products_sale_mode"),
        ),
    )
    op.create_index("ix_products_vendor_id", "products", ["vendor_id"])
    op.create_index("ix_products_category_id", "products", ["category_id"])
    op.create_index("ix_products_vendor_status", "products", ["vendor_id", "status"])
    op.create_index("ix_products_status_created", "products", ["status", "created_at"])
    op.create_index(
        "ix_products_search_vector", "products", ["search_vector"], postgresql_using="gin"
    )
    for col in ("title_en", "title_te"):
        op.create_index(
            f"ix_products_{col}_trgm",
            "products",
            [col],
            postgresql_using="gin",
            postgresql_ops={col: "gin_trgm_ops"},
        )

    op.create_table(
        "product_images",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("storage_path", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(32), nullable=False),
        sa.Column("width", sa.Integer, nullable=False),
        sa.Column("height", sa.Integer, nullable=False),
        sa.Column("size_bytes", sa.Integer, nullable=False),
        sa.Column("position", sa.Integer, server_default="0", nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            ondelete="CASCADE",
            name="fk_product_images_product_id_products",
        ),
        sa.UniqueConstraint("storage_path", name="uq_product_images_storage_path"),
    )
    op.create_index("ix_product_images_product_id", "product_images", ["product_id"])

    op.create_table(
        "inquiries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("vendor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True)),
        sa.Column("buyer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), server_default="new", nullable=False),
        sa.Column("message", sa.Text, nullable=False),
        sa.Column("quantity", sa.Integer),
        sa.Column("event_date", sa.Date),
        sa.Column("guest_count", sa.Integer),
        sa.Column("budget_cents", sa.Integer),
        sa.Column("contact_name", sa.String(80)),
        sa.Column("contact_phone", sa.String(32)),
        sa.Column("contact_email", sa.String(320)),
        sa.Column("vendor_note", sa.String(1000)),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["vendor_id"], ["vendors.id"], ondelete="CASCADE", name="fk_inquiries_vendor_id_vendors"
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            ondelete="SET NULL",
            name="fk_inquiries_product_id_products",
        ),
        sa.ForeignKeyConstraint(
            ["buyer_id"], ["profiles.id"], ondelete="CASCADE", name="fk_inquiries_buyer_id_profiles"
        ),
        sa.CheckConstraint(
            "quantity IS NULL OR quantity > 0", name=op.f("ck_inquiries_quantity_positive")
        ),
        sa.CheckConstraint(
            "guest_count IS NULL OR guest_count > 0", name=op.f("ck_inquiries_guests_positive")
        ),
        sa.CheckConstraint(
            _enum_check("kind", ["question", "order", "catering"]),
            name=op.f("ck_inquiries_inquiry_kind"),
        ),
        sa.CheckConstraint(
            _enum_check("status", ["new", "replied", "closed"]),
            name=op.f("ck_inquiries_inquiry_status"),
        ),
    )
    op.create_index("ix_inquiries_vendor_created", "inquiries", ["vendor_id", "created_at"])
    op.create_index("ix_inquiries_product_id", "inquiries", ["product_id"])
    op.create_index("ix_inquiries_buyer_id", "inquiries", ["buyer_id"])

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
                "kind": "shop",
                "name_en": en,
                "name_te": te,
                "icon": icon,
                "is_community_specific": special,
                "sort_order": 100 + i,
            }
            for i, (slug, en, te, icon, special) in enumerate(SHOP_CATEGORIES)
        ]
    )
    op.execute(stmt.on_conflict_do_nothing(index_elements=["slug"]))


def downgrade() -> None:
    op.drop_table("inquiries")
    op.drop_table("product_images")
    op.drop_table("products")
    op.drop_table("vendor_members")
    op.drop_table("vendors")
    op.execute("DELETE FROM categories WHERE kind = 'shop'")
    _kind_constraint(OLD_KINDS)
