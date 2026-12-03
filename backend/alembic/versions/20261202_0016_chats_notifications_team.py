"""Chats, notifications, shop team permissions and invitations, reserved listings

- chats / chat_messages: members message a listing's poster or a shop.
- notifications: the in-app bell.
- vendor_members.permissions + vendor_invitations: shop staff with per-area permissions.
- listings.status gains "reserved".
New tables get Row Level Security like every other table (see 0015).

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)
NEW_TABLES = ("chats", "chat_messages", "notifications", "vendor_invitations")
LISTING_STATUSES = ["draft", "pending_review", "active", "reserved", "sold", "removed"]
OLD_LISTING_STATUSES = ["draft", "pending_review", "active", "sold", "removed"]
# Existing staff keep doing what they could before (everything but billing/team), explicitly.
STAFF_DEFAULT = '["products", "inquiries", "inventory", "orders", "rentals", "marketing"]'


def _ts() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def _fk(col: str, table: str, src: str, ondelete: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [col], [f"{table}.id"], ondelete=ondelete, name=f"fk_{src}_{col}_{table}"
    )


def _listing_statuses(values: list[str]) -> None:
    name = op.f("ck_listings_listing_status")
    op.drop_constraint(name, "listings", type_="check")
    allowed = ", ".join(repr(v) for v in values)
    op.create_check_constraint(name, "listings", f"status IN ({allowed})")


def upgrade() -> None:
    op.create_table(
        "chats",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("subject", sa.String(32), nullable=False),
        sa.Column("listing_id", UUID),
        sa.Column("vendor_id", UUID),
        sa.Column("product_id", UUID),
        sa.Column("member_id", UUID, nullable=False),
        sa.Column("owner_id", UUID),
        sa.Column("last_message_at", sa.DateTime(timezone=True)),
        sa.Column("last_message_preview", sa.String(200)),
        sa.Column("member_read_at", sa.DateTime(timezone=True)),
        sa.Column("owner_read_at", sa.DateTime(timezone=True)),
        *_ts(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chats")),
        _fk("listing_id", "listings", "chats", "CASCADE"),
        _fk("vendor_id", "vendors", "chats", "CASCADE"),
        _fk("product_id", "products", "chats", "SET NULL"),
        _fk("member_id", "profiles", "chats", "CASCADE"),
        _fk("owner_id", "profiles", "chats", "CASCADE"),
        sa.CheckConstraint("subject IN ('listing', 'shop')", name=op.f("ck_chats_chat_subject")),
        sa.CheckConstraint(
            "(subject = 'listing' AND listing_id IS NOT NULL AND vendor_id IS NULL) OR "
            "(subject = 'shop' AND vendor_id IS NOT NULL AND listing_id IS NULL)",
            name=op.f("ck_chats_subject_matches"),
        ),
    )
    op.create_index(
        "uq_chats_listing_member",
        "chats",
        ["listing_id", "member_id"],
        unique=True,
        postgresql_where=sa.text("listing_id IS NOT NULL"),
    )
    op.create_index(
        "uq_chats_shop_member",
        "chats",
        ["vendor_id", "member_id"],
        unique=True,
        postgresql_where=sa.text("vendor_id IS NOT NULL"),
    )
    op.create_index("ix_chats_member_last", "chats", ["member_id", "last_message_at"])
    op.create_index("ix_chats_owner_last", "chats", ["owner_id", "last_message_at"])
    op.create_index("ix_chats_vendor_id", "chats", ["vendor_id"])

    op.create_table(
        "chat_messages",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("chat_id", UUID, nullable=False),
        sa.Column("sender_id", UUID),
        sa.Column("body", sa.Text, nullable=False),
        *_ts(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_messages")),
        _fk("chat_id", "chats", "chat_messages", "CASCADE"),
        _fk("sender_id", "profiles", "chat_messages", "SET NULL"),
        sa.CheckConstraint(
            "length(body) BETWEEN 1 AND 2000", name=op.f("ck_chat_messages_body_length")
        ),
    )
    op.create_index("ix_chat_messages_chat_created", "chat_messages", ["chat_id", "created_at"])

    op.create_table(
        "notifications",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("profile_id", UUID, nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.String(300)),
        sa.Column("link", sa.String(300)),
        sa.Column("data", postgresql.JSONB, server_default="{}", nullable=False),
        sa.Column("dedupe_key", sa.String(120)),
        sa.Column("count", sa.Integer, server_default="1", nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        *_ts(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
        _fk("profile_id", "profiles", "notifications", "CASCADE"),
    )
    op.create_index(
        "ix_notifications_profile_created", "notifications", ["profile_id", "created_at"]
    )
    op.create_index(
        "ix_notifications_profile_key_unread", "notifications", ["profile_id", "dedupe_key"]
    )

    op.add_column(
        "vendor_members",
        sa.Column("permissions", postgresql.JSONB, server_default="[]", nullable=False),
    )
    op.execute(
        f"UPDATE vendor_members SET permissions = '{STAFF_DEFAULT}'::jsonb WHERE role = 'staff'"
    )
    op.create_table(
        "vendor_invitations",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("vendor_id", UUID, nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("permissions", postgresql.JSONB, server_default="[]", nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("invited_by", UUID),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.Column("accepted_by", UUID),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        *_ts(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vendor_invitations")),
        _fk("vendor_id", "vendors", "vendor_invitations", "CASCADE"),
        _fk("invited_by", "profiles", "vendor_invitations", "SET NULL"),
        _fk("accepted_by", "profiles", "vendor_invitations", "SET NULL"),
        sa.UniqueConstraint("token_hash", name=op.f("uq_vendor_invitations_token_hash")),
    )
    op.create_index("ix_vendor_invitations_vendor_id", "vendor_invitations", ["vendor_id"])

    _listing_statuses(LISTING_STATUSES)

    for table in NEW_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.execute("UPDATE listings SET status = 'active' WHERE status = 'reserved'")
    _listing_statuses(OLD_LISTING_STATUSES)
    op.drop_table("vendor_invitations")
    op.drop_column("vendor_members", "permissions")
    op.drop_table("notifications")
    op.drop_table("chat_messages")
    op.drop_table("chats")
