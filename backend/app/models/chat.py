"""AskMitra's own messages: a member chatting with a listing's poster or with a shop.

One chat per (listing, member) or per (shop, member). For listings the other side is the poster;
for shops it is every member of the shop (read state is shared by the shop's side).
"""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import ChatSubject, str_enum
from app.models.listing import Listing
from app.models.profile import Profile
from app.models.vendor import Product, Vendor


class Chat(TimestampMixin, Base):
    __tablename__ = "chats"
    __table_args__ = (
        CheckConstraint(
            "(subject = 'listing' AND listing_id IS NOT NULL AND vendor_id IS NULL) OR "
            "(subject = 'shop' AND vendor_id IS NOT NULL AND listing_id IS NULL)",
            name="subject_matches",
        ),
        Index(
            "uq_chats_listing_member",
            "listing_id",
            "member_id",
            unique=True,
            postgresql_where=text("listing_id IS NOT NULL"),
        ),
        Index(
            "uq_chats_shop_member",
            "vendor_id",
            "member_id",
            unique=True,
            postgresql_where=text("vendor_id IS NOT NULL"),
        ),
        Index("ix_chats_member_last", "member_id", "last_message_at"),
        Index("ix_chats_owner_last", "owner_id", "last_message_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    subject: Mapped[ChatSubject] = mapped_column(str_enum(ChatSubject, "chat_subject"))
    listing_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("listings.id", ondelete="CASCADE")
    )
    vendor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("vendors.id", ondelete="CASCADE"), index=True
    )
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("products.id", ondelete="SET NULL")
    )
    # The member who started the chat (buyer, renter, someone asking for a free item).
    member_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"))
    # The listing's poster. Empty for shop chats (the shop's members answer).
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE")
    )
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_message_preview: Mapped[str | None] = mapped_column(String(200))
    member_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    owner_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    listing: Mapped[Listing | None] = relationship(lazy="joined")
    vendor: Mapped[Vendor | None] = relationship(lazy="joined")
    product: Mapped[Product | None] = relationship(lazy="joined")
    member: Mapped[Profile] = relationship(foreign_keys=[member_id], lazy="joined")
    owner: Mapped[Profile | None] = relationship(foreign_keys=[owner_id], lazy="joined")


class ChatMessage(TimestampMixin, Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint("length(body) BETWEEN 1 AND 2000", name="body_length"),
        Index("ix_chat_messages_chat_created", "chat_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    chat_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("chats.id", ondelete="CASCADE"))
    sender_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("profiles.id", ondelete="SET NULL")
    )
    body: Mapped[str] = mapped_column(Text)
