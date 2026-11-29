import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.core.plans import Stats
from app.models.enums import BillingInterval, BoostSource, Plan, SubscriptionStatus


class PlanOut(BaseModel):
    plan: Plan
    max_items: int | None
    stats: Stats
    featured_per_month: int
    staff_accounts: bool
    social_posts_per_month: int
    auto_post: bool
    checkout: bool
    price_month_cents: int
    price_year_cents: int


class PlansOut(BaseModel):
    plans: list[PlanOut]
    boost_price_cents: int
    boost_days: int
    billing_enabled: bool  # false until the Stripe keys are set


class SubscriptionOut(BaseModel):
    plan: Plan  # the plan whose limits apply now
    paid_plan: Plan | None  # what Stripe bills for, if anything
    interval: BillingInterval | None
    status: SubscriptionStatus | None
    current_period_end: datetime | None
    cancel_at_period_end: bool
    grace_until: datetime | None  # a failed payment: the plan lasts until then
    override_until: datetime | None  # an admin gave the plan (until this date, or open-ended)
    has_billing_account: bool  # can open the Stripe portal
    live_items: int
    max_items: int | None
    hidden_by_plan: int
    featured_left: int  # this month's free featured slots still unused
    billing_enabled: bool


class CheckoutRequest(BaseModel):
    plan: Plan
    interval: BillingInterval = BillingInterval.MONTH


class RedirectOut(BaseModel):
    url: str


class PlanOverride(BaseModel):
    """Admin: give a shop a plan without payment, or clear it (plan=None)."""

    plan: Plan | None
    until: datetime | None = None
    note: str | None = Field(default=None, max_length=300)


class BoostOut(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    product_title: str | None
    source: BoostSource
    starts_at: datetime
    ends_at: datetime
    active: bool


class DayStat(BaseModel):
    day: date
    storefront_views: int
    item_views: int
    inquiries: int


class TopItem(BaseModel):
    product_id: uuid.UUID
    title_en: str | None
    title_te: str | None
    views: int
    inquiries: int


class StatsOut(BaseModel):
    days: int
    level: Stats
    storefront_views: int
    item_views: int
    inquiries: int
    daily: list[DayStat] | None = None  # Pro
    top_items: list[TopItem] | None = None  # Pro
