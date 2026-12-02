"""Directory of local businesses and individuals offering services (helpers, tutors, tailors).

New entries from members wait in a review queue until a moderator approves them.
Individuals' phone numbers and emails are shown only to signed-in members.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from geoalchemy2 import Geography
from geoalchemy2.elements import WKTElement
from sqlalchemy import cast, func, literal_column, or_, select
from sqlalchemy.orm import Session

from app.api.deps import (
    get_current_profile,
    get_geocoder,
    get_menu_reader,
    get_optional_user,
    require_staff,
)
from app.api.photos import read_photos
from app.api.routes.ai import ai_error, check_ai_rate_limit
from app.core.config import Settings, get_settings
from app.core.security import AuthUser
from app.db.session import get_db
from app.models import AIUsage, Business, Category, MenuItem, Profile
from app.models.enums import CategoryKind, DirectoryStatus, EntryKind, UserRole
from app.schemas.business import (
    CALLABLE_PHONE,
    LANGUAGE_CODES,
    MAX_MENU_ITEMS,
    MAX_MENU_PRICE_CENTS,
    BusinessCreate,
    BusinessOut,
    BusinessReview,
    BusinessUpdate,
    MenuItemOut,
    MenuReplace,
    MenuSuggestion,
)
from app.schemas.common import POSTCODE_PATTERN, Page
from app.services.ai_menu import MenuError, MenuReader
from app.services.geocode import Geocoder
from app.services.near_me import locate_business
from app.services.osm import osm_url
from app.services.subtypes import entry_subtype

log = logging.getLogger(__name__)
router = APIRouter(prefix="/businesses", tags=["directory"])

STAFF = (UserRole.MODERATOR, UserRole.ADMIN)
MENU_FEATURE = "read_menu"
MAX_PENDING_PER_USER = 20
DEFAULT_RADIUS_KM = 40.0
MAX_RADIUS_KM = 200.0
LOCATION_FIELDS = ("address", "city", "zip_code")


def _is_staff(profile: Profile | None) -> bool:
    return profile is not None and profile.role in STAFF


def _can_edit(business: Business, profile: Profile | None) -> bool:
    return profile is not None and (business.submitted_by_id == profile.id or _is_staff(profile))


def _viewer(db: Session, user: AuthUser | None) -> Profile | None:
    return db.get(Profile, user.id) if user else None


def to_out(business: Business, *, signed_in: bool, viewer: Profile | None) -> BusinessOut:
    out = BusinessOut.model_validate(business, from_attributes=True)
    out.can_edit = _can_edit(business, viewer)
    out.specialty = entry_subtype(business.source, business.source_data)
    if business.source == "osm" and business.external_id:
        out.source_url = osm_url(business.external_id)
    if not out.can_edit:
        out.review_note = None
    if business.kind == EntryKind.INDIVIDUAL and not signed_in:
        out.phone = out.whatsapp = out.email = None
        out.contact_hidden = True
    return out


def _get(db: Session, business_id: uuid.UUID) -> Business:
    business = db.get(Business, business_id)
    if business is None or business.status == DirectoryStatus.REMOVED:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return business


def _get_editable(db: Session, business_id: uuid.UUID, profile: Profile) -> Business:
    business = _get(db, business_id)
    if not _can_edit(business, profile):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You can't edit this entry")
    return business


def _validate_category(db: Session, category_id: int | None) -> None:
    if category_id is None:
        return
    category = db.get(Category, category_id)
    if category is None or category.kind != CategoryKind.BUSINESS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown directory category")


def _like(term: str) -> str:
    escaped = term.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


@dataclass(frozen=True)
class Near:
    """Entries around a point. Entries without a point are left out, except ones in `zip_code`
    (they come after the ones on the map)."""

    lat: float
    lng: float
    radius_km: float = DEFAULT_RADIUS_KM
    zip_code: str | None = None


# Shown only when someone searches or picks their category: thousands of imported
# restaurants would otherwise crowd out everything else when browsing.
HIDDEN_UNLESS_ASKED = ("restaurants",)


def directory_search(
    db: Session,
    *,
    q: str | None = None,
    category: str | None = None,
    kind: EntryKind | None = None,
    language: str | None = None,
    towns: list[str] | None = None,
    near: Near | None = None,
    sort: str = "default",
    limit: int = 24,
    offset: int = 0,
) -> tuple[list[tuple[Business, float | None]], int]:
    """Active entries matching the filters, with their distance in km from `near` (None when
    unknown). `towns` matches an entry's city or service area (any of them)."""
    origin = None
    cols: list[Any] = [Business]
    if near is not None:
        origin = cast(WKTElement(f"POINT({near.lng} {near.lat})", srid=4326), Geography)
        cols.append((func.ST_Distance(Business.location, origin) / 1000.0).label("dist_km"))
    stmt = select(*cols).where(
        Business.status == DirectoryStatus.ACTIVE,
        # Only entries people can call (imports without a usable number stay hidden).
        func.regexp_replace(func.coalesce(Business.phone, ""), r"\D", "", "g").op("~")(
            CALLABLE_PHONE
        ),
    )
    if category:
        stmt = stmt.join(Category, Business.category_id == Category.id).where(
            Category.slug == category
        )
    elif not (q and q.strip()):
        stmt = stmt.outerjoin(Category, Business.category_id == Category.id).where(
            or_(Category.slug.is_(None), Category.slug.not_in(HIDDEN_UNLESS_ASKED))
        )
    if kind:
        stmt = stmt.where(Business.kind == kind)
    if language:
        if language not in LANGUAGE_CODES:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown language code")
        stmt = stmt.where(Business.languages.contains([language]))
    town_filters = []
    for town in towns or []:
        if town.strip():
            pattern = _like(town)
            town_filters += [
                Business.city.ilike(pattern, escape="\\"),
                Business.service_area.ilike(pattern, escape="\\"),
            ]
    if town_filters:
        stmt = stmt.where(or_(*town_filters))
    tsquery = None
    if q and q.strip():
        tsquery = func.websearch_to_tsquery(literal_column("'english'::regconfig"), q)
        pattern = _like(q)
        stmt = stmt.where(
            or_(
                Business.search_vector.op("@@")(tsquery),
                Business.name.ilike(pattern, escape="\\"),
                Business.name_te.ilike(pattern, escape="\\"),
                Business.description_te.ilike(pattern, escape="\\"),
            )
        )
    if near is not None and origin is not None:
        within = func.ST_DWithin(Business.location, origin, near.radius_km * 1000)
        if near.zip_code:
            same_zip = Business.location.is_(None) & (
                func.left(Business.zip_code, 5) == near.zip_code.strip()[:5]
            )
            stmt = stmt.where(or_(within, same_zip))
        else:
            stmt = stmt.where(within)

    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    if origin is not None:
        stmt = stmt.order_by(Business.location.is_(None))  # ZIP-only matches after the map ones
        if sort == "nearest":
            stmt = stmt.order_by(func.ST_Distance(Business.location, origin))
    stmt = stmt.order_by(Business.is_verified.desc())
    if tsquery is not None:
        stmt = stmt.order_by(func.ts_rank(Business.search_vector, tsquery).desc())
    stmt = stmt.order_by(func.lower(Business.name))
    rows = db.execute(stmt.limit(limit).offset(offset)).unique().all()
    if origin is None:
        return [(row[0], None) for row in rows], total
    return [(row[0], None if row.dist_km is None else float(row.dist_km)) for row in rows], total


