"""Vendor marketplace: storefronts small businesses run themselves (their own CMS).

- A member signs up a storefront; it waits for a moderator before it goes public.
- Members (owner, staff) manage the storefront, products and ads, and answer inquiries.
- Shoppers browse products across all active storefronts and send inquiries. Payment happens
  between buyer and vendor for now; in-app checkout comes later (docs/VENDOR_MARKETPLACE.md).
"""

import contextlib
import io
import logging
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import Any

import segno
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from geoalchemy2 import Geography, Geometry
from geoalchemy2.elements import WKTElement
from sqlalchemy import (
    ColumnElement,
    Float,
    Numeric,
    Select,
    case,
    cast,
    func,
    literal_column,
    or_,
    select,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import (
    get_current_profile,
    get_geocoder,
    get_mailer,
    get_optional_user,
    get_storage,
    require_staff,
    require_storage,
)
from app.api.photos import read_photos, upload_photos
from app.core.config import Settings, get_settings
from app.core.plans import effective_plan
from app.core.security import AuthUser
from app.db.session import get_db
from app.models import (
    Boost,
    Business,
    Category,
    Conversation,
    Inquiry,
    Product,
    ProductImage,
    Profile,
    Vendor,
)
from app.models.enums import (
    CategoryKind,
    InquiryKind,
    InquiryStatus,
    ProductKind,
    ProductStatus,
    UserRole,
    VendorPermission,
    VendorRole,
    VendorStatus,
)
from app.models.vendor import VendorFollow, VendorMember
from app.schemas.common import GeoPoint, Page
from app.schemas.vendor import (
    CONTACT_MISSING,
    FollowOut,
    GenerateVariantsIn,
    HubOverviewOut,
    InquiryCreate,
    InquiryOut,
    InquiryUpdate,
    ProductCreate,
    ProductImageOut,
    ProductModeration,
    ProductOut,
    ProductUpdate,
    VariantOut,
    VariantsIn,
    VendorCreate,
    VendorOut,
    VendorReview,
    VendorSummaryOut,
    VendorUpdate,
    slugify,
)
from app.services import attributes, hub, variants
from app.services.geocode import (
    AddressNotFound,
    AddressQuery,
    Geocoder,
    GeocoderUnavailable,
    point_lat_lng,
)
from app.services.mailer import Mailer
from app.services.notify import notify
from app.services.storage import PhotoStorage
from app.services.vendor_plans import boosted, get_subscription, record_view, require_room

log = logging.getLogger(__name__)

vendors = APIRouter(prefix="/vendors", tags=["vendors"])
products = APIRouter(prefix="/products", tags=["vendors"])
inquiries = APIRouter(prefix="/inquiries", tags=["vendors"])
routers = (vendors, products, inquiries)

STAFF = (UserRole.MODERATOR, UserRole.ADMIN)
MAX_VENDORS_PER_USER = 3
MAX_PRODUCTS_PER_VENDOR = 1000
MAX_INQUIRIES_PER_HOUR = 20
# Statuses a vendor's members see in their dashboard (deleted products are gone for them).
DASHBOARD_STATUSES = (
    ProductStatus.DRAFT,
    ProductStatus.ACTIVE,
    ProductStatus.HIDDEN,
    ProductStatus.SOLD_OUT,
    ProductStatus.TAKEN_DOWN,
)
# What shoppers can open: sold-out items stay visible ("Sold out") so shared links still work.
PUBLIC_PRODUCT_STATUSES = (ProductStatus.ACTIVE, ProductStatus.SOLD_OUT)
ADDRESS_FIELDS = ("address_line1", "address_line2", "city", "region", "zip_code", "country")
# Shops that hide their exact address show on the map rounded to 2 decimals (about 1 km).
FUZZ_PRECISION = 2
ADDRESS_NOT_FOUND = "We couldn't find that address. Check the street, city and postcode."
GEOCODER_DOWN = "Address check isn't available right now. Please try again in a minute."
ADDRESS_REQUIRED = "Add your shop's street address so buyers can find you on the map"


# ---------------------------------------------------------------- helpers


def _is_staff(profile: Profile | None) -> bool:
    return profile is not None and profile.role in STAFF


def _role(vendor: Vendor, profile: Profile | None) -> VendorRole | None:
    if profile is None:
        return None
    return next((m.role for m in vendor.members if m.profile_id == profile.id), None)


def _can_edit(vendor: Vendor, profile: Profile | None) -> bool:
    return _role(vendor, profile) is not None or _is_staff(profile)


def _viewer(db: Session, user: AuthUser | None) -> Profile | None:
    return db.get(Profile, user.id) if user else None


def _sign(storage: PhotoStorage | None, paths: Iterable[str | None]) -> dict[str, str]:
    wanted = [p for p in paths if p]
    return storage.signed_urls(wanted) if storage is not None and wanted else {}


def _vendor_paths(vendor: Vendor) -> list[str | None]:
    return [vendor.logo_path, vendor.banner_path]


def _vendor_point(vendor: Vendor, *, exact: bool = False) -> GeoPoint | None:
    """The shop's map pin; rounded to about 1 km unless it shows its exact address (or `exact`)."""
    point = point_lat_lng(vendor.location)
    if point is None:
        return None
    lat, lng = point
    if not (exact or vendor.show_exact_address):
        lat, lng = round(lat, FUZZ_PRECISION), round(lng, FUZZ_PRECISION)
    return GeoPoint(lat=lat, lng=lng)


def vendor_public_lat_lng() -> tuple[ColumnElement[float], ColumnElement[float]]:
    """SQL for the pin buyers see: (lat, lng), rounded when the shop hides its exact address.

    Distance and map-box filters use these, so they can't be used to pin down a hidden address.
    """
    geom = cast(Vendor.location, Geometry(geometry_type=None))

    def public(coord: ColumnElement[float]) -> ColumnElement[float]:
        fuzzed = cast(func.round(cast(coord, Numeric), FUZZ_PRECISION), Float)
        return case((Vendor.show_exact_address.is_(True), coord), else_=fuzzed)

    return public(func.ST_Y(geom)), public(func.ST_X(geom))


def vendor_public_point() -> ColumnElement[Any]:
    lat, lng = vendor_public_lat_lng()
    return cast(func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326), Geography)


