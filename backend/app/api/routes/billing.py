"""Vendor plans and billing (Stripe Billing), boosts, featured slots and shop stats.

- Vendors subscribe on Stripe Checkout and manage their card, plan and cancelling in the
  Stripe Customer Portal. Stripe's signed webhooks keep `vendor_subscriptions` in step.
- Plan limits (app/core/plans.py) are enforced here and in the vendor routes.
- A boost puts one item first in its category and in "Featured" on /shop for a few days:
  paid one-off on any plan, or Pro's free monthly featured slot.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import Date, cast, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.api.deps import get_billing, get_current_profile, require_admin
from app.api.routes.vendors import _get_editable_product, _get_editable_vendor, _is_staff, _role
from app.core.config import Settings, get_settings
from app.core.plans import (
    PAID_PLANS,
    PLANS,
    display_price,
    effective_plan,
    plan_for_price,
    price_id,
)
from app.db.session import get_db
from app.models import (
    Boost,
    Inquiry,
    Product,
    ProductView,
    Profile,
    StripeEvent,
    Vendor,
    VendorSubscription,
    VendorView,
)
from app.models.enums import (
    BillingInterval,
    BoostSource,
    ProductStatus,
    SubscriptionStatus,
    VendorPermission,
    VendorRole,
    VendorStatus,
)
from app.schemas.billing import (
    BoostOut,
    CheckoutRequest,
    DayStat,
    PlanOut,
    PlanOverride,
    PlansOut,
    RedirectOut,
    StatsOut,
    SubscriptionOut,
    TopItem,
)
from app.services.billing import BillingError, BillingProvider, SignatureError, verify_webhook
from app.services.vendor_plans import (
    LIVE_STATUSES,
    apply_plan_limits,
    get_subscription,
    live_item_count,
    vendor_plan,
)

log = logging.getLogger(__name__)

billing = APIRouter(prefix="/billing", tags=["billing"])
vendor_billing = APIRouter(prefix="/vendors", tags=["billing"])
product_billing = APIRouter(prefix="/products", tags=["billing"])
routers = (billing, vendor_billing, product_billing)

# Subscriptions that still bill: a second checkout would charge the vendor twice.
OPEN_STATUSES = (
    SubscriptionStatus.ACTIVE,
    SubscriptionStatus.TRIALING,
    SubscriptionStatus.PAST_DUE,
    SubscriptionStatus.UNPAID,
    SubscriptionStatus.INCOMPLETE,
    SubscriptionStatus.PAUSED,
)


def _now() -> datetime:
    return datetime.now(UTC)


def _require_owner(vendor: Vendor, profile: Profile) -> None:
    """Money decisions are the owner's (or an admin's), not staff's."""
    if _role(vendor, profile) != VendorRole.OWNER and not _is_staff(profile):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the shop owner can manage billing")


def _billing_unavailable(message: str) -> HTTPException:
    return HTTPException(
        status.HTTP_503_SERVICE_UNAVAILABLE,
        detail={"code": "billing_unavailable", "message": message},
    )


def _stripe_failed(exc: BillingError) -> HTTPException:
    log.warning("billing.stripe_failed %s", exc)
    return HTTPException(status.HTTP_502_BAD_GATEWAY, "Stripe didn't respond. Try again shortly.")


def _month_start(now: datetime) -> datetime:
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _featured_used(db: Session, vendor_id: uuid.UUID, now: datetime) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(Boost)
            .where(
                Boost.vendor_id == vendor_id,
                Boost.source == BoostSource.PLAN,
                Boost.created_at >= _month_start(now),
            )
        )
        or 0
    )


def _ensure_customer(
    db: Session, vendor: Vendor, profile: Profile, provider: BillingProvider
) -> VendorSubscription:
    sub = get_subscription(db, vendor.id)
    if sub is None:
        sub = VendorSubscription(vendor_id=vendor.id)
        db.add(sub)
    if not sub.stripe_customer_id:
        try:
            sub.stripe_customer_id = provider.create_customer(
                email=vendor.email or profile.email, name=vendor.name, vendor_id=str(vendor.id)
            )
        except BillingError as exc:
            raise _stripe_failed(exc) from exc
        db.commit()
    return sub


