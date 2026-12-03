"""AI-assisted listing creation: photos in, editable bilingual draft out."""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_profile, get_drafter, get_geocoder, require_storage
from app.api.photos import read_photos, store_photos, upload_photos
from app.api.routes.categories import category_labels
from app.api.routes.listings import fetch_listing_out
from app.api.routes.vendors import _get_editable_vendor, check_product_room, render_products
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models import AIUsage, Category, Listing, Product, ProductImage, Profile, Vendor
from app.models.enums import (
    CategoryKind,
    ItemCondition,
    Language,
    ListingStatus,
    ListingType,
    ProductKind,
    ProductStatus,
    VendorPermission,
)
from app.schemas.listing import MAX_PRICE_CENTS, ListingOut
from app.schemas.vendor import ProductDraftOut
from app.services import attributes, variants
from app.services.ai_listing import (
    CategoryChoice,
    DraftError,
    DraftRequest,
    DraftResult,
    ListingDraft,
    ListingDrafter,
)
from app.services.geocode import Geocoder
from app.services.near_me import locate_listing
from app.services.storage import PhotoStorage

log = logging.getLogger(__name__)
router = APIRouter(prefix="/ai", tags=["ai"])

FEATURE = "draft_listing"
PROBLEM_MESSAGES = {
    "no_item": "We couldn't find an item to list in these photos.",
    "prohibited": "This item can't be listed on AskMitra.",
    "unclear_photo": "The photos are too unclear to identify the item. Try brighter, closer shots.",
}


def ai_error(
    code: int, key: str, message: str, headers: dict[str, str] | None = None
) -> HTTPException:
    return HTTPException(code, detail={"code": key, "message": message}, headers=headers)


def check_ai_rate_limit(
    db: Session,
    profile: Profile,
    settings: Settings,
    feature: str = FEATURE,
    limits: tuple[int, int] | None = None,
) -> None:
    """Per-user (hourly, daily) cap on AI calls for one feature; defaults to the draft limits."""
    per_hour, per_day = limits or (settings.ai_drafts_per_hour, settings.ai_drafts_per_day)
    now = datetime.now(UTC)
    windows = ((timedelta(hours=1), per_hour), (timedelta(days=1), per_day))
    for window, limit in windows:
        used = db.scalar(
            select(func.count())
            .select_from(AIUsage)
            .where(
                AIUsage.profile_id == profile.id,
                AIUsage.feature == feature,
                AIUsage.created_at > now - window,
            )
        )
        if (used or 0) >= limit:
            raise ai_error(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "rate_limited",
                "You've reached the limit for AI requests. Please try again later.",
                headers={"Retry-After": str(int(window.total_seconds()))},
            )


def _record(
    usage: AIUsage,
    outcome: str,
    result: DraftResult | None,
    listing_id: uuid.UUID | None = None,
) -> None:
    feature = usage.feature
    usage.outcome = outcome
    usage.listing_id = listing_id
    if result is not None:
        usage.model = result.model
        usage.request_id = result.request_id
        usage.input_tokens = result.input_tokens
        usage.output_tokens = result.output_tokens
        usage.cache_read_tokens = result.cache_read_tokens
        usage.cost_usd = result.cost_usd
        usage.latency_ms = result.latency_ms
        log.info(
            "ai.%s outcome=%s model=%s in=%d out=%d cost_usd=%s latency_ms=%d",
            feature,
            outcome,
            result.model,
            result.input_tokens,
            result.output_tokens,
            result.cost_usd,
            result.latency_ms,
        )


def _run_drafter(
    db: Session, usage: AIUsage, drafter: ListingDrafter, request: DraftRequest
) -> DraftResult:
    """Ask Claude for a draft; record and raise on failures and flagged photos."""
    try:
        result = drafter.draft(request)
    except DraftError as exc:
        _record(usage, exc.outcome, exc.result)
        db.commit()
        if exc.outcome == "refused":
            raise ai_error(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "prohibited", PROBLEM_MESSAGES["prohibited"]
            ) from exc
        raise ai_error(status.HTTP_502_BAD_GATEWAY, "ai_error", str(exc)) from exc
    problem = result.draft.problem
    if problem != "none":
        _record(usage, "rejected", result)
        db.commit()
        raise ai_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            problem,
            PROBLEM_MESSAGES.get(problem, PROBLEM_MESSAGES["unclear_photo"]),
        )
    return result


