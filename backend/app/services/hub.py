"""Business Hub overview: real numbers for a shop and rule-based tips on what to do next.

Every number comes from stored records; anything without source data yet (sales, rental income,
profit) is reported as "not tracked" rather than estimated. Sections a staff member isn't allowed
to see are left out (None).
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import Chat, Inquiry, Product, Vendor
from app.models.enums import InquiryStatus, ProductKind, ProductStatus, VendorPermission

LOW_STOCK = 3
SLOW_REPLY = timedelta(hours=24)
NOT_TRACKED = ["sales", "rental_income", "profit"]
_DASHBOARD = (
    ProductStatus.DRAFT,
    ProductStatus.ACTIVE,
    ProductStatus.HIDDEN,
    ProductStatus.SOLD_OUT,
)


@dataclass
class Catalogue:
    live: int = 0
    drafts: int = 0
    hidden: int = 0
    plan_hidden: int = 0
    out_of_stock: int = 0
    low_stock: int = 0
    no_photo: int = 0
    no_telugu: int = 0
    no_price: int = 0


@dataclass
class Messages:
    new_inquiries: int = 0
    waiting_over_a_day: int = 0
    unread_chats: int = 0


@dataclass
class Tip:
    code: str
    count: int = 1
    product_id: uuid.UUID | None = None  # an example item to open


@dataclass
class Overview:
    catalogue: Catalogue | None
    messages: Messages | None
    storefront_missing: list[str] | None
    not_tracked: list[str] = field(default_factory=lambda: list(NOT_TRACKED))
    tips: list[Tip] = field(default_factory=list)


def _stock_state(p: Product) -> str | None:
    """'out', 'low' or None, from the item's own stock or its active options'."""
    if p.status == ProductStatus.SOLD_OUT:
        return "out"
    variants = [v for v in p.variants if v.is_active]
    tracked = [v.stock_qty for v in variants if v.stock_qty is not None]
    if variants:
        if len(tracked) == len(variants) and all(q == 0 for q in tracked):
            return "out"
        return "low" if any(q <= LOW_STOCK for q in tracked) else None
    if p.stock_qty is None:
        return None
    if p.stock_qty == 0:
        return "out"
    return "low" if p.stock_qty <= LOW_STOCK else None


def _catalogue(db: Session, vendor: Vendor, tips: list[Tip]) -> Catalogue:
    products = db.scalars(
        select(Product)
        .where(Product.vendor_id == vendor.id, Product.status.in_(_DASHBOARD))
        .order_by(Product.position, Product.created_at.desc())
    ).unique()
    c = Catalogue()
    first: dict[str, uuid.UUID] = {}

    def mark(code: str, p: Product) -> None:
        first.setdefault(code, p.id)

    for p in products:
        if p.status == ProductStatus.DRAFT:
            c.drafts += 1
            mark("drafts", p)
            continue
        if p.status == ProductStatus.HIDDEN:
            c.hidden += 1
            continue
        if p.plan_hidden:
            c.plan_hidden += 1
            continue
        c.live += 1
        state = _stock_state(p)
        if state == "out":
            c.out_of_stock += 1
            mark("out_of_stock", p)
        elif state == "low":
            c.low_stock += 1
            mark("low_stock", p)
        if not p.images:
            c.no_photo += 1
            mark("no_photo", p)
        if not p.title_te:
            c.no_telugu += 1
            mark("no_telugu", p)
        if p.kind == ProductKind.PRODUCT and p.price_cents is None:
            c.no_price += 1
            mark("no_price", p)

    if c.live + c.drafts + c.hidden + c.plan_hidden == 0:
        tips.append(Tip("first_item"))
    for code, count in (
        ("out_of_stock", c.out_of_stock),
        ("no_photo", c.no_photo),
        ("drafts", c.drafts),
        ("low_stock", c.low_stock),
        ("no_price", c.no_price),
        ("no_telugu", c.no_telugu),
    ):
        if count:
            tips.append(Tip(code, count, first.get(code)))
    if c.plan_hidden:
        tips.append(Tip("plan_hidden", c.plan_hidden))
    return c


def _messages(db: Session, vendor: Vendor, tips: list[Tip], now: datetime) -> Messages:
    new = (
        db.scalar(
            select(func.count())
            .select_from(Inquiry)
            .where(Inquiry.vendor_id == vendor.id, Inquiry.status == InquiryStatus.NEW)
        )
        or 0
    )
    slow = (
        db.scalar(
            select(func.count())
            .select_from(Inquiry)
            .where(
                Inquiry.vendor_id == vendor.id,
                Inquiry.status == InquiryStatus.NEW,
                Inquiry.created_at < now - SLOW_REPLY,
            )
        )
        or 0
    )
    unread = (
        db.scalar(
            select(func.count())
            .select_from(Chat)
            .where(
                Chat.vendor_id == vendor.id,
                Chat.last_message_at.is_not(None),
                or_(Chat.owner_read_at.is_(None), Chat.last_message_at > Chat.owner_read_at),
            )
        )
        or 0
    )
    if slow:
        tips.append(Tip("slow_replies", slow))
    elif new:
        tips.append(Tip("new_inquiries", new))
    if unread:
        tips.append(Tip("unread_chats", unread))
    return Messages(new_inquiries=new, waiting_over_a_day=slow, unread_chats=unread)


def _storefront(vendor: Vendor, tips: list[Tip]) -> list[str]:
    missing = [
        key
        for key, present in (
            ("logo", vendor.logo_path),
            ("banner", vendor.banner_path),
            ("about", vendor.about_en or vendor.about_te),
            ("tagline", vendor.tagline),
            ("policies", vendor.policies),
        )
        if not present
    ]
    if missing:
        tips.append(Tip("storefront", len(missing)))
    return missing


def overview(db: Session, vendor: Vendor, allowed: set[VendorPermission]) -> Overview:
    """The shop's overview, limited to what the viewer may see. Tips are in priority order:
    customers waiting first, then what blocks sales, then polish."""
    now = datetime.now(UTC)
    message_tips: list[Tip] = []
    catalogue_tips: list[Tip] = []
    storefront_tips: list[Tip] = []
    messages = (
        _messages(db, vendor, message_tips, now) if VendorPermission.INQUIRIES in allowed else None
    )
    catalogue = (
        _catalogue(db, vendor, catalogue_tips) if VendorPermission.PRODUCTS in allowed else None
    )
    storefront = _storefront(vendor, storefront_tips) if VendorPermission.ADMIN in allowed else None
    return Overview(
        catalogue=catalogue,
        messages=messages,
        storefront_missing=storefront,
        tips=(message_tips + catalogue_tips + storefront_tips)[:8],
    )