def _summary(vendor: Vendor, urls: dict[str, str]) -> VendorSummaryOut:
    return VendorSummaryOut(
        id=vendor.id,
        slug=vendor.slug,
        name=vendor.name,
        name_te=vendor.name_te,
        city=vendor.city,
        country=vendor.country,
        is_verified=vendor.is_verified,
        logo_url=urls.get(vendor.logo_path or ""),
        location=_vendor_point(vendor),
    )


def _follower_count(db: Session, vendor_id: uuid.UUID) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(VendorFollow)
            .where(VendorFollow.vendor_id == vendor_id)
        )
        or 0
    )


def _is_following(db: Session, vendor_id: uuid.UUID, profile_id: uuid.UUID) -> bool:
    return db.get(VendorFollow, (vendor_id, profile_id)) is not None


MAX_FOLLOWER_ALERTS = 5000


def _tell_followers(db: Session, product: Product) -> None:
    """In-app alert to the shop's followers when an item goes live. Unread alerts from the same
    shop merge into one ("3 new items"), and there's no email, so a busy shop never floods
    anyone. The caller commits."""
    vendor = product.vendor
    if vendor.status != VendorStatus.ACTIVE or product.plan_hidden:
        return
    followers = db.scalars(
        select(VendorFollow.profile_id)
        .where(VendorFollow.vendor_id == vendor.id)
        .limit(MAX_FOLLOWER_ALERTS)
    ).all()
    title = product.title_en or product.title_te or ""
    for profile_id in followers:
        notify(
            db,
            profile_id,
            kind="shop_new_item",
            title=f"New from {vendor.name}: {title}",
            link=f"/marketplace/{vendor.slug}/{product.id}",
            data={"vendor_id": str(vendor.id), "product_id": str(product.id)},
            dedupe_key=f"shop-items:{vendor.id}",
        )


def _vendor_out(
    db: Session,
    vendor: Vendor,
    viewer: Profile | None,
    storage: PhotoStorage | None,
) -> VendorOut:
    urls = _sign(storage, _vendor_paths(vendor))
    can_edit = _can_edit(vendor, viewer)
    count_statuses = DASHBOARD_STATUSES if can_edit else PUBLIC_PRODUCT_STATUSES
    count_stmt = (
        select(func.count())
        .select_from(Product)
        .where(Product.vendor_id == vendor.id, Product.status.in_(count_statuses))
    )
    if not can_edit:
        count_stmt = count_stmt.where(Product.plan_hidden.is_(False))
    product_count = db.scalar(count_stmt)
    show_street = vendor.show_exact_address or can_edit
    out = VendorOut(
        **_summary(vendor, urls).model_dump(),
        status=vendor.status,
        category=vendor.category,  # type: ignore[arg-type]
        tagline=vendor.tagline,
        about_en=vendor.about_en,
        about_te=vendor.about_te,
        phone=vendor.phone,
        whatsapp=vendor.whatsapp,
        email=vendor.email,
        website=vendor.website,
        instagram=vendor.instagram,
        facebook=vendor.facebook,
        address_line1=vendor.address_line1 if show_street else None,
        address_line2=vendor.address_line2 if show_street else None,
        region=vendor.region,
        zip_code=vendor.zip_code,
        formatted_address=vendor.formatted_address if show_street else None,
        show_exact_address=vendor.show_exact_address,
        address_verified=vendor.address_verified_at is not None,
        service_area=vendor.service_area,
        offers_pickup=vendor.offers_pickup,
        offers_delivery=vendor.offers_delivery,
        offers_shipping=vendor.offers_shipping,
        policies=vendor.policies,
        hours=vendor.hours,
        hours_note=vendor.hours_note,
        business_id=vendor.business_id,
        banner_url=urls.get(vendor.banner_path or ""),
        follower_count=_follower_count(db, vendor.id),
        following=_is_following(db, vendor.id, viewer.id) if viewer is not None else None,
        product_count=product_count or 0,
        plan=effective_plan(get_subscription(db, vendor.id), get_settings()),
        created_at=vendor.created_at,
    )
    if can_edit:
        out.can_edit = True
        out.location = _vendor_point(vendor, exact=True)
        out.my_role = _role(vendor, viewer)
        out.review_note = vendor.review_note
        out.new_inquiries = (
            db.scalar(
                select(func.count())
                .select_from(Inquiry)
                .where(Inquiry.vendor_id == vendor.id, Inquiry.status == InquiryStatus.NEW)
            )
            or 0
        )
        role = out.my_role
        if role is not None and get_settings().inbox_enabled_for(vendor.slug):
            out.inbox_enabled = True
            out.inbox_unread = int(
                db.scalar(
                    select(func.coalesce(func.sum(Conversation.unread_count), 0)).where(
                        Conversation.vendor_id == vendor.id
                    )
                )
                or 0
            )
    return out


def _featured_ids(db: Session, ids: list[uuid.UUID]) -> set[uuid.UUID]:
    if not ids:
        return set()
    now = datetime.now(UTC)
    return set(
        db.scalars(
            select(Boost.product_id).where(
                Boost.product_id.in_(ids), Boost.starts_at <= now, Boost.ends_at > now
            )
        )
    )


def render_products(
    products_: Sequence[Product],
    storage: PhotoStorage | None,
    *,
    private: bool = False,
    db: Session | None = None,
) -> list[ProductOut]:
    """API objects for products, signing every photo URL in one storage call."""
    featured = _featured_ids(db, [p.id for p in products_]) if db is not None else set()
    paths: list[str | None] = []
    for p in products_:
        paths += [img.storage_path for img in p.images]
        paths.append(p.vendor.logo_path)
    urls = _sign(storage, paths)
    out = []
    for p in products_:
        item = ProductOut(
            id=p.id,
            kind=p.kind,
            status=p.status,
            sale_mode=p.sale_mode,
            title_en=p.title_en,
            title_te=p.title_te,
            description_en=p.description_en,
            description_te=p.description_te,
            price_cents=p.price_cents,
            compare_at_cents=p.compare_at_cents,
            currency=p.currency,
            price_unit=p.price_unit,
            min_order_qty=p.min_order_qty,
            stock_qty=p.stock_qty,
            is_vegetarian=p.is_vegetarian,
            attributes=p.attributes or {},
            position=p.position,
            category=p.category,  # type: ignore[arg-type]
            vendor=_summary(p.vendor, urls),
            images=[
                ProductImageOut(
                    id=img.id, url=urls[img.storage_path], width=img.width, height=img.height
                )
                for img in p.images
                if img.storage_path in urls
            ],
            variants=[
                VariantOut(
                    id=v.id,
                    options=v.options or {},
                    label=v.label,
                    sku=v.sku,
                    price_cents=v.price_cents,
                    compare_at_cents=v.compare_at_cents,
                    stock_qty=v.stock_qty,
                    is_active=v.is_active,
                    barcode=v.barcode if private else None,
                    cost_cents=v.cost_cents if private else None,
                )
                for v in p.variants
                if private or v.is_active
            ],
            review_note=p.review_note if private else None,
            is_featured=p.id in featured,
            plan_hidden=p.plan_hidden if private else False,
            created_at=p.created_at,
            updated_at=p.updated_at,
        )
        out.append(item)
    return out