def _cents(usd: int | None) -> int | None:
    if usd is None:
        return None
    return min(max(int(usd), 0) * 100, MAX_PRICE_CENTS)


def _clip(text: str, limit: int, *, single_line: bool = False) -> str | None:
    text = " ".join(text.split()) if single_line else text.strip()
    return text[:limit].rstrip() or None


def build_listing(
    draft: ListingDraft, listing_type: ListingType, profile: Profile, category_ids: dict[str, int]
) -> Listing:
    """Map Claude's draft onto a Listing in DRAFT status, sanitising every field."""
    low, high, suggested = (
        _cents(draft.price_low_usd),
        _cents(draft.price_high_usd),
        _cents(draft.suggested_price_usd),
    )
    if low is not None and high is not None and low > high:
        low, high = high, low
    if suggested is None and low is not None and high is not None:
        suggested = (low + high) // 2
    if listing_type == ListingType.FREE:
        low = high = None
        price = 0
    else:
        price = suggested

    title_en = _clip(draft.title_en, 140, single_line=True)
    title_te = _clip(draft.title_te, 280, single_line=True)
    if title_en is None and title_te is None:
        title_en = "Untitled item"

    try:
        condition = ItemCondition(draft.condition) if draft.condition else None
    except ValueError:
        condition = None

    return Listing(
        owner_id=profile.id,
        listing_type=listing_type,
        status=ListingStatus.DRAFT,
        source_language=Language.EN,
        title_en=title_en,
        title_te=title_te,
        description_en=_clip(draft.description_en, 5000),
        description_te=_clip(draft.description_te, 10000),
        category_id=category_ids.get(draft.category_slug or ""),
        condition=condition,
        price_cents=price,
        ai_price_low_cents=low,
        ai_price_high_cents=high,
        ai_confidence=Decimal(str(round(min(max(draft.confidence, 0.0), 1.0), 3))),
        city=profile.city,
        zip_code=profile.zip_code,
        country=profile.country,
    )


@router.post(
    "/draft-listing",
    response_model=ListingOut,
    status_code=status.HTTP_201_CREATED,
    summary="Draft a bilingual listing from photos",
)
def draft_listing(
    photos: list[UploadFile] = File(..., description="1-5 photos of the item"),
    listing_type: ListingType = Form(ListingType.SELL),
    note: str | None = Form(None, max_length=500, description="Optional details from the seller"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    profile: Profile = Depends(get_current_profile),
    storage: PhotoStorage = Depends(require_storage),
    drafter: ListingDrafter = Depends(get_drafter),
    geocoder: Geocoder = Depends(get_geocoder),
) -> ListingOut:
    """Creates a listing in `draft` status. The seller edits it, then publishes it with
    `PATCH /listings/{id}` and `{"status": "active"}`."""
    if listing_type == ListingType.BUY:
        raise ai_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "unsupported_type",
            "AI drafts are for items you're selling or giving away",
        )
    processed = read_photos(photos, settings, max_count=settings.max_photos_per_listing)
    check_ai_rate_limit(db, profile, settings)

    # Reserve the slot before calling Claude so parallel requests can't exceed the limit.
    usage = AIUsage(profile_id=profile.id, feature=FEATURE, outcome="pending")
    db.add(usage)
    db.commit()

    categories = db.scalars(
        select(Category)
        .where(Category.kind == CategoryKind.MARKETPLACE, Category.is_active.is_(True))
        .order_by(Category.sort_order)
    ).all()
    labels = category_labels(categories)
    request = DraftRequest(
        images=[p.data for p in processed],
        listing_type=listing_type,
        categories=[CategoryChoice(c.slug, labels[c.id]) for c in categories],
        seller_note=note,
        category_fields={
            c.slug: [attributes.describe(a) for a in attributes.definitions(db, c.id)]
            for c in categories
        },
    )

    result = _run_drafter(db, usage, drafter, request)
    draft = result.draft
    listing = build_listing(draft, listing_type, profile, {c.slug: c.id for c in categories})
    listing.attributes = attributes.clean_for(
        db, listing.category_id, {a.key: a.value for a in draft.attributes}
    )
    locate_listing(listing, geocoder)
    db.add(listing)
    db.flush()
    try:
        rows = store_photos(storage, listing, processed)
    except HTTPException:
        db.rollback()
        _record(usage, "error", result)
        db.commit()
        raise
    db.add_all(rows)
    _record(usage, "ok", result, listing_id=listing.id)
    try:
        db.commit()
    except Exception:
        db.rollback()
        storage.delete([r.storage_path for r in rows])
        raise
    return fetch_listing_out(db, listing.id, storage)