def _site(settings: Settings, path: str) -> str:
    return f"{settings.site_url.rstrip('/')}{path}"


# ---------------------------------------------------------------- plans


@billing.get("/plans", response_model=PlansOut)
def list_plans(settings: Settings = Depends(get_settings)) -> PlansOut:
    return PlansOut(
        plans=[
            PlanOut(
                plan=spec.plan,
                max_items=spec.max_items,
                stats=spec.stats,
                featured_per_month=spec.featured_per_month,
                staff_accounts=spec.staff_accounts,
                social_posts_per_month=spec.social_posts_per_month,
                auto_post=spec.auto_post,
                checkout=spec.checkout,
                price_month_cents=display_price(settings, spec.plan, BillingInterval.MONTH),
                price_year_cents=display_price(settings, spec.plan, BillingInterval.YEAR),
            )
            for spec in PLANS.values()
        ],
        boost_price_cents=settings.price_boost_cents,
        boost_days=settings.boost_days,
        billing_enabled=settings.billing_configured,
    )


@vendor_billing.get("/{vendor_id}/subscription", response_model=SubscriptionOut)
def get_vendor_subscription(
    vendor_id: uuid.UUID,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    settings: Settings = Depends(get_settings),
) -> SubscriptionOut:
    vendor = _get_editable_vendor(db, vendor_id, profile, VendorPermission.FINANCE)
    # Also catches a grace period that ran out since the last webhook.
    hidden = apply_plan_limits(db, vendor.id, settings)
    db.commit()
    sub = get_subscription(db, vendor.id)
    now = _now()
    plan = effective_plan(sub, settings, now)
    spec = PLANS[plan]
    grace_until = None
    if sub and sub.status == SubscriptionStatus.PAST_DUE and sub.past_due_since:
        grace_until = sub.past_due_since + timedelta(days=settings.billing_grace_days)
    override_active = bool(
        sub
        and sub.plan_override is not None
        and (sub.override_until is None or sub.override_until > now)
    )
    return SubscriptionOut(
        plan=plan,
        paid_plan=sub.plan if sub and sub.status in OPEN_STATUSES else None,
        interval=sub.interval if sub else None,
        status=sub.status if sub else None,
        current_period_end=sub.current_period_end if sub else None,
        cancel_at_period_end=bool(sub and sub.cancel_at_period_end),
        grace_until=grace_until,
        override_until=sub.override_until if override_active and sub else None,
        has_billing_account=bool(sub and sub.stripe_customer_id),
        live_items=live_item_count(db, vendor.id),
        max_items=spec.max_items,
        hidden_by_plan=hidden,
        featured_left=max(spec.featured_per_month - _featured_used(db, vendor.id, now), 0),
        billing_enabled=settings.billing_configured,
    )


@vendor_billing.post("/{vendor_id}/billing/checkout", response_model=RedirectOut)
def start_subscription_checkout(
    vendor_id: uuid.UUID,
    payload: CheckoutRequest,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    settings: Settings = Depends(get_settings),
    provider: BillingProvider = Depends(get_billing),
) -> RedirectOut:
    vendor = _get_editable_vendor(db, vendor_id, profile)
    _require_owner(vendor, profile)
    if vendor.status != VendorStatus.ACTIVE:
        raise HTTPException(status.HTTP_409_CONFLICT, "Plans start once your shop is approved")
    if payload.plan not in PAID_PLANS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Pick Starter or Pro")
    price = price_id(settings, payload.plan, payload.interval)
    if not price:
        raise _billing_unavailable("This plan isn't on sale yet")
    sub = get_subscription(db, vendor.id)
    if sub and sub.stripe_subscription_id and sub.status in OPEN_STATUSES:
        # Changing plan or billing period happens in the portal, on the same subscription.
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={
                "code": "has_subscription",
                "message": "You already have a plan. Use Manage billing to change it.",
            },
        )
    sub = _ensure_customer(db, vendor, profile, provider)
    assert sub.stripe_customer_id
    try:
        url = provider.subscription_checkout(
            customer_id=sub.stripe_customer_id,
            price_id=price,
            vendor_id=str(vendor.id),
            success_url=_site(settings, f"/vendor/plan?shop={vendor.id}&checkout=success"),
            cancel_url=_site(settings, f"/vendor/plan?shop={vendor.id}&checkout=cancelled"),
        )
    except BillingError as exc:
        raise _stripe_failed(exc) from exc
    log.info("billing.checkout vendor=%s plan=%s", vendor.id, payload.plan)
    return RedirectOut(url=url)


