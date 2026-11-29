"""Vendor billing: subscriptions, boosts, Stripe webhook log, view stats; products.plan_hidden

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PLANS = ["free", "starter", "pro"]
STATUSES = [
    "incomplete",
    "incomplete_expired",
    "trialing",
    "active",
    "past_due",
    "unpaid",
    "canceled",
    "paused",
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


def _uuid(name: str, **kw: object) -> sa.Column:
    return sa.Column(name, postgresql.UUID(as_uuid=True), **kw)  # type: ignore[arg-type]


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column("plan_hidden", sa.Boolean, server_default="false", nullable=False),
    )

    op.create_table(
        "vendor_subscriptions",
        _uuid("id", primary_key=True),
        _uuid("vendor_id", nullable=False),
        sa.Column("plan", sa.String(32)),
        sa.Column("interval", sa.String(32)),
        sa.Column("status", sa.String(32)),
        sa.Column("stripe_customer_id", sa.String(255)),
        sa.Column("stripe_subscription_id", sa.String(255)),
        sa.Column("current_period_end", sa.DateTime(timezone=True)),
        sa.Column("cancel_at_period_end", sa.Boolean, server_default="false", nullable=False),
        sa.Column("past_due_since", sa.DateTime(timezone=True)),
        sa.Column("plan_override", sa.String(32)),
        sa.Column("override_until", sa.DateTime(timezone=True)),
        sa.Column("override_note", sa.String(300)),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["vendor_id"],
            ["vendors.id"],
            ondelete="CASCADE",
            name="fk_vendor_subscriptions_vendor_id_vendors",
        ),
        sa.UniqueConstraint("vendor_id", name="uq_vendor_subscriptions_vendor_id"),
        sa.UniqueConstraint(
            "stripe_customer_id", name="uq_vendor_subscriptions_stripe_customer_id"
        ),
        sa.UniqueConstraint(
            "stripe_subscription_id", name="uq_vendor_subscriptions_stripe_subscription_id"
        ),
        sa.CheckConstraint(_enum_check("plan", PLANS), name=op.f("ck_vendor_subscriptions_plan")),
        sa.CheckConstraint(
            _enum_check("plan_override", PLANS), name=op.f("ck_vendor_subscriptions_plan_override")
        ),
        sa.CheckConstraint(
            _enum_check("interval", ["month", "year"]),
            name=op.f("ck_vendor_subscriptions_billing_interval"),
        ),
        sa.CheckConstraint(
            _enum_check("status", STATUSES),
            name=op.f("ck_vendor_subscriptions_subscription_status"),
        ),
    )

    op.create_table(
        "boosts",
        _uuid("id", primary_key=True),
        _uuid("product_id", nullable=False),
        _uuid("vendor_id", nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("amount_cents", sa.Integer, server_default="0", nullable=False),
        sa.Column("stripe_checkout_id", sa.String(255)),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            ondelete="CASCADE",
            name="fk_boosts_product_id_products",
        ),
        sa.ForeignKeyConstraint(
            ["vendor_id"], ["vendors.id"], ondelete="CASCADE", name="fk_boosts_vendor_id_vendors"
        ),
        sa.UniqueConstraint("stripe_checkout_id", name="uq_boosts_stripe_checkout_id"),
        sa.CheckConstraint("ends_at > starts_at", name=op.f("ck_boosts_ends_after_start")),
        sa.CheckConstraint(
            _enum_check("source", ["paid", "plan", "staff"]), name=op.f("ck_boosts_boost_source")
        ),
    )
    op.create_index("ix_boosts_product_ends", "boosts", ["product_id", "ends_at"])
    op.create_index("ix_boosts_vendor_starts", "boosts", ["vendor_id", "starts_at"])

    op.create_table(
        "stripe_events",
        sa.Column("id", sa.String(255), primary_key=True),
        sa.Column("type", sa.String(100), nullable=False),
        sa.Column(
            "received_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )

    op.create_table(
        "vendor_views",
        _uuid("vendor_id", nullable=False),
        sa.Column("day", sa.Date, nullable=False),
        sa.Column("views", sa.Integer, server_default="0", nullable=False),
        sa.ForeignKeyConstraint(
            ["vendor_id"],
            ["vendors.id"],
            ondelete="CASCADE",
            name="fk_vendor_views_vendor_id_vendors",
        ),
        sa.PrimaryKeyConstraint("vendor_id", "day", name="pk_vendor_views"),
    )

    op.create_table(
        "product_views",
        _uuid("product_id", nullable=False),
        sa.Column("day", sa.Date, nullable=False),
        _uuid("vendor_id", nullable=False),
        sa.Column("views", sa.Integer, server_default="0", nullable=False),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            ondelete="CASCADE",
            name="fk_product_views_product_id_products",
        ),
        sa.ForeignKeyConstraint(
            ["vendor_id"],
            ["vendors.id"],
            ondelete="CASCADE",
            name="fk_product_views_vendor_id_vendors",
        ),
        sa.PrimaryKeyConstraint("product_id", "day", name="pk_product_views"),
    )
    op.create_index("ix_product_views_vendor_day", "product_views", ["vendor_id", "day"])


def downgrade() -> None:
    op.drop_table("product_views")
    op.drop_table("vendor_views")
    op.drop_table("stripe_events")
    op.drop_table("boosts")
    op.drop_table("vendor_subscriptions")
    op.drop_column("products", "plan_hidden")