# ---------------------------------------------------------------- shops: AI Listing Studio

PRODUCT_FEATURE = "draft_product"


def build_product(draft: ListingDraft, vendor: Vendor, category_ids: dict[str, int]) -> Product:
    """Map Claude's draft onto a shop item in DRAFT status. Prices only come from the owner's
    note (the prompt says so; a range is never used as the price)."""
    title_en = _clip(draft.title_en, 140, single_line=True)
    title_te = _clip(draft.title_te, 280, single_line=True)
    if title_en is None and title_te is None:
        title_en = "Untitled item"
    return Product(
        id=uuid.uuid4(),
        vendor_id=vendor.id,
        kind=ProductKind.PRODUCT,
        status=ProductStatus.DRAFT,
        title_en=title_en,
        title_te=title_te,
        description_en=_clip(draft.description_en, 5000),
        description_te=_clip(draft.description_te, 10000),
        category_id=category_ids.get(draft.category_slug or "") or vendor.category_id,
        price_cents=_cents(draft.suggested_price_usd),
    )


@router.post(
    "/draft-product",
    response_model=ProductDraftOut,
    status_code=status.HTTP_201_CREATED,
    summary="Draft a bilingual shop item from photos",
)
def draft_product(
    vendor_id: uuid.UUID = Form(...),
    photos: list[UploadFile] = File(..., description="1-5 photos of the item"),
    note: str | None = Form(None, max_length=500, description="Optional details from the owner"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    profile: Profile = Depends(get_current_profile),
    storage: PhotoStorage = Depends(require_storage),
    drafter: ListingDrafter = Depends(get_drafter),
) -> ProductDraftOut:
    """Creates a shop item in `draft` status with the photos, details and suggested options.
    The owner reviews it on the item page and publishes it themselves."""
    vendor = _get_editable_vendor(db, vendor_id, profile, VendorPermission.PRODUCTS)
    check_product_room(db, vendor)
    processed = read_photos(photos, settings, max_count=settings.max_photos_per_listing)
    check_ai_rate_limit(db, profile, settings, feature=PRODUCT_FEATURE)

    usage = AIUsage(profile_id=profile.id, feature=PRODUCT_FEATURE, outcome="pending")
    db.add(usage)
    db.commit()

    categories = db.scalars(
        select(Category)
        .where(Category.kind == CategoryKind.SHOP, Category.is_active.is_(True))
        .order_by(Category.sort_order)
    ).all()
    labels = category_labels(categories)
    request = DraftRequest(
        images=[p.data for p in processed],
        listing_type=ListingType.SELL,
        categories=[CategoryChoice(c.slug, labels[c.id]) for c in categories],
        seller_note=note,
        category_fields={
            c.slug: [attributes.describe(a) for a in attributes.definitions(db, c.id)]
            for c in categories
        },
        for_shop=True,
    )
    result = _run_drafter(db, usage, drafter, request)
    draft = result.draft

    product = build_product(draft, vendor, {c.slug: c.id for c in categories})
    product.attributes = attributes.clean_for(
        db, product.category_id, {a.key: a.value for a in draft.attributes}
    )
    suggested = variants.suggest(db, product, {o.key: o.values for o in draft.options})
    db.add(product)
    db.flush()
    try:
        uploaded = upload_photos(storage, f"vendors/{vendor.id}/{product.id}", processed)
    except HTTPException:
        db.rollback()
        _record(usage, "error", result)
        db.commit()
        raise
    rows = [
        ProductImage(
            id=image_id,
            product_id=product.id,
            storage_path=path,
            content_type=photo.content_type,
            width=photo.width,
            height=photo.height,
            size_bytes=photo.size_bytes,
            position=i,
        )
        for i, (image_id, path, photo) in enumerate(uploaded)
    ]
    db.add_all(rows)
    _record(usage, "ok", result)
    try:
        db.commit()
    except Exception:
        db.rollback()
        storage.delete([r.storage_path for r in rows])
        raise
    db.expire_all()
    saved = db.get(Product, product.id)
    assert saved is not None
    return ProductDraftOut(
        product=render_products([saved], storage, private=True, db=db)[0],
        suggested_options=suggested,
    )