@vendor_billing.post("/{vendor_id}/billing/portal", response_model=RedirectOut)
def open_billing_portal(
    vendor_id: uuid.UUID,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    settings: Settings = Depends(get_settings),
    provider: BillingProvider = Depends(get_billing),
) -> RedirectOut:
    vendor = _get_editable_vendor(db, vendor_id, profile)
    _require_owner(vendor, profile)
    sub = get_subscription(db, vendor.id)
    if sub is None or not sub.stripe_customer_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This shop has no billing account yet")
    try:
        url = provider.portal(
            customer_id=sub.stripe_customer_id,
            return_url=_site(settings, f"/vendor/plan?shop={vendor.id}"),
        )
    except BillingError as exc:
        raise _stripe_failed(exc) from exc
    return RedirectOut(url=url)


@vendor_billing.put("/{vendor_id}/plan", response_model=SubscriptionOut)
def override_plan(
    vendor_id: uuid.UUID,
    payload: PlanOverride,
    db: Session = Depends(get_db),
    profile: Profile = Depends(require_admin),
    settings: Settings = Depends(get_settings),
) -> SubscriptionOut:
    vendor = db.get(Vendor, vendor_id)
    if vendor is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Shop not found")
    if payload.until is not None and payload.until <= _now():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The end date has passed")
    sub = get_subscription(db, vendor.id)
    if sub is None:
        sub = VendorSubscription(vendor_id=vendor.id)
        db.add(sub)
    sub.plan_override = payload.plan
    sub.override_until = payload.until if payload.plan else None
    sub.override_note = (payload.note or "").strip() or None if payload.plan else None
    db.flush()
    apply_plan_limits(db, vendor.id, settings)
    db.commit()
    log.info("billing.override vendor=%s plan=%s by=%s", vendor.id, payload.plan, profile.id)
    return get_vendor_subscription(vendor.id, db, profile, settings)


# ---------------------------------------------------------------- boosts


def _boost_out(boost: Boost, product: Product | None, now: datetime) -> BoostOut:
    return BoostOut(
        id=boost.id,
        product_id=boost.product_id,
        product_title=(product.title_en or product.title_te) if product else None,
        source=boost.source,
        starts_at=boost.starts_at,
        ends_at=boost.ends_at,
        active=boost.starts_at <= now < boost.ends_at,
    )


def _boost_window(
    db: Session, product_id: uuid.UUID, days: int, now: datetime
) -> tuple[datetime, datetime]:
    """A new boost starts now, or when the item's current boost ends (boosts stack)."""
    running_until = db.scalar(
        select(func.max(Boost.ends_at)).where(Boost.product_id == product_id, Boost.ends_at > now)
    )
    start = running_until or now
    return start, start + timedelta(days=days)


def _check_boostable(product: Product) -> None:
    if product.status not in LIVE_STATUSES or product.plan_hidden:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only items shoppers can see can be boosted")
    if product.vendor.status != VendorStatus.ACTIVE:
        raise HTTPException(status.HTTP_409_CONFLICT, "Boosts start once your shop is approved")