def _inquiry_out(inquiry: Inquiry, urls: dict[str, str], *, for_vendor: bool) -> InquiryOut:
    product = inquiry.product
    return InquiryOut(
        id=inquiry.id,
        kind=inquiry.kind,
        status=inquiry.status,
        message=inquiry.message,
        quantity=inquiry.quantity,
        event_date=inquiry.event_date,
        guest_count=inquiry.guest_count,
        budget_cents=inquiry.budget_cents,
        contact_name=inquiry.contact_name,
        contact_phone=inquiry.contact_phone,
        contact_email=inquiry.contact_email,
        vendor_note=inquiry.vendor_note if for_vendor else None,
        product=(
            {"id": product.id, "title_en": product.title_en, "title_te": product.title_te}
            if product
            else None
        ),  # type: ignore[arg-type]
        vendor=_summary(inquiry.vendor, urls),
        created_at=inquiry.created_at,
    )


def _get_vendor(db: Session, vendor_id: uuid.UUID) -> Vendor:
    vendor = db.get(Vendor, vendor_id)
    if vendor is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Shop not found")
    return vendor


def _get_editable_vendor(
    db: Session,
    vendor_id: uuid.UUID,
    profile: Profile,
    need: VendorPermission | None = None,
) -> Vendor:
    """The shop, if this person runs it. `need`: what a staff member must be allowed to do
    (owners and platform staff can do everything)."""
    vendor = _get_vendor(db, vendor_id)
    if not _can_edit(vendor, profile):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You don't manage this shop")
    if need is not None and not _is_staff(profile):
        member = next((m for m in vendor.members if m.profile_id == profile.id), None)
        if member is not None and not member.can(need):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "permission",
                    "message": "Ask the shop owner for access to this part of the shop",
                    "permission": need.value,
                },
            )
    if vendor.status == VendorStatus.SUSPENDED and not _is_staff(profile):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This shop is suspended")
    return vendor


def _get_product(db: Session, product_id: uuid.UUID) -> Product:
    product = db.get(Product, product_id)
    if product is None or product.status == ProductStatus.REMOVED:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
    return product


def _get_editable_product(db: Session, product_id: uuid.UUID, profile: Profile) -> Product:
    product = _get_product(db, product_id)
    _get_editable_vendor(db, product.vendor_id, profile, VendorPermission.PRODUCTS)
    return product


def _validate_shop_category(db: Session, category_id: int | None) -> None:
    if category_id is None:
        return
    category = db.get(Category, category_id)
    if category is None or category.kind != CategoryKind.SHOP:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown shop category")


def _slug_taken(db: Session, slug: str, exclude: uuid.UUID | None = None) -> bool:
    stmt = select(Vendor.id).where(Vendor.slug == slug)
    if exclude is not None:
        stmt = stmt.where(Vendor.id != exclude)
    return db.scalar(stmt) is not None


def _free_slug(db: Session, name: str) -> str:
    base = slugify(name)
    if len(base) < 3:
        base = f"{base}-shop".strip("-")
    slug, n = base, 2
    while _slug_taken(db, slug):
        slug = f"{base[:56]}-{n}"
        n += 1
    return slug


def _like(term: str) -> str:
    escaped = term.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _locate(vendor: Vendor, geocoder: Geocoder) -> None:
    """Find the shop's address on the map; 422 when it can't be found.

    Keeps what the vendor typed, filling in a blank region or postcode from the match.
    Without a street, city and country the shop has no pin (update_vendor then asks for one).
    """
    if not (vendor.address_line1 and vendor.city and vendor.country):
        vendor.location = None
        vendor.formatted_address = None
        vendor.address_verified_at = None
        return
    query = AddressQuery(
        line1=vendor.address_line1,
        line2=vendor.address_line2,
        city=vendor.city,
        region=vendor.region,
        postcode=vendor.zip_code,
        country=vendor.country,
    )
    try:
        found = geocoder.geocode(query)
    except AddressNotFound as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, ADDRESS_NOT_FOUND) from exc
    except GeocoderUnavailable as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, GEOCODER_DOWN) from exc
    vendor.location = WKTElement(f"POINT({found.lng} {found.lat})", srid=4326)
    vendor.formatted_address = (found.formatted or "")[:300] or None
    vendor.address_verified_at = datetime.now(UTC)
    if not vendor.region and found.region:
        vendor.region = found.region[:80]
    if not vendor.zip_code and found.postcode:
        vendor.zip_code = found.postcode[:16]
    if found.country_code and len(found.country_code) == 2:
        vendor.country = found.country_code


def vendor_text_match(q: str) -> ColumnElement[bool]:
    """The shop search filter: English full text, or the name (either language) by substring."""
    tsquery = func.websearch_to_tsquery(literal_column("'english'::regconfig"), q)
    pattern = _like(q)
    return or_(
        Vendor.search_vector.op("@@")(tsquery),
        Vendor.name.ilike(pattern, escape="\\"),
        Vendor.name_te.ilike(pattern, escape="\\"),
    )


def _check_contact(vendor: Vendor) -> None:
    v = vendor
    if not any((v.phone, v.whatsapp, v.email, v.instagram, v.facebook, v.website)):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, CONTACT_MISSING)


# ---------------------------------------------------------------- storefronts


