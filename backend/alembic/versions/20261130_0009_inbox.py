"""Vendor social inbox: channel_accounts, contacts, conversations, messages, message_templates

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)


def _check(name: str, column: str, values: list[str]) -> sa.CheckConstraint:
    quoted = ", ".join(repr(v) for v in values)
    return sa.CheckConstraint(f"{column} IN ({quoted})", name=op.f(name))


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


CHANNELS = ["whatsapp", "instagram"]


def upgrade() -> None:
    op.create_table(
        "channel_accounts",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("vendor_id", UUID, nullable=False),
        sa.Column("channel", sa.String(32), nullable=False),
        sa.Column("external_id", sa.String(64), nullable=False),
        sa.Column("waba_id", sa.String(64)),
        sa.Column("display_name", sa.String(200)),
        sa.Column("display_phone", sa.String(32)),
        sa.Column("token_encrypted", sa.Text),
        sa.Column("pin_encrypted", sa.Text),
        sa.Column("status", sa.String(32), server_default="connected", nullable=False),
        sa.Column("coexistence", sa.Boolean, server_default="false", nullable=False),
        sa.Column("human_agent_enabled", sa.Boolean, server_default="false", nullable=False),
        sa.Column("mock", sa.Boolean, server_default="false", nullable=False),
        sa.Column("connected_by", UUID),
        sa.Column("disconnected_at", sa.DateTime(timezone=True)),
        *_ts(),
        _fk("vendor_id", "vendors", "channel_accounts", "CASCADE"),
        _fk("connected_by", "profiles", "channel_accounts", "SET NULL"),
        sa.UniqueConstraint("channel", "external_id", name="uq_channel_accounts_channel_external"),
        _check("ck_channel_accounts_channel", "channel", CHANNELS),
        _check("ck_channel_accounts_channel_status", "status", ["connected", "disconnected"]),
    )
    op.create_index("ix_channel_accounts_vendor_id", "channel_accounts", ["vendor_id"])

    op.create_table(
        "contacts",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("vendor_id", UUID, nullable=False),
        sa.Column("name", sa.String(200)),
        sa.Column("wa_id", sa.String(32)),
        sa.Column("ig_user_id", sa.String(64)),
        sa.Column("ig_username", sa.String(64)),
        sa.Column("email", sa.String(320)),
        sa.Column("notes", sa.Text),
        sa.Column("tags", postgresql.JSONB, server_default="[]", nullable=False),
        *_ts(),
        _fk("vendor_id", "vendors", "contacts", "CASCADE"),
        sa.UniqueConstraint("vendor_id", "wa_id", name="uq_contacts_vendor_wa"),
        sa.UniqueConstraint("vendor_id", "ig_user_id", name="uq_contacts_vendor_ig"),
    )
    op.create_index("ix_contacts_vendor_id", "contacts", ["vendor_id"])

    op.create_table(
        "conversations",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("vendor_id", UUID, nullable=False),
        sa.Column("channel_account_id", UUID, nullable=False),
        sa.Column("contact_id", UUID, nullable=False),
        sa.Column("channel", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), server_default="open", nullable=False),
        sa.Column("assigned_to", UUID),
        sa.Column("last_message_at", sa.DateTime(timezone=True)),
        sa.Column("last_message_preview", sa.String(200)),
        sa.Column("last_customer_message_at", sa.DateTime(timezone=True)),
        sa.Column("unread_count", sa.Integer, server_default="0", nullable=False),
        *_ts(),
        _fk("vendor_id", "vendors", "conversations", "CASCADE"),
        _fk("channel_account_id", "channel_accounts", "conversations", "CASCADE"),
        _fk("contact_id", "contacts", "conversations", "CASCADE"),
        _fk("assigned_to", "profiles", "conversations", "SET NULL"),
        sa.UniqueConstraint(
            "channel_account_id", "contact_id", name="uq_conversations_account_contact"
        ),
        _check("ck_conversations_conversation_channel", "channel", CHANNELS),
        _check("ck_conversations_conversation_status", "status", ["open", "closed"]),
    )
    op.create_index("ix_conversations_vendor_id", "conversations", ["vendor_id"])
    op.create_index(
        "ix_conversations_vendor_last", "conversations", ["vendor_id", "last_message_at"]
    )

    op.create_table(
        "messages",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("vendor_id", UUID, nullable=False),
        sa.Column("conversation_id", UUID, nullable=False),
        sa.Column("direction", sa.String(32), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("provider_message_id", sa.String(255)),
        sa.Column("type", sa.String(32), nullable=False),
        sa.Column("text", sa.Text),
        sa.Column("media", postgresql.JSONB),
        sa.Column("template_name", sa.String(512)),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("error", sa.Text),
        sa.Column("sent_by", UUID),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        *_ts(),
        _fk("vendor_id", "vendors", "messages", "CASCADE"),
        _fk("conversation_id", "conversations", "messages", "CASCADE"),
        _fk("sent_by", "profiles", "messages", "SET NULL"),
        sa.UniqueConstraint("provider_message_id", name="uq_messages_provider_message_id"),
        _check("ck_messages_direction", "direction", ["in", "out"]),
        _check(
            "ck_messages_message_source", "source", ["customer", "agent", "business_app", "history"]
        ),
        _check(
            "ck_messages_message_status",
            "status",
            ["received", "sent", "delivered", "read", "failed"],
        ),
    )
    op.create_index("ix_messages_vendor_id", "messages", ["vendor_id"])
    op.create_index("ix_messages_conversation_sent", "messages", ["conversation_id", "sent_at"])

    op.create_table(
        "message_templates",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("vendor_id", UUID, nullable=False),
        sa.Column("channel_account_id", UUID, nullable=False),
        sa.Column("name", sa.String(512), nullable=False),
        sa.Column("language", sa.String(16), nullable=False),
        sa.Column("category", sa.String(32)),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("body", sa.Text),
        sa.Column("param_count", sa.Integer, server_default="0", nullable=False),
        *_ts(),
        _fk("vendor_id", "vendors", "message_templates", "CASCADE"),
        _fk("channel_account_id", "channel_accounts", "message_templates", "CASCADE"),
        sa.UniqueConstraint(
            "channel_account_id", "name", "language", name="uq_message_templates_account_name_lang"
        ),
    )
    op.create_index("ix_message_templates_vendor_id", "message_templates", ["vendor_id"])


def downgrade() -> None:
    for table in ("message_templates", "messages", "conversations", "contacts", "channel_accounts"):
        op.drop_table(table)