@vendor_billing.get("/{vendor_id}/boosts", response_model=list[BoostOut])
def list_boosts(
    vendor_id: uuid.UUID,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
) -> list[BoostOut]:
    vendor = _get_editable_vendor(db, vendor_id, profile, VendorPermission.MARKETING)
    now = _now()
    rows = db.execute(
        select(Boost, Product)
        .join(Product, Boost.product_id == Product.id)
        .where(Boost.vendor_id == vendor.id, Boost.ends_at > now - timedelta(days=90))
        .order_by(Boost.starts_at.desc())
        .limit(100)
    ).all()
    return [_boost_out(b, p, now) for b, p in rows]


@product_billing.post("/{product_id}/boost", response_model=RedirectOut)
def buy_boost(
    product_id: uuid.UUID,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    settings: Settings = Depends(get_settings),
    provider: BillingProvider = Depends(get_billing),
) -> RedirectOut:
    product = _get_editable_product(db, product_id, profile)
    vendor = product.vendor
    _require_owner(vendor, profile)
    _check_boostable(product)
    if not settings.stripe_price_boost:
        raise _billing_unavailable("Boosts aren't on sale yet")
    sub = _ensure_customer(db, vendor, profile, provider)
    assert sub.stripe_customer_id
    try:
        url = provider.payment_checkout(
            customer_id=sub.stripe_customer_id,
            price_id=settings.stripe_price_boost,
            metadata={"kind": "boost", "vendor_id": str(vendor.id), "product_id": str(product.id)},
            success_url=_site(settings, f"/vendor/products?shop={vendor.id}&boost=success"),
            cancel_url=_site(settings, f"/vendor/products?shop={vendor.id}"),
        )
    except BillingError as exc:
        raise _stripe_failed(exc) from exc
    return RedirectOut(url=url)


@product_billing.post("/{product_id}/feature", response_model=BoostOut, status_code=201)
def use_featured_slot(
    product_id: uuid.UUID,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    settings: Settings = Depends(get_settings),
) -> BoostOut:
    """Pro: feature an item for free with this month's slot."""
    product = _get_editable_product(db, product_id, profile)
    _check_boostable(product)
    now = _now()
    spec = vendor_plan(db, product.vendor_id, settings)
    if spec.featured_per_month == 0:
        raise HTTPException(
            status.HTTP_402_PAYMENT_REQUIRED,
            detail={"code": "plan_required", "message": "Free featured slots come with Pro"},
        )
    # Lock the shop's row so two clicks can't both use the last slot.
    db.execute(select(Vendor.id).where(Vendor.id == product.vendor_id).with_for_update())
    if _featured_used(db, product.vendor_id, now) >= spec.featured_per_month:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "featured_used", "message": "You've used this month's featured slot"},
        )
    start, end = _boost_window(db, product.id, settings.boost_days, now)
    boost = Boost(
        product_id=product.id,
        vendor_id=product.vendor_id,
        source=BoostSource.PLAN,
        starts_at=start,
        ends_at=end,
    )
    db.add(boost)
    db.commit()
    db.refresh(boost)
    return _boost_out(boost, product, now)


# ---------------------------------------------------------------- stats