@vendors.get("", response_model=Page[VendorSummaryOut])
def list_vendors(
    db: Session = Depends(get_db),
    storage: PhotoStorage | None = Depends(get_storage),
    q: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, description="Shop category slug"),
    city: str | None = Query(default=None, max_length=80),
    country: str | None = Query(default=None, pattern="^[A-Za-z]{2}$"),
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    radius_km: float | None = Query(default=None, gt=0, le=200),
    limit: int = Query(default=24, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> Page[VendorSummaryOut]:
    if (lat is None) != (lng is None):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Provide both lat and lng")
    if radius_km and lat is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Provide lat and lng with radius_km"
        )
    stmt = select(Vendor).where(Vendor.status == VendorStatus.ACTIVE)
    if country:
        stmt = stmt.where(Vendor.country == country.upper())
    origin = None
    if lat is not None and lng is not None:
        origin = cast(WKTElement(f"POINT({lng} {lat})", srid=4326), Geography)
        if radius_km:
            stmt = stmt.where(
                # Indexed pre-filter on the stored point, then the exact test on the public pin.
                func.ST_DWithin(Vendor.location, origin, (radius_km + 2) * 1000),
                func.ST_DWithin(vendor_public_point(), origin, radius_km * 1000),
            )
    if category:
        stmt = stmt.join(Category, Vendor.category_id == Category.id).where(
            Category.slug == category
        )
    if city and city.strip():
        pattern = _like(city)
        stmt = stmt.where(
            or_(
                Vendor.city.ilike(pattern, escape="\\"),
                Vendor.service_area.ilike(pattern, escape="\\"),
            )
        )
    if q and q.strip():
        stmt = stmt.where(vendor_text_match(q))
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    if origin is not None:
        stmt = stmt.order_by(func.ST_Distance(vendor_public_point(), origin).asc().nulls_last())
    stmt = stmt.order_by(Vendor.is_verified.desc(), func.lower(Vendor.name))
    rows = db.scalars(stmt.limit(limit).offset(offset)).unique().all()
    urls = _sign(storage, [v.logo_path for v in rows])
    return Page(items=[_summary(v, urls) for v in rows], total=total, limit=limit, offset=offset)


@vendors.get("/mine", response_model=list[VendorOut])
def my_vendors(
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    storage: PhotoStorage | None = Depends(get_storage),
) -> list[VendorOut]:
    rows = db.scalars(
        select(Vendor)
        .join(VendorMember, VendorMember.vendor_id == Vendor.id)
        .where(VendorMember.profile_id == profile.id)
        .order_by(Vendor.created_at)
    ).unique()
    return [_vendor_out(db, v, profile, storage) for v in rows]


@vendors.get("/following", response_model=list[VendorSummaryOut])
def followed_vendors(
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    storage: PhotoStorage | None = Depends(get_storage),
) -> list[VendorSummaryOut]:
    """Shops the signed-in member follows (active ones), most recently followed first."""
    rows = db.scalars(
        select(Vendor)
        .join(VendorFollow, VendorFollow.vendor_id == Vendor.id)
        .where(VendorFollow.profile_id == profile.id, Vendor.status == VendorStatus.ACTIVE)
        .order_by(VendorFollow.created_at.desc())
        .limit(200)
    ).unique()
    vendors_ = list(rows)
    urls = _sign(storage, [p for v in vendors_ for p in _vendor_paths(v)])
    return [_summary(v, urls) for v in vendors_]


@vendors.get("/review-queue", response_model=list[VendorOut])
def vendor_review_queue(
    db: Session = Depends(get_db),
    profile: Profile = Depends(require_staff),
    storage: PhotoStorage | None = Depends(get_storage),
) -> list[VendorOut]:
    rows = db.scalars(
        select(Vendor)
        .where(Vendor.status == VendorStatus.PENDING_REVIEW)
        .order_by(Vendor.created_at)
    ).unique()
    return [_vendor_out(db, v, profile, storage) for v in rows]


@vendors.get("/{slug}", response_model=VendorOut)
def get_vendor(
    slug: str,
    db: Session = Depends(get_db),
    user: AuthUser | None = Depends(get_optional_user),
    storage: PhotoStorage | None = Depends(get_storage),
    track: bool = Query(default=False, description="Count a page view (the storefront page)"),
) -> VendorOut:
    vendor = db.scalars(select(Vendor).where(Vendor.slug == slug.lower())).first()
    viewer = _viewer(db, user)
    if vendor is None or (vendor.status != VendorStatus.ACTIVE and not _can_edit(vendor, viewer)):
        # Shops waiting for review (or rejected / suspended) are visible to members and staff.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Shop not found")
    if track and vendor.status == VendorStatus.ACTIVE and not _can_edit(vendor, viewer):
        record_view(db, vendor.id)
        db.commit()
    return _vendor_out(db, vendor, viewer, storage)


@vendors.post("", response_model=VendorOut, status_code=status.HTTP_201_CREATED)
def create_vendor(
    payload: VendorCreate,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    storage: PhotoStorage | None = Depends(get_storage),
    geocoder: Geocoder = Depends(get_geocoder),
) -> VendorOut:
    _validate_shop_category(db, payload.category_id)
    owned = db.scalar(
        select(func.count())
        .select_from(VendorMember)
        .where(VendorMember.profile_id == profile.id, VendorMember.role == VendorRole.OWNER)
    )
    if (owned or 0) >= MAX_VENDORS_PER_USER and not _is_staff(profile):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "You already have the most shops one account can run"
        )
    if payload.business_id is not None:
        business = db.get(Business, payload.business_id)
        if business is None or (business.submitted_by_id != profile.id and not _is_staff(profile)):
            # Claiming someone else's directory entry needs a moderator (claim flow, later).
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You can't link this directory entry")
        if db.scalar(select(Vendor.id).where(Vendor.business_id == business.id)):
            raise HTTPException(status.HTTP_409_CONFLICT, "This business already has a shop")
    if payload.slug and _slug_taken(db, payload.slug):
        raise HTTPException(status.HTTP_409_CONFLICT, "That shop address is taken")

    data = payload.model_dump(exclude={"slug"}, exclude_none=True)
    vendor = Vendor(**data, slug=payload.slug or _free_slug(db, payload.name))
    _locate(vendor, geocoder)
    vendor.members.append(VendorMember(profile_id=profile.id, role=VendorRole.OWNER))
    if _is_staff(profile):
        vendor.status = VendorStatus.ACTIVE
        vendor.reviewed_at = datetime.now(UTC)
    db.add(vendor)
    db.commit()
    db.refresh(vendor)
    log.info("vendor.created id=%s slug=%s", vendor.id, vendor.slug)
    return _vendor_out(db, vendor, profile, storage)


