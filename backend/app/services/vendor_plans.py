"""Plan limits for vendor shops, shared by the vendor and billing routes."""

import uuid
from datetime import UTC, date, datetime

from fastapi import HTTPException, status
from sqlalchemy import ColumnElement, exists, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.plans import PLANS, PlanSpec, effective_plan
from app.models import Boost, Product, ProductView, VendorSubscription, VendorView
from app.models.enums import Plan, ProductStatus

# Items that count towards the plan's limit: what shoppers can see.
LIVE_STATUSES = (ProductStatus.ACTIVE, ProductStatus.SOLD_OUT)


def get_subscription(db: Session, vendor_id: uuid.UUID) -> VendorSubscription | None:
    return db.scalars(
        select(VendorSubscription).where(VendorSubscription.vendor_id == vendor_id)
    ).first()


def vendor_plan(db: Session, vendor_id: uuid.UUID, settings: Settings) -> PlanSpec:
    return PLANS[effective_plan(get_subscription(db, vendor_id), settings)]


def live_item_count(db: Session, vendor_id: uuid.UUID, exclude: uuid.UUID | None = None) -> int:
    stmt = (
        select(func.count())
        .select_from(Product)
        .where(
            Product.vendor_id == vendor_id,
            Product.status.in_(LIVE_STATUSES),
            Product.plan_hidden.is_(False),
        )
    )
    if exclude is not None:
        stmt = stmt.where(Product.id != exclude)
    return db.scalar(stmt) or 0


def require_room(db: Session, vendor_id: uuid.UUID, settings: Settings, product: Product) -> None:
    """Before an item goes live: the plan must have room for one more. Clears plan_hidden."""
    spec = vendor_plan(db, vendor_id, settings)
    if spec.max_items is not None and live_item_count(db, vendor_id, product.id) >= spec.max_items:
        raise HTTPException(
            status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "code": "plan_limit",
                "message": f"Your plan shows up to {spec.max_items} items. "
                "Upgrade, or hide an item to make room.",
                "limit": spec.max_items,
            },
        )
    product.plan_hidden = False


def apply_plan_limits(db: Session, vendor_id: uuid.UUID, settings: Settings) -> int:
    """Hide live items beyond the plan's limit (the shop's own order wins), un-hide the rest.

    Returns how many items are now hidden by the plan. Nothing is deleted. The caller commits.
    """
    spec = vendor_plan(db, vendor_id, settings)
    rows = (
        db.execute(
            select(Product.id)
            .where(Product.vendor_id == vendor_id, Product.status.in_(LIVE_STATUSES))
            .order_by(Product.position, Product.created_at)
        )
        .scalars()
        .all()
    )
    keep = rows if spec.max_items is None else rows[: spec.max_items]
    hide = [] if spec.max_items is None else rows[spec.max_items :]
    if keep:
        db.execute(update(Product).where(Product.id.in_(keep)).values(plan_hidden=False))
    if hide:
        db.execute(update(Product).where(Product.id.in_(hide)).values(plan_hidden=True))
    return len(hide)


def boosted(now: datetime | None = None) -> ColumnElement[bool]:
    """SQL: the product has a boost running now."""
    now = now or datetime.now(UTC)
    return exists().where(
        Boost.product_id == Product.id, Boost.starts_at <= now, Boost.ends_at > now
    )


def is_paid_plan(plan: Plan) -> bool:
    return plan != Plan.FREE


def record_view(db: Session, vendor_id: uuid.UUID, product_id: uuid.UUID | None = None) -> None:
    """Count a shopper's page view for today (one upsert). The caller commits."""
    today: date = datetime.now(UTC).date()
    if product_id is None:
        stmt = insert(VendorView).values(vendor_id=vendor_id, day=today, views=1)
        stmt = stmt.on_conflict_do_update(
            index_elements=[VendorView.vendor_id, VendorView.day],
            set_={"views": VendorView.views + 1},
        )
    else:
        stmt = insert(ProductView).values(
            product_id=product_id, vendor_id=vendor_id, day=today, views=1
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[ProductView.product_id, ProductView.day],
            set_={"views": ProductView.views + 1},
        )
    db.execute(stmt)
