"""Vendor social inbox: connected WhatsApp/Instagram accounts, customers, conversations, messages.

Every table carries vendor_id (the tenant). Routes only read rows of shops the caller manages.
Access tokens are stored encrypted (app/core/crypto.py) and never returned by the API.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import (
    Channel,
    ChannelStatus,
    ConversationStatus,
    MessageDirection,
    MessageSource,
    MessageStatus,
    str_enum,
)


def _vendor_fk() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("vendors.id", ondelete="CASCADE"), index=True)


class ChannelAccount(TimestampMixin, Base):
    """A shop's WhatsApp number (phone number id) or Instagram professional account."""

    __tablename__ = "channel_accounts"
    __table_args__ = (
        UniqueConstraint("channel", "external_id", name="uq_channel_accounts_channel_external"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vendor_id: Mapped[uuid.UUID] = _vendor_fk()
    channel: Mapped[Channel] = mapped_column(str_enum(Channel, "channel"))
    # WhatsApp: phone number id. Instagram: the professional account id.
    external_id: Mapped[str] = mapped_column(String(64))
    waba_id: Mapped[str | None] = mapped_column(String(64))
    display_name: Mapped[str | None] = mapped_column(String(200))
    display_phone: Mapped[str | None] = mapped_column(String(32))
    token_encrypted: Mapped[str | None] = mapped_column(Text)
    pin_encrypted: Mapped[str | None] = mapped_column(Text)  # WhatsApp two-step verification PIN
    status: Mapped[ChannelStatus] = mapped_column(
        str_enum(ChannelStatus, "channel_status"),
        default=ChannelStatus.CONNECTED,
        server_default=ChannelStatus.CONNECTED.value,
    )
    coexistence: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    human_agent_enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    mock: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    connected_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("profiles.id", ondelete="SET NULL")
    )
    disconnected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Contact(TimestampMixin, Base):
    """A shop's customer. One row per person per shop, across channels."""

    __tablename__ = "contacts"
    __table_args__ = (
        UniqueConstraint("vendor_id", "wa_id", name="uq_contacts_vendor_wa"),
        UniqueConstraint("vendor_id", "ig_user_id", name="uq_contacts_vendor_ig"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vendor_id: Mapped[uuid.UUID] = _vendor_fk()
    name: Mapped[str | None] = mapped_column(String(200))
    wa_id: Mapped[str | None] = mapped_column(String(32))  # WhatsApp id: the number's digits
    ig_user_id: Mapped[str | None] = mapped_column(String(64))  # Instagram-scoped id
    ig_username: Mapped[str | None] = mapped_column(String(64))
    email: Mapped[str | None] = mapped_column(String(320))
    notes: Mapped[str | None] = mapped_column(Text)
    tags: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")


class Conversation(TimestampMixin, Base):
    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint(
            "channel_account_id", "contact_id", name="uq_conversations_account_contact"
        ),
        Index("ix_conversations_vendor_last", "vendor_id", "last_message_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vendor_id: Mapped[uuid.UUID] = _vendor_fk()
    channel_account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("channel_accounts.id", ondelete="CASCADE")
    )
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"))
    channel: Mapped[Channel] = mapped_column(str_enum(Channel, "conversation_channel"))
    status: Mapped[ConversationStatus] = mapped_column(
        str_enum(ConversationStatus, "conversation_status"),
        default=ConversationStatus.OPEN,
        server_default=ConversationStatus.OPEN.value,
    )
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("profiles.id", ondelete="SET NULL")
    )
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_message_preview: Mapped[str | None] = mapped_column(String(200))
    # The messaging window runs from the customer's last message.
    last_customer_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    unread_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    contact: Mapped[Contact] = relationship(lazy="joined")
    account: Mapped[ChannelAccount] = relationship(lazy="joined")


class Message(TimestampMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (
        UniqueConstraint("provider_message_id", name="uq_messages_provider_message_id"),
        Index("ix_messages_conversation_sent", "conversation_id", "sent_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vendor_id: Mapped[uuid.UUID] = _vendor_fk()
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE")
    )
    direction: Mapped[MessageDirection] = mapped_column(str_enum(MessageDirection, "direction"))
    source: Mapped[MessageSource] = mapped_column(str_enum(MessageSource, "message_source"))
    provider_message_id: Mapped[str | None] = mapped_column(String(255))
    type: Mapped[str] = mapped_column(
        String(32)
    )  # text, image, document, audio, contacts, template…
    text: Mapped[str | None] = mapped_column(Text)
    # {media_id, mime_type, caption, filename, storage_path} or contacts / location data
    media: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    template_name: Mapped[str | None] = mapped_column(String(512))
    status: Mapped[MessageStatus] = mapped_column(str_enum(MessageStatus, "message_status"))
    error: Mapped[str | None] = mapped_column(Text)
    sent_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("profiles.id", ondelete="SET NULL")
    )
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MessageTemplate(TimestampMixin, Base):
    """WhatsApp templates approved by Meta for this shop's account (synced, not edited here)."""

    __tablename__ = "message_templates"
    __table_args__ = (
        UniqueConstraint(
            "channel_account_id", "name", "language", name="uq_message_templates_account_name_lang"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vendor_id: Mapped[uuid.UUID] = _vendor_fk()
    channel_account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("channel_accounts.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String(512))
    language: Mapped[str] = mapped_column(String(16))
    category: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32))
    body: Mapped[str | None] = mapped_column(Text)  # the body text, with {{1}} placeholders
    param_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