@vendors.patch("/{vendor_id}", response_model=VendorOut)
def update_vendor(
    vendor_id: uuid.UUID,
    payload: VendorUpdate,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    storage: PhotoStorage | None = Depends(get_storage),
    geocoder: Geocoder = Depends(get_geocoder),
) -> VendorOut:
    vendor = _get_editable_vendor(db, vendor_id, profile, VendorPermission.ADMIN)
    changes = payload.model_dump(exclude_unset=True)
    if "name" in changes and not changes["name"]:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A shop name is required")
    if "category_id" in changes:
        if changes["category_id"] is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Pick a shop category")
        _validate_shop_category(db, changes["category_id"])
    if "slug" in changes:
        if not changes["slug"]:
            changes.pop("slug")
        elif _slug_taken(db, changes["slug"], exclude=vendor.id):
            raise HTTPException(status.HTTP_409_CONFLICT, "That shop address is taken")
    for flag in ("offers_pickup", "offers_delivery", "offers_shipping", "show_exact_address"):
        if flag in changes and changes[flag] is None:
            changes.pop(flag)
    moved = any(k in changes and changes[k] != getattr(vendor, k) for k in ADDRESS_FIELDS)
    for key, value in changes.items():
        setattr(vendor, key, value)
    _check_contact(vendor)
    if moved:
        _locate(vendor, geocoder)
    if vendor.location is None and not _is_staff(profile):
        # Shops from before addresses were required add one on their next edit.
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, ADDRESS_REQUIRED)
    if vendor.status == VendorStatus.REJECTED and not _is_staff(profile):
        vendor.status = VendorStatus.PENDING_REVIEW  # edited after rejection: resubmit
    db.commit()
    db.refresh(vendor)
    return _vendor_out(db, vendor, profile, storage)


@vendors.post("/{vendor_id}/review", response_model=VendorOut)
def review_vendor(
    vendor_id: uuid.UUID,
    payload: VendorReview,
    db: Session = Depends(get_db),
    profile: Profile = Depends(require_staff),
    storage: PhotoStorage | None = Depends(get_storage),
) -> VendorOut:
    vendor = _get_vendor(db, vendor_id)
    if payload.action == "approve":
        vendor.status = VendorStatus.ACTIVE
        vendor.review_note = None
    elif payload.action == "reject":
        vendor.status = VendorStatus.REJECTED
        vendor.review_note = payload.note
    else:
        vendor.status = VendorStatus.SUSPENDED
        vendor.review_note = payload.note
    if payload.is_verified is not None:
        vendor.is_verified = payload.is_verified
    vendor.reviewed_at = datetime.now(UTC)
    db.commit()
    db.refresh(vendor)
    log.info("vendor.review id=%s action=%s by=%s", vendor.id, payload.action, profile.id)
    return _vendor_out(db, vendor, profile, storage)


def _replace_vendor_photo(
    db: Session,
    vendor: Vendor,
    photo: UploadFile,
    settings: Settings,
    storage: PhotoStorage,
    field: str,
) -> None:
    processed = read_photos([photo], settings, max_count=1)
    [(_, path, _)] = upload_photos(
        storage, f"vendors/{vendor.id}/{field.removesuffix('_path')}", processed
    )
    old = getattr(vendor, field)
    setattr(vendor, field, path)
    try:
        db.commit()
    except Exception:
        db.rollback()
        storage.delete([path])
        raise
    if old:
        storage.delete([old])


@vendors.post("/{vendor_id}/logo", response_model=VendorOut)
def upload_logo(
    vendor_id: uuid.UUID,
    photo: UploadFile = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    profile: Profile = Depends(get_current_profile),
    storage: PhotoStorage = Depends(require_storage),
) -> VendorOut:
    vendor = _get_editable_vendor(db, vendor_id, profile, VendorPermission.ADMIN)
    _replace_vendor_photo(db, vendor, photo, settings, storage, "logo_path")
    db.refresh(vendor)
    return _vendor_out(db, vendor, profile, storage)


@vendors.post("/{vendor_id}/banner", response_model=VendorOut)
def upload_banner(
    vendor_id: uuid.UUID,
    photo: UploadFile = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    profile: Profile = Depends(get_current_profile),
    storage: PhotoStorage = Depends(require_storage),
) -> VendorOut:
    vendor = _get_editable_vendor(db, vendor_id, profile, VendorPermission.ADMIN)
    _replace_vendor_photo(db, vendor, photo, settings, storage, "banner_path")
    db.refresh(vendor)
    return _vendor_out(db, vendor, profile, storage)


# ---------------------------------------------------------------- products (vendor side)


@vendors.get("/{vendor_id}/hub", response_model=HubOverviewOut)
def vendor_hub(
    vendor_id: uuid.UUID,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
) -> HubOverviewOut:
    """Business Hub overview: catalogue, messages and storefront numbers with tips. Staff see
    only the sections their permissions cover."""
    vendor = _get_editable_vendor(db, vendor_id, profile)
    member = next((m for m in vendor.members if m.profile_id == profile.id), None)
    if _is_staff(profile) or member is None or member.role == VendorRole.OWNER:
        allowed = set(VendorPermission)
    else:
        allowed = {p for p in VendorPermission if member.can(p)}
    data = hub.overview(db, vendor, allowed)
    return HubOverviewOut.model_validate(asdict(data))


@vendors.get("/{vendor_id}/products", response_model=list[ProductOut])
def vendor_products(
    vendor_id: uuid.UUID,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    storage: PhotoStorage | None = Depends(get_storage),
) -> list[ProductOut]:
    """Everything in the shop, drafts and hidden items included (for the dashboard)."""
    vendor = _get_editable_vendor(db, vendor_id, profile, VendorPermission.PRODUCTS)
    rows = db.scalars(
        select(Product)
        .where(Product.vendor_id == vendor.id, Product.status.in_(DASHBOARD_STATUSES))
        .order_by(Product.position, Product.created_at.desc())
    ).unique()
    return render_products(list(rows), storage, private=True, db=db)


def check_product_room(db: Session, vendor: Vendor) -> None:
    """Hard cap on items per shop (drafts included), separate from the plan's public limit."""
    count = db.scalar(
        select(func.count())
        .select_from(Product)
        .where(Product.vendor_id == vendor.id, Product.status != ProductStatus.REMOVED)
    )
    if (count or 0) >= MAX_PRODUCTS_PER_VENDOR:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "This shop has too many items")


