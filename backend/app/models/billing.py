"""Vendor billing: subscriptions (Stripe Billing), boosts, the webhook log and storefront stats."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.models.enums import BillingInterval, BoostSource, Plan, SubscriptionStatus, str_enum


class VendorSubscription(TimestampMixin, Base):
    """One row per vendor that has ever started checkout or been given a plan by an admin.

    No row (or no active subscription) means the Free plan. Stripe is the source of truth;
    webhooks keep these columns in step.
    """

    __tablename__ = "vendor_subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vendor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vendors.id", ondelete="CASCADE"), unique=True
    )
    plan: Mapped[Plan | None] = mapped_column(str_enum(Plan, "plan"))
    interval: Mapped[BillingInterval | None] = mapped_column(
        str_enum(BillingInterval, "billing_interval")
    )
    status: Mapped[SubscriptionStatus | None] = mapped_column(
        str_enum(SubscriptionStatus, "subscription_status")
    )
    stripe_customer_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_at_period_end: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    past_due_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # An admin can give a plan without payment (early vendors, partners), optionally until a date.
    plan_override: Mapped[Plan | None] = mapped_column(str_enum(Plan, "plan_override"))
    override_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    override_note: Mapped[str | None] = mapped_column(String(300))


class Boost(TimestampMixin, Base):
    """An item shown first in its category (and in "Featured" on /shop) for a few days."""

    __tablename__ = "boosts"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ends_after_start"),
        Index("ix_boosts_product_ends", "product_id", "ends_at"),
        Index("ix_boosts_vendor_starts", "vendor_id", "starts_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    vendor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vendors.id", ondelete="CASCADE"))
    source: Mapped[BoostSource] = mapped_column(str_enum(BoostSource, "boost_source"))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    amount_cents: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # The Checkout Session that paid for it: makes the webhook idempotent.
    stripe_checkout_id: Mapped[str | None] = mapped_column(String(255), unique=True)


class StripeEvent(Base):
    """Webhook events already handled (Stripe may deliver an event more than once)."""

    __tablename__ = "stripe_events"

    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    type: Mapped[str] = mapped_column(String(100))
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class VendorView(Base):
    """Storefront page views per day (shoppers only: members and staff aren't counted)."""

    __tablename__ = "vendor_views"

    vendor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vendors.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    views: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class ProductView(Base):
    """Item page views per day."""

    __tablename__ = "product_views"
    __table_args__ = (Index("ix_product_views_vendor_day", "vendor_id", "day"),)

    product_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    vendor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vendors.id", ondelete="CASCADE"))
    views: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