@vendor_billing.get("/{vendor_id}/stats", response_model=StatsOut)
def vendor_stats(
    vendor_id: uuid.UUID,
    days: int = Query(default=30, ge=7, le=90),
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    settings: Settings = Depends(get_settings),
) -> StatsOut:
    vendor = _get_editable_vendor(db, vendor_id, profile, VendorPermission.FINANCE)
    spec = vendor_plan(db, vendor.id, settings)
    if spec.stats == "none" and not _is_staff(profile):
        raise HTTPException(
            status.HTTP_402_PAYMENT_REQUIRED,
            detail={"code": "plan_required", "message": "Shop stats come with Starter and Pro"},
        )
    level = spec.stats if spec.stats != "none" else "full"  # staff see everything
    since = datetime.now(UTC).date() - timedelta(days=days - 1)

    shop_views = dict(
        db.execute(
            select(VendorView.day, VendorView.views).where(
                VendorView.vendor_id == vendor.id, VendorView.day >= since
            )
        ).all()
    )
    item_views = dict(
        db.execute(
            select(ProductView.day, func.sum(ProductView.views))
            .where(ProductView.vendor_id == vendor.id, ProductView.day >= since)
            .group_by(ProductView.day)
        ).all()
    )
    inquiry_day = cast(func.timezone("UTC", Inquiry.created_at), Date)
    inquiries = dict(
        db.execute(
            select(inquiry_day, func.count())
            .where(Inquiry.vendor_id == vendor.id, inquiry_day >= since)
            .group_by(inquiry_day)
        ).all()
    )
    out = StatsOut(
        days=days,
        level=level,
        storefront_views=sum(shop_views.values()),
        item_views=int(sum(item_views.values())),
        inquiries=sum(inquiries.values()),
    )
    if level == "full":
        out.daily = [
            DayStat(
                day=d,
                storefront_views=shop_views.get(d, 0),
                item_views=int(item_views.get(d, 0)),
                inquiries=inquiries.get(d, 0),
            )
            for d in (since + timedelta(days=i) for i in range(days))
        ]
        views = (
            select(ProductView.product_id, func.sum(ProductView.views).label("views"))
            .where(ProductView.vendor_id == vendor.id, ProductView.day >= since)
            .group_by(ProductView.product_id)
            .subquery()
        )
        asked = (
            select(Inquiry.product_id, func.count().label("n"))
            .where(Inquiry.vendor_id == vendor.id, inquiry_day >= since)
            .group_by(Inquiry.product_id)
            .subquery()
        )
        rows = db.execute(
            select(
                Product.id,
                Product.title_en,
                Product.title_te,
                func.coalesce(views.c.views, 0),
                func.coalesce(asked.c.n, 0),
            )
            .join(views, views.c.product_id == Product.id, isouter=True)
            .join(asked, asked.c.product_id == Product.id, isouter=True)
            .where(
                Product.vendor_id == vendor.id,
                Product.status != ProductStatus.REMOVED,
                (views.c.views.is_not(None)) | (asked.c.n.is_not(None)),
            )
            .order_by(func.coalesce(views.c.views, 0).desc(), func.coalesce(asked.c.n, 0).desc())
            .limit(10)
        ).all()
        out.top_items = [
            TopItem(product_id=r[0], title_en=r[1], title_te=r[2], views=int(r[3]), inquiries=r[4])
            for r in rows
        ]
    return out


# ---------------------------------------------------------------- Stripe webhook


def _ts(value: Any) -> datetime | None:
    return datetime.fromtimestamp(int(value), UTC) if value else None