def _check_publishable(product: Product) -> None:
    if not (product.title_en or product.title_te):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A title is required")
    if (
        product.compare_at_cents is not None
        and product.price_cents is not None
        and product.compare_at_cents <= product.price_cents
    ):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "The 'was' price must be higher than the price",
        )


@vendors.post(
    "/{vendor_id}/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED
)
def create_product(
    vendor_id: uuid.UUID,
    payload: ProductCreate,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    storage: PhotoStorage | None = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> ProductOut:
    vendor = _get_editable_vendor(db, vendor_id, profile, VendorPermission.PRODUCTS)
    _validate_shop_category(db, payload.category_id)
    check_product_room(db, vendor)
    data = payload.model_dump(exclude_none=True, exclude={"status"})
    product = Product(
        **data,
        vendor_id=vendor.id,
        status=ProductStatus(payload.status),
    )
    if product.category_id is None:
        product.category_id = vendor.category_id
    product.attributes = attributes.clean_for(db, product.category_id, payload.attributes)
    _check_publishable(product)
    if product.status in PUBLIC_PRODUCT_STATUSES:
        require_room(db, vendor.id, settings, product)
    db.add(product)
    db.flush()
    if product.status == ProductStatus.ACTIVE:
        db.refresh(product)
        _tell_followers(db, product)
    db.commit()
    db.refresh(product)
    return render_products([product], storage, private=True)[0]


# ---------------------------------------------------------------- inquiries (vendor side)


@vendors.get("/{vendor_id}/inquiries", response_model=list[InquiryOut])
def vendor_inquiries(
    vendor_id: uuid.UUID,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    storage: PhotoStorage | None = Depends(get_storage),
    status_: InquiryStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=200),
) -> list[InquiryOut]:
    vendor = _get_editable_vendor(db, vendor_id, profile, VendorPermission.INQUIRIES)
    stmt = select(Inquiry).where(Inquiry.vendor_id == vendor.id)
    if status_ is not None:
        stmt = stmt.where(Inquiry.status == status_)
    rows = db.scalars(stmt.order_by(Inquiry.created_at.desc()).limit(limit)).unique().all()
    urls = _sign(storage, _vendor_paths(vendor))
    return [_inquiry_out(i, urls, for_vendor=True) for i in rows]


@vendors.post(
    "/{vendor_id}/inquiries", response_model=InquiryOut, status_code=status.HTTP_201_CREATED
)
def send_inquiry(
    vendor_id: uuid.UUID,
    payload: InquiryCreate,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    storage: PhotoStorage | None = Depends(get_storage),
    mailer: Mailer | None = Depends(get_mailer),
    settings: Settings = Depends(get_settings),
) -> InquiryOut:
    vendor = _get_vendor(db, vendor_id)
    if vendor.status != VendorStatus.ACTIVE:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Shop not found")
    if payload.product_id is not None:
        product = db.get(Product, payload.product_id)
        if (
            product is None
            or product.vendor_id != vendor.id
            or product.status not in PUBLIC_PRODUCT_STATUSES
            or product.plan_hidden
        ):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
    since = datetime.now(UTC) - timedelta(hours=1)
    recent = db.scalar(
        select(func.count())
        .select_from(Inquiry)
        .where(Inquiry.buyer_id == profile.id, Inquiry.created_at >= since)
    )
    if (recent or 0) >= MAX_INQUIRIES_PER_HOUR:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "You've sent a lot of messages. Try again later."
        )
    data = payload.model_dump()
    # Default the reply-to details to the buyer's profile.
    data["contact_name"] = data["contact_name"] or profile.display_name
    data["contact_phone"] = data["contact_phone"] or profile.phone
    data["contact_email"] = data["contact_email"] or profile.email
    inquiry = Inquiry(**data, vendor_id=vendor.id, buyer_id=profile.id)
    db.add(inquiry)
    db.commit()
    db.refresh(inquiry)
    log.info("inquiry.created vendor=%s kind=%s", vendor.id, inquiry.kind)
    if mailer is not None:
        email = _inquiry_email(db, vendor, inquiry, settings)
        if email is not None:
            background.add_task(mailer.send, **email)
    return _inquiry_out(inquiry, _sign(storage, _vendor_paths(vendor)), for_vendor=False)


_KIND_LABEL = {
    InquiryKind.QUESTION: "question",
    InquiryKind.ORDER: "order request",
    InquiryKind.CATERING: "catering request",
}


def _inquiry_email(
    db: Session, vendor: Vendor, inquiry: Inquiry, settings: Settings
) -> dict[str, object] | None:
    """The email telling a shop about a new message: to the shop's email and its managers."""
    member_ids = [m.profile_id for m in vendor.members]
    emails = [vendor.email] + list(
        db.scalars(select(Profile.email).where(Profile.id.in_(member_ids))) if member_ids else []
    )
    to = list(dict.fromkeys(e.strip().lower() for e in emails if e and e.strip()))
    if not to:
        return None
    product = db.get(Product, inquiry.product_id) if inquiry.product_id else None
    item = (product.title_en or product.title_te) if product else None
    kind = _KIND_LABEL.get(inquiry.kind, "message")
    lines = [f"You have a new {kind} on AskMitra" + (f" about {item}." if item else "."), ""]
    lines += [inquiry.message.strip(), ""]
    details = [
        ("Quantity", inquiry.quantity),
        ("Event date", inquiry.event_date),
        ("Guests", inquiry.guest_count),
        ("Budget", f"${inquiry.budget_cents / 100:,.2f}" if inquiry.budget_cents else None),
        ("From", inquiry.contact_name),
        ("Phone", inquiry.contact_phone),
        ("Email", inquiry.contact_email),
    ]
    lines += [f"{label}: {value}" for label, value in details if value]
    site = settings.site_url.rstrip("/")
    lines += ["", f"Reply on AskMitra: {site}/vendor/inquiries"]
    if inquiry.contact_email:
        lines.append("Or reply to this email to write to the customer directly.")
    return {
        "to": to,
        "subject": f"New {kind} for {vendor.name}" + (f": {item}" if item else ""),
        "text": "\n".join(lines),
        "reply_to": inquiry.contact_email,
    }


# ---------------------------------------------------------------- products (public + edit)


