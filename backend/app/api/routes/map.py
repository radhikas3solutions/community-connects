"""Map pins: marketplace listings and shops inside the visible map box, for the map view.

Listings are stored already rounded to about 1 km. Shops that hide their exact address are
rounded the same way here, and the box test uses the rounded point, so panning the map can't
reveal where they are.
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from geoalchemy2 import Geometry
from sqlalchemy import and_, cast, func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_storage
from app.api.routes.listings import in_bbox, text_match
from app.api.routes.vendors import _sign, vendor_public_lat_lng, vendor_text_match
from app.db.session import get_db
from app.models import Category, Listing, ListingImage, Vendor
from app.models.enums import CategoryKind, ListingStatus, VendorStatus
from app.schemas.map import ListingPin, MapPins, VendorPin
from app.services.storage import PhotoStorage

router = APIRouter(prefix="/map", tags=["map"])

MAX_PINS = 200  # per kind
KINDS = {"listings", "vendors"}
# Rounding to 2 decimals moves a point at most 0.005 degrees: widen the indexed pre-filter
# by a little more than that before testing the rounded point.
FUZZ_MARGIN = 0.006


def _kinds(raw: str) -> set[str]:
    kinds = {k.strip() for k in raw.split(",") if k.strip()}
    if not kinds or not kinds <= KINDS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "kinds must be 'listings', 'vendors' or both"
        )
    return kinds


def _listing_pins(
    db: Session,
    box: tuple[float, float, float, float],
    q: str | None,
    category_id: int | None,
) -> tuple[list[ListingPin], list[str | None], bool]:
    geom = cast(Listing.location, Geometry(geometry_type=None))
    first_photo = (
        select(ListingImage.storage_path)
        .where(ListingImage.listing_id == Listing.id)
        .order_by(ListingImage.position)
        .limit(1)
        .scalar_subquery()
    )
    stmt = select(
        Listing.id,
        Listing.title_en,
        Listing.title_te,
        Listing.price_cents,
        Listing.currency,
        Listing.listing_type,
        Listing.city,
        func.ST_Y(geom).label("lat"),
        func.ST_X(geom).label("lng"),
        first_photo.label("photo"),
    ).where(
        Listing.status == ListingStatus.ACTIVE,
        Listing.location.is_not(None),
        in_bbox(Listing.location, *box),
    )
    if category_id is not None:
        stmt = stmt.where(Listing.category_id == category_id)
    if q:
        stmt = stmt.where(text_match(q)[0])
    rows = db.execute(stmt.order_by(Listing.created_at.desc()).limit(MAX_PINS + 1)).all()
    pins = [
        ListingPin(
            id=r.id,
            title_en=r.title_en,
            title_te=r.title_te,
            price_cents=r.price_cents,
            currency=r.currency,
            listing_type=r.listing_type,
            city=r.city,
            lat=r.lat,
            lng=r.lng,
        )
        for r in rows[:MAX_PINS]
    ]
    return pins, [r.photo for r in rows[:MAX_PINS]], len(rows) > MAX_PINS


def _vendor_pins(
    db: Session,
    box: tuple[float, float, float, float],
    q: str | None,
    category_id: int | None,
) -> tuple[list[VendorPin], list[str | None], bool]:
    west, south, east, north = box
    lat, lng = vendor_public_lat_lng()
    wide = (
        max(west - FUZZ_MARGIN, -180.0),
        max(south - FUZZ_MARGIN, -90.0),
        min(east + FUZZ_MARGIN, 180.0),
        min(north + FUZZ_MARGIN, 90.0),
    )
    in_lng: Any = and_(lng >= west, lng <= east) if west <= east else or_(lng >= west, lng <= east)
    stmt = (
        select(
            Vendor.slug,
            Vendor.name,
            Vendor.name_te,
            Vendor.city,
            Vendor.country,
            Category.slug.label("category_slug"),
            Vendor.is_verified,
            Vendor.logo_path,
            lat.label("lat"),
            lng.label("lng"),
        )
        .outerjoin(Category, Vendor.category_id == Category.id)
        .where(
            Vendor.status == VendorStatus.ACTIVE,
            Vendor.location.is_not(None),
            in_bbox(Vendor.location, *wide),  # indexed
            lat >= south,
            lat <= north,
            in_lng,
        )
    )
    if category_id is not None:
        stmt = stmt.where(Vendor.category_id == category_id)
    if q:
        stmt = stmt.where(vendor_text_match(q))
    stmt = stmt.order_by(Vendor.is_verified.desc(), Vendor.created_at.desc())
    rows = db.execute(stmt.limit(MAX_PINS + 1)).all()
    pins = [
        VendorPin(
            slug=r.slug,
            name=r.name,
            name_te=r.name_te,
            city=r.city,
            country=r.country,
            category_slug=r.category_slug,
            is_verified=r.is_verified,
            lat=r.lat,
            lng=r.lng,
        )
        for r in rows[:MAX_PINS]
    ]
    return pins, [r.logo_path for r in rows[:MAX_PINS]], len(rows) > MAX_PINS


@router.get("/pins", response_model=MapPins)
def map_pins(
    west: float = Query(ge=-180, le=180),
    south: float = Query(ge=-90, le=90),
    east: float = Query(ge=-180, le=180),
    north: float = Query(ge=-90, le=90),
    q: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, description="Category slug (listing or shop)"),
    kinds: str = Query(default="listings,vendors", description="listings, vendors or both"),
    db: Session = Depends(get_db),
    storage: PhotoStorage | None = Depends(get_storage),
) -> MapPins:
    """Pins inside the box. west > east means the box crosses the antimeridian."""
    if south > north:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "south must be below north")
    wanted = _kinds(kinds)
    box = (west, south, east, north)
    q = q.strip() if q and q.strip() else None

    listing_category = shop_category = None
    if category:
        found = db.scalars(select(Category).where(Category.slug == category)).first()
        if found is None:
            return MapPins(listings=[], vendors=[], truncated=False)
        # A category belongs to shops or to listings; the other kind has nothing in it.
        if found.kind == CategoryKind.SHOP:
            shop_category = found.id
            wanted.discard("listings")
        else:
            listing_category = found.id
            wanted.discard("vendors")

    listings: list[ListingPin] = []
    vendors: list[VendorPin] = []
    photos: list[str | None] = []
    logos: list[str | None] = []
    truncated = False
    if "listings" in wanted:
        listings, photos, more = _listing_pins(db, box, q, listing_category)
        truncated = truncated or more
    if "vendors" in wanted:
        vendors, logos, more = _vendor_pins(db, box, q, shop_category)
        truncated = truncated or more

    urls = _sign(storage, [*photos, *logos])  # one storage call for every image
    for pin, path in zip(listings, photos, strict=True):
        pin.image_url = urls.get(path or "")
    for vpin, path in zip(vendors, logos, strict=True):
        vpin.logo_url = urls.get(path or "")
    return MapPins(listings=listings, vendors=vendors, truncated=truncated)