def directory_query(
    db: Session,
    *,
    q: str | None = None,
    category: str | None = None,
    kind: EntryKind | None = None,
    language: str | None = None,
    towns: list[str] | None = None,
    limit: int = 24,
    offset: int = 0,
) -> tuple[list[Business], int]:
    """Active entries matching the filters (no distances). Used by the search assistant."""
    rows, total = directory_search(
        db,
        q=q,
        category=category,
        kind=kind,
        language=language,
        towns=towns,
        limit=limit,
        offset=offset,
    )
    return [b for b, _ in rows], total


@router.get("", response_model=Page[BusinessOut])
def search_directory(
    db: Session = Depends(get_db),
    user: AuthUser | None = Depends(get_optional_user),
    q: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, description="Category slug"),
    kind: EntryKind | None = None,
    language: str | None = Query(default=None, description="Language spoken, e.g. te"),
    city: str | None = Query(default=None, max_length=80),
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    radius_km: float | None = Query(
        default=None, gt=0, le=MAX_RADIUS_KM, description="Default 40 with lat/lng"
    ),
    zip: str | None = Query(
        default=None,
        pattern=POSTCODE_PATTERN,
        description="With lat/lng: also include entries in this ZIP that aren't on the map",
    ),
    sort: str = Query(default="default", pattern="^(default|nearest)$"),
    limit: int = Query(default=24, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> Page[BusinessOut]:
    if (lat is None) != (lng is None):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Provide both lat and lng")
    if radius_km and lat is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Provide lat and lng with radius_km"
        )
    near = None
    if lat is not None and lng is not None:
        near = Near(lat=lat, lng=lng, radius_km=radius_km or DEFAULT_RADIUS_KM, zip_code=zip)
    rows, total = directory_search(
        db,
        q=q,
        category=category,
        kind=kind,
        language=language,
        towns=[city] if city else None,
        near=near,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    viewer = _viewer(db, user)
    items = []
    for business, dist_km in rows:
        out = to_out(business, signed_in=user is not None, viewer=viewer)
        out.distance_km = None if dist_km is None else round(dist_km, 1)
        items.append(out)
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/mine", response_model=list[BusinessOut])
def my_entries(
    db: Session = Depends(get_db), profile: Profile = Depends(get_current_profile)
) -> list[BusinessOut]:
    rows = db.scalars(
        select(Business)
        .where(Business.submitted_by_id == profile.id, Business.status != DirectoryStatus.REMOVED)
        .order_by(Business.created_at.desc())
    ).all()
    return [to_out(b, signed_in=True, viewer=profile) for b in rows]


@router.get("/review-queue", response_model=list[BusinessOut])
def review_queue(
    db: Session = Depends(get_db), profile: Profile = Depends(require_staff)
) -> list[BusinessOut]:
    rows = db.scalars(
        select(Business)
        .where(Business.status == DirectoryStatus.PENDING_REVIEW)
        .order_by(Business.created_at)
    ).all()
    return [to_out(b, signed_in=True, viewer=profile) for b in rows]


@router.get("/{business_id}", response_model=BusinessOut)
def get_entry(
    business_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: AuthUser | None = Depends(get_optional_user),
) -> BusinessOut:
    business = _get(db, business_id)
    viewer = _viewer(db, user)
    if business.status != DirectoryStatus.ACTIVE and not _can_edit(business, viewer):
        # Pending and rejected entries are visible only to whoever added them, and staff.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return to_out(business, signed_in=user is not None, viewer=viewer)


@router.post("", response_model=BusinessOut, status_code=status.HTTP_201_CREATED)
def create_entry(
    payload: BusinessCreate,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    geocoder: Geocoder = Depends(get_geocoder),
) -> BusinessOut:
    _validate_category(db, payload.category_id)
    staff = _is_staff(profile)
    if not staff:
        pending = db.scalar(
            select(func.count())
            .select_from(Business)
            .where(
                Business.submitted_by_id == profile.id,
                Business.status == DirectoryStatus.PENDING_REVIEW,
            )
        )
        if (pending or 0) >= MAX_PENDING_PER_USER:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "You have many entries waiting for review. Please wait until they're approved.",
            )
    data = payload.model_dump(exclude_none=True)
    business = Business(**data, submitted_by_id=profile.id)
    if staff:
        business.status = DirectoryStatus.ACTIVE
        business.reviewed_at = datetime.now(UTC)
    db.add(business)
    locate_business(db, business, geocoder)
    db.commit()
    db.refresh(business)
    return to_out(business, signed_in=True, viewer=profile)