def _product_query() -> Select[tuple[Product]]:
    return (
        select(Product)
        .join(Vendor, Product.vendor_id == Vendor.id)
        .where(
            Product.status == ProductStatus.ACTIVE,
            Product.plan_hidden.is_(False),
            Vendor.status == VendorStatus.ACTIVE,
        )
    )


@products.get("", response_model=Page[ProductOut])
def search_products(
    db: Session = Depends(get_db),
    storage: PhotoStorage | None = Depends(get_storage),
    q: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, description="Shop category slug"),
    vendor: str | None = Query(default=None, description="Shop slug"),
    kind: ProductKind | None = None,
    city: str | None = Query(default=None, max_length=80),
    country: str | None = Query(default=None, pattern="^[A-Za-z]{2}$"),
    min_price: int | None = Query(default=None, ge=0, description="Cents"),
    max_price: int | None = Query(default=None, ge=0, description="Cents"),
    sort: str = Query(default="newest", pattern="^(newest|price_asc|price_desc|relevance|shop)$"),
    featured: bool = Query(default=False, description="Only boosted (featured) items"),
    limit: int = Query(default=24, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> Page[ProductOut]:
    stmt = _product_query()
    if category:
        stmt = stmt.join(Category, Product.category_id == Category.id).where(
            Category.slug == category
        )
    if vendor:
        stmt = stmt.where(Vendor.slug == vendor.lower())
    if kind:
        stmt = stmt.where(Product.kind == kind)
    if city and city.strip():
        pattern = _like(city)
        stmt = stmt.where(
            or_(
                Vendor.city.ilike(pattern, escape="\\"),
                Vendor.service_area.ilike(pattern, escape="\\"),
            )
        )
    if country:
        stmt = stmt.where(Vendor.country == country.upper())
    if featured:
        stmt = stmt.where(boosted())
    if min_price is not None:
        stmt = stmt.where(Product.price_cents >= min_price)
    if max_price is not None:
        stmt = stmt.where(Product.price_cents <= max_price)
    tsquery = None
    if q and q.strip():
        tsquery = func.websearch_to_tsquery(literal_column("'english'::regconfig"), q)
        pattern = _like(q)
        stmt = stmt.where(
            or_(
                Product.search_vector.op("@@")(tsquery),
                Product.title_en.ilike(pattern, escape="\\"),
                Product.title_te.ilike(pattern, escape="\\"),
                Vendor.name.ilike(pattern, escape="\\"),
            )
        )
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    if sort in ("newest", "relevance") and not vendor:
        stmt = stmt.order_by(boosted().desc())  # boosted items first in browse and search
    if sort == "price_asc":
        stmt = stmt.order_by(Product.price_cents.asc().nulls_last())
    elif sort == "price_desc":
        stmt = stmt.order_by(Product.price_cents.desc().nulls_last())
    elif sort == "relevance" and tsquery is not None:
        stmt = stmt.order_by(func.ts_rank(Product.search_vector, tsquery).desc())
    elif sort == "shop":  # the vendor's own order, for a storefront page
        stmt = stmt.order_by(Product.position)
    stmt = stmt.order_by(Product.created_at.desc())
    rows = db.scalars(stmt.limit(limit).offset(offset)).unique().all()
    return Page(
        items=render_products(rows, storage, db=db), total=total, limit=limit, offset=offset
    )


@products.get("/{product_id}", response_model=ProductOut)
def get_product(
    product_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: AuthUser | None = Depends(get_optional_user),
    storage: PhotoStorage | None = Depends(get_storage),
    track: bool = Query(default=False, description="Count a page view (the item page)"),
) -> ProductOut:
    product = _get_product(db, product_id)
    viewer = _viewer(db, user)
    can_edit = _can_edit(product.vendor, viewer)
    public = (
        product.status in PUBLIC_PRODUCT_STATUSES
        and not product.plan_hidden
        and product.vendor.status == VendorStatus.ACTIVE
    )
    if not (public or can_edit):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
    if track and public and not can_edit:
        record_view(db, product.vendor_id, product.id)
        db.commit()
    return render_products([product], storage, private=can_edit, db=db)[0]


@products.patch("/{product_id}", response_model=ProductOut)
def update_product(
    product_id: uuid.UUID,
    payload: ProductUpdate,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    storage: PhotoStorage | None = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> ProductOut:
    product = _get_editable_product(db, product_id, profile)
    if product.status == ProductStatus.TAKEN_DOWN and not _is_staff(profile):
        raise HTTPException(status.HTTP_409_CONFLICT, "A moderator took this item down")
    changes = payload.model_dump(exclude_unset=True)
    if "category_id" in changes:
        _validate_shop_category(db, changes["category_id"])
    for key in ("kind", "sale_mode", "status", "position", "currency"):
        if key in changes and changes[key] is None:
            changes.pop(key)
    was_public = product.status in PUBLIC_PRODUCT_STATUSES
    for key, value in changes.items():
        setattr(product, key, value)
    if "attributes" in changes or "category_id" in changes:
        raw = changes.get("attributes", product.attributes)
        product.attributes = attributes.clean_for(db, product.category_id, raw)
    _check_publishable(product)
    if product.status in PUBLIC_PRODUCT_STATUSES:
        if not was_public:
            require_room(db, product.vendor_id, settings, product)  # going live: needs room
        elif product.plan_hidden:
            # Hidden by the plan limit: show it again if there's room now; editing is allowed.
            with contextlib.suppress(HTTPException):
                require_room(db, product.vendor_id, settings, product)
    if not was_public and product.status == ProductStatus.ACTIVE:
        _tell_followers(db, product)
    db.commit()
    db.refresh(product)
    return render_products([product], storage, private=True, db=db)[0]


@products.put("/{product_id}/variants", response_model=ProductOut)
def save_variants(
    product_id: uuid.UUID,
    payload: VariantsIn,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    storage: PhotoStorage | None = Depends(get_storage),
) -> ProductOut:
    """Replace the item's options with this list (existing ids are kept, the rest added; options
    left out are deleted)."""
    product = _get_editable_product(db, product_id, profile)
    variants.replace(db, product, [v.model_dump() for v in payload.variants])
    db.commit()
    db.refresh(product)
    return render_products([product], storage, private=True, db=db)[0]


@products.post("/{product_id}/variants/generate", response_model=ProductOut)
def generate_variants(
    product_id: uuid.UUID,
    payload: GenerateVariantsIn,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    storage: PhotoStorage | None = Depends(get_storage),
) -> ProductOut:
    """Add every combination of the given values (sizes × colours) that isn't there yet."""
    product = _get_editable_product(db, product_id, profile)
    defaults = {"price_cents": payload.price_cents, "stock_qty": payload.stock_qty}
    variants.generate(db, product, payload.values, defaults)
    db.commit()
    db.refresh(product)
    return render_products([product], storage, private=True, db=db)[0]


@products.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(
    product_id: uuid.UUID,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
) -> None:
    product = _get_editable_product(db, product_id, profile)
    product.status = ProductStatus.REMOVED  # soft delete: inquiries keep their link
    db.commit()


@products.post("/{product_id}/moderate", response_model=ProductOut)
def moderate_product(
    product_id: uuid.UUID,
    payload: ProductModeration,
    db: Session = Depends(get_db),
    profile: Profile = Depends(require_staff),
    storage: PhotoStorage | None = Depends(get_storage),
) -> ProductOut:
    product = _get_product(db, product_id)
    if payload.action == "take_down":
        product.status = ProductStatus.TAKEN_DOWN
        product.review_note = payload.note
    else:
        product.status = ProductStatus.HIDDEN  # the vendor decides when to show it again
        product.review_note = None
    db.commit()
    db.refresh(product)
    log.info("product.moderate id=%s action=%s by=%s", product.id, payload.action, profile.id)
    return render_products([product], storage, private=True)[0]


@products.post(
    "/{product_id}/images", response_model=ProductOut, status_code=status.HTTP_201_CREATED
)
def add_product_images(
    product_id: uuid.UUID,
    photos: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    profile: Profile = Depends(get_current_profile),
    storage: PhotoStorage = Depends(require_storage),
) -> ProductOut:
    product = _get_editable_product(db, product_id, profile)
    existing = len(product.images)
    processed = read_photos(
        photos, settings, max_count=max(settings.max_photos_per_listing - existing, 0)
    )
    start = max((img.position for img in product.images), default=-1) + 1
    uploaded = upload_photos(storage, f"vendors/{product.vendor_id}/{product.id}", processed)
    rows = [
        ProductImage(
            id=image_id,
            product_id=product.id,
            storage_path=path,
            content_type=photo.content_type,
            width=photo.width,
            height=photo.height,
            size_bytes=photo.size_bytes,
            position=start + i,
        )
        for i, (image_id, path, photo) in enumerate(uploaded)
    ]
    db.add_all(rows)
    try:
        db.commit()
    except Exception:
        db.rollback()
        storage.delete([r.storage_path for r in rows])
        raise
    db.expire_all()
    return render_products([_get_product(db, product.id)], storage, private=True)[0]


@products.delete("/{product_id}/images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product_image(
    product_id: uuid.UUID,
    image_id: uuid.UUID,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    storage: PhotoStorage = Depends(require_storage),
) -> None:
    product = _get_editable_product(db, product_id, profile)
    image = db.get(ProductImage, image_id)
    if image is None or image.product_id != product.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Photo not found")
    path = image.storage_path
    db.delete(image)
    db.commit()
    storage.delete([path])


# ---------------------------------------------------------------- inquiries (buyer + vendor)


@inquiries.get("/mine", response_model=list[InquiryOut])
def my_inquiries(
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    storage: PhotoStorage | None = Depends(get_storage),
) -> list[InquiryOut]:
    rows = (
        db.scalars(
            select(Inquiry)
            .where(Inquiry.buyer_id == profile.id)
            .order_by(Inquiry.created_at.desc())
            .limit(100)
        )
        .unique()
        .all()
    )
    urls = _sign(storage, [i.vendor.logo_path for i in rows])
    return [_inquiry_out(i, urls, for_vendor=False) for i in rows]


@inquiries.patch("/{inquiry_id}", response_model=InquiryOut)
def update_inquiry(
    inquiry_id: uuid.UUID,
    payload: InquiryUpdate,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    storage: PhotoStorage | None = Depends(get_storage),
) -> InquiryOut:
    inquiry = db.get(Inquiry, inquiry_id)
    if inquiry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Inquiry not found")
    vendor = _get_editable_vendor(db, inquiry.vendor_id, profile, VendorPermission.INQUIRIES)
    changes = payload.model_dump(exclude_unset=True)
    if changes.get("status") is not None:
        inquiry.status = changes["status"]
    if "vendor_note" in changes:
        inquiry.vendor_note = (changes["vendor_note"] or "").strip() or None
    db.commit()
    db.refresh(inquiry)
    return _inquiry_out(inquiry, _sign(storage, _vendor_paths(vendor)), for_vendor=True)


# ---------------------------------------------------------------- follow, QR code


@vendors.put("/{vendor_id}/follow", response_model=FollowOut)
def follow_vendor(
    vendor_id: uuid.UUID,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
) -> FollowOut:
    vendor = _get_vendor(db, vendor_id)
    if vendor.status != VendorStatus.ACTIVE:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Shop not found")
    if not _is_following(db, vendor.id, profile.id):
        db.add(VendorFollow(vendor_id=vendor.id, profile_id=profile.id))
        with contextlib.suppress(IntegrityError):  # a double click: already following
            db.commit()
        db.rollback()
    return FollowOut(following=True, follower_count=_follower_count(db, vendor.id))


@vendors.delete("/{vendor_id}/follow", response_model=FollowOut)
def unfollow_vendor(
    vendor_id: uuid.UUID,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
) -> FollowOut:
    vendor = _get_vendor(db, vendor_id)
    row = db.get(VendorFollow, (vendor.id, profile.id))
    if row is not None:
        db.delete(row)
        db.commit()
    return FollowOut(following=False, follower_count=_follower_count(db, vendor.id))


@vendors.get(
    "/{slug}/qr.svg",
    response_class=Response,
    responses={200: {"content": {"image/svg+xml": {}}}},
)
def vendor_qr(
    slug: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """A QR code for the shop's page (for a stall, a flyer or a shop window)."""
    vendor = db.scalars(select(Vendor).where(Vendor.slug == slug.lower())).first()
    if vendor is None or vendor.status != VendorStatus.ACTIVE:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Shop not found")
    url = f"{settings.site_url.rstrip('/')}/business/{vendor.slug}"
    buf = io.BytesIO()
    segno.make(url, error="m").save(buf, kind="svg", scale=10, border=2, xmldecl=False)
    return Response(
        buf.getvalue(),
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )
