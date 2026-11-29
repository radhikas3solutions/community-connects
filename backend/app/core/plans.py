"""Vendor plans: what each subscription includes, and which plan a vendor is on right now.

Limits are enforced in the API (never only in the UI). Prices live in settings and in Stripe.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Literal

from app.core.config import Settings
from app.models.enums import BillingInterval, Plan, SubscriptionStatus

if TYPE_CHECKING:
    from app.models.billing import VendorSubscription

Stats = Literal["none", "basic", "full"]


@dataclass(frozen=True)
class PlanSpec:
    plan: Plan
    max_items: int | None  # live (shown) items; None = no plan limit
    stats: Stats
    featured_per_month: int  # free "featured" slots (a 7-day boost) each calendar month
    staff_accounts: bool
    # Later phases: AI post writer (3), auto-posting (3), in-app checkout (4).
    social_posts_per_month: int
    auto_post: bool
    checkout: bool


PLANS: dict[Plan, PlanSpec] = {
    Plan.FREE: PlanSpec(Plan.FREE, 10, "none", 0, False, 0, False, False),
    Plan.STARTER: PlanSpec(Plan.STARTER, 100, "basic", 0, False, 8, False, False),
    Plan.PRO: PlanSpec(Plan.PRO, None, "full", 1, True, 1000, True, True),
}
PAID_PLANS = (Plan.STARTER, Plan.PRO)

# Statuses where the vendor has paid (or is in a free trial).
_PAID = (SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIALING)
# A failed renewal: the vendor keeps the plan for the grace period while Stripe retries.
_GRACE = (SubscriptionStatus.PAST_DUE,)


def effective_plan(
    sub: "VendorSubscription | None", settings: Settings, now: datetime | None = None
) -> Plan:
    """The plan whose limits apply now: an admin override, then the paid subscription, else Free."""
    now = now or datetime.now(UTC)
    if sub is None:
        return Plan.FREE
    if sub.plan_override is not None and (sub.override_until is None or sub.override_until > now):
        return sub.plan_override
    if sub.plan is None or sub.status is None:
        return Plan.FREE
    if sub.status in _PAID:
        return sub.plan
    if sub.status in _GRACE:
        since = sub.past_due_since or now
        if now < since + timedelta(days=settings.billing_grace_days):
            return sub.plan
    return Plan.FREE


def price_id(settings: Settings, plan: Plan, interval: BillingInterval) -> str:
    return getattr(settings, f"stripe_price_{plan.value}_{interval.value}", "") or ""


def plan_for_price(settings: Settings, price: str) -> tuple[Plan, BillingInterval] | None:
    for plan in PAID_PLANS:
        for interval in BillingInterval:
            if price and price == price_id(settings, plan, interval):
                return plan, interval
    return None


def display_price(settings: Settings, plan: Plan, interval: BillingInterval) -> int:
    if plan == Plan.FREE:
        return 0
    return int(getattr(settings, f"price_{plan.value}_{interval.value}_cents"))