@router.patch("/{business_id}", response_model=BusinessOut)
def update_entry(
    business_id: uuid.UUID,
    payload: BusinessUpdate,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    geocoder: Geocoder = Depends(get_geocoder),
) -> BusinessOut:
    business = _get_editable(db, business_id, profile)
    where_before = tuple(getattr(business, f) for f in LOCATION_FIELDS)
    changes = payload.model_dump(exclude_unset=True)
    if "name" in changes and not changes["name"]:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A name is required")
    if "category_id" in changes:
        _validate_category(db, changes["category_id"])
    if business.kind == EntryKind.INDIVIDUAL:
        changes.pop("address", None)
    if "languages" in changes and changes["languages"] is None:
        changes["languages"] = []
    for key, value in changes.items():
        setattr(business, key, value)
    if not (business.phone or business.whatsapp or business.email or business.website):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Add at least one way to contact them"
        )
    if business.status == DirectoryStatus.REJECTED and not _is_staff(profile):
        business.status = DirectoryStatus.PENDING_REVIEW  # edited after rejection: resubmit
    if tuple(getattr(business, f) for f in LOCATION_FIELDS) != where_before:
        locate_business(db, business, geocoder)
    db.commit()
    db.refresh(business)
    return to_out(business, signed_in=True, viewer=profile)