def _sync_subscription(
    db: Session, obj: dict[str, Any], event_type: str, settings: Settings
) -> None:
    sub_id = obj.get("id")
    customer = obj.get("customer")
    vendor_id = (obj.get("metadata") or {}).get("vendor_id")
    row = None
    if sub_id:
        row = db.scalars(
            select(VendorSubscription).where(VendorSubscription.stripe_subscription_id == sub_id)
        ).first()
    if row is None and customer:
        row = db.scalars(
            select(VendorSubscription).where(VendorSubscription.stripe_customer_id == customer)
        ).first()
    if row is None and vendor_id:
        try:
            row = get_subscription(db, uuid.UUID(vendor_id))
        except ValueError:
            row = None
    if row is None:
        log.warning("billing.webhook unknown subscription=%s customer=%s", sub_id, customer)
        return
    if (
        row.stripe_subscription_id
        and row.stripe_subscription_id != sub_id
        and row.status in OPEN_STATUSES
        and event_type == "customer.subscription.deleted"
    ):
        return  # an old subscription ending doesn't touch the current one

    items = ((obj.get("items") or {}).get("data")) or []
    price = ((items[0].get("price") or {}).get("id")) if items else None
    mapped = plan_for_price(settings, price or "")
    if mapped is None:
        log.warning("billing.webhook unknown price=%s subscription=%s", price, sub_id)
    else:
        row.plan, row.interval = mapped
    try:
        new_status = SubscriptionStatus(obj.get("status"))
    except ValueError:
        log.warning("billing.webhook unknown status=%s", obj.get("status"))
        return
    if event_type == "customer.subscription.deleted":
        new_status = SubscriptionStatus.CANCELED
    if new_status == SubscriptionStatus.PAST_DUE:
        row.past_due_since = row.past_due_since or _now()
    else:
        row.past_due_since = None
    row.status = new_status
    row.stripe_subscription_id = sub_id
    if customer and not row.stripe_customer_id:
        row.stripe_customer_id = customer
    row.cancel_at_period_end = bool(obj.get("cancel_at_period_end"))
    # Newer Stripe API versions put the period on the subscription item.
    period_end = obj.get("current_period_end") or (
        items[0].get("current_period_end") if items else None
    )
    row.current_period_end = _ts(period_end)
    db.flush()
    apply_plan_limits(db, row.vendor_id, settings)
    log.info(
        "billing.subscription vendor=%s plan=%s status=%s", row.vendor_id, row.plan, row.status
    )


def _record_boost(db: Session, session: dict[str, Any], settings: Settings) -> None:
    if session.get("payment_status") != "paid":
        return  # async payment methods: Stripe sends async_payment_succeeded later
    meta = session.get("metadata") or {}
    try:
        product_id = uuid.UUID(meta.get("product_id", ""))
        vendor_id = uuid.UUID(meta.get("vendor_id", ""))
    except ValueError:
        log.warning("billing.webhook boost without ids session=%s", session.get("id"))
        return
    if db.scalar(select(Boost.id).where(Boost.stripe_checkout_id == session.get("id"))):
        return
    product = db.get(Product, product_id)
    if product is None or product.vendor_id != vendor_id:
        log.warning("billing.webhook boost for unknown item %s", product_id)
        return
    start, end = _boost_window(db, product.id, settings.boost_days, _now())
    db.add(
        Boost(
            product_id=product.id,
            vendor_id=vendor_id,
            source=BoostSource.PAID,
            starts_at=start,
            ends_at=end,
            amount_cents=int(session.get("amount_total") or 0),
            stripe_checkout_id=session.get("id"),
        )
    )
    log.info("billing.boost product=%s until=%s", product.id, end.isoformat())


SUBSCRIPTION_EVENTS = {
    "customer.subscription.created",
    "customer.subscription.updated",
    "customer.subscription.deleted",
    "customer.subscription.paused",
    "customer.subscription.resumed",
}
CHECKOUT_EVENTS = {"checkout.session.completed", "checkout.session.async_payment_succeeded"}


@billing.post("/webhook", status_code=200, include_in_schema=False)
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    if not settings.stripe_webhook_secret:
        raise _billing_unavailable("Billing is not set up yet")
    payload = await request.body()
    try:
        event = verify_webhook(payload, stripe_signature, settings.stripe_webhook_secret)
    except SignatureError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    # Claim the event id first; a repeat delivery finds it taken and stops here.
    claimed = db.execute(
        insert(StripeEvent)
        .values(id=event["id"], type=event["type"])
        .on_conflict_do_nothing(index_elements=[StripeEvent.id])
        .returning(StripeEvent.id)
    ).first()
    if claimed is None:
        return {"status": "duplicate"}

    obj = (event.get("data") or {}).get("object") or {}
    if event["type"] in SUBSCRIPTION_EVENTS:
        _sync_subscription(db, obj, event["type"], settings)
    elif event["type"] in CHECKOUT_EVENTS and (obj.get("metadata") or {}).get("kind") == "boost":
        _record_boost(db, obj, settings)
    db.commit()  # on any error above nothing commits, the claim included: Stripe retries
    return {"status": "ok"}
