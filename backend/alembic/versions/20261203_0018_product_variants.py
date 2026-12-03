"""Product variants: sizes, colours and other options with their own SKU, price, cost and stock

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "product_variants",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("product_id", UUID, nullable=False),
        sa.Column("vendor_id", UUID, nullable=False),
        sa.Column("options", postgresql.JSONB, server_default="{}", nullable=False),
        sa.Column("label", sa.String(120), nullable=False),
        sa.Column("sku", sa.String(64)),
        sa.Column("barcode", sa.String(64)),
        sa.Column("price_cents", sa.Integer),
        sa.Column("compare_at_cents", sa.Integer),
        sa.Column("cost_cents", sa.Integer),
        sa.Column("stock_qty", sa.Integer),
        sa.Column("position", sa.Integer, server_default="0", nullable=False),
        sa.Column("is_active", sa.Boolean, server_default="true", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_variants")),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            ondelete="CASCADE",
            name="fk_product_variants_product_id_products",
        ),
        sa.ForeignKeyConstraint(
            ["vendor_id"],
            ["vendors.id"],
            ondelete="CASCADE",
            name="fk_product_variants_vendor_id_vendors",
        ),
        sa.UniqueConstraint("product_id", "label", name="uq_product_variants_label"),
        sa.CheckConstraint(
            "price_cents IS NULL OR price_cents >= 0",
            name=op.f("ck_product_variants_price_non_negative"),
        ),
        sa.CheckConstraint(
            "compare_at_cents IS NULL OR compare_at_cents >= 0",
            name=op.f("ck_product_variants_compare_at_non_negative"),
        ),
        sa.CheckConstraint(
            "cost_cents IS NULL OR cost_cents >= 0",
            name=op.f("ck_product_variants_cost_non_negative"),
        ),
        sa.CheckConstraint(
            "stock_qty IS NULL OR stock_qty >= 0",
            name=op.f("ck_product_variants_stock_non_negative"),
        ),
    )
    op.create_index(
        "uq_product_variants_vendor_sku",
        "product_variants",
        ["vendor_id", "sku"],
        unique=True,
        postgresql_where=sa.text("sku IS NOT NULL"),
    )
    op.create_index(
        "ix_product_variants_product_position", "product_variants", ["product_id", "position"]
    )
    op.create_index("ix_product_variants_vendor_id", "product_variants", ["vendor_id"])
    op.execute("ALTER TABLE product_variants ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("product_variants")