@router.post("/{business_id}/review", response_model=BusinessOut)
def review_entry(
    business_id: uuid.UUID,
    payload: BusinessReview,
    db: Session = Depends(get_db),
    profile: Profile = Depends(require_staff),
) -> BusinessOut:
    business = _get(db, business_id)
    if payload.action == "approve":
        business.status = DirectoryStatus.ACTIVE
        business.review_note = None
    else:
        business.status = DirectoryStatus.REJECTED
        business.review_note = payload.note
    if payload.is_verified is not None:
        business.is_verified = payload.is_verified
    business.reviewed_at = datetime.now(UTC)
    db.commit()
    db.refresh(business)
    return to_out(business, signed_in=True, viewer=profile)


@router.delete("/{business_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_entry(
    business_id: uuid.UUID,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
) -> None:
    business = _get_editable(db, business_id, profile)
    business.status = DirectoryStatus.REMOVED  # soft delete: keeps moderation history
    db.commit()


# ---------------------------------------------------------------- menu


@router.put("/{business_id}/menu", response_model=BusinessOut)
def replace_menu(
    business_id: uuid.UUID,
    payload: MenuReplace,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
) -> BusinessOut:
    """Replace the whole menu (the editor sends the full, reviewed list)."""
    business = _get_editable(db, business_id, profile)
    business.menu.clear()
    db.flush()
    business.menu.extend(
        MenuItem(**item.model_dump(), position=i) for i, item in enumerate(payload.items)
    )
    db.commit()
    db.refresh(business)
    return to_out(business, signed_in=True, viewer=profile)


def _price_cents(usd: float | None) -> int | None:
    if usd is None or usd < 0:
        return None
    return min(round(usd * 100), MAX_MENU_PRICE_CENTS)


def _clip(text: str | None, limit: int) -> str | None:
    if text is None:
        return None
    text = " ".join(text.split())[:limit].rstrip()
    return text or None


@router.post("/{business_id}/menu/read-photos", response_model=MenuSuggestion)
def read_menu_photos(
    business_id: uuid.UUID,
    photos: list[UploadFile] = File(..., description="1-5 photos of the menu"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    profile: Profile = Depends(get_current_profile),
    reader: MenuReader = Depends(get_menu_reader),
) -> MenuSuggestion:
    """Read dishes from menu photos. Nothing is saved: the editor reviews the list, then
    saves it with `PUT /businesses/{id}/menu`. Photos are not stored."""
    business = _get_editable(db, business_id, profile)
    processed = read_photos(photos, settings, max_count=settings.max_photos_per_listing)
    check_ai_rate_limit(db, profile, settings, feature=MENU_FEATURE)

    usage = AIUsage(
        profile_id=profile.id, feature=MENU_FEATURE, outcome="pending", business_id=business.id
    )
    db.add(usage)
    db.commit()

    def record(outcome: str, result: object | None) -> None:
        usage.outcome = outcome
        if result is not None:
            for field in (
                "model",
                "request_id",
                "input_tokens",
                "output_tokens",
                "cache_read_tokens",
                "cost_usd",
                "latency_ms",
            ):
                setattr(usage, field, getattr(result, field))
        db.commit()

    try:
        result = reader.read([p.data for p in processed], business.name)
    except MenuError as exc:
        record(exc.outcome, exc.result)
        if exc.outcome == "refused":
            raise ai_error(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "unclear_photo",
                "We couldn't read a menu in these photos.",
            ) from exc
        raise ai_error(status.HTTP_502_BAD_GATEWAY, "ai_error", str(exc)) from exc

    extraction = result.extraction
    if extraction.problem != "none" or not extraction.items:
        record("rejected", result)
        message = (
            "These photos don't look like a menu."
            if extraction.problem == "not_a_menu"
            else "We couldn't read the menu. Try brighter, straighter photos, one page each."
        )
        raise ai_error(status.HTTP_422_UNPROCESSABLE_CONTENT, extraction.problem, message)

    record("ok", result)
    log.info("ai.%s business=%s items=%d", MENU_FEATURE, business.id, len(extraction.items))
    items = []
    for item in extraction.items[:MAX_MENU_ITEMS]:
        name = _clip(item.name, 160)
        if name is None:
            continue
        items.append(
            MenuItemOut(
                section=_clip(item.section, 80),
                name=name,
                name_te=_clip(item.name_te, 240),
                description=_clip(item.description, 500),
                price_cents=_price_cents(item.price_usd),
                is_vegetarian=item.is_vegetarian,
            )
        )
    return MenuSuggestion(items=items)
