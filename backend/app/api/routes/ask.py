"""Search assistant ("dentist in Aldie"): Claude searches the directory and marketplace
through read-only tools and answers with a short reply plus entries shown as cards.

The browser keeps the conversation and sends it with each question. Nothing is saved
except the usage log.
"""

import logging
import re
import uuid
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, status
from geoalchemy2 import Geometry
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import cast, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_profile, get_geocoder, get_search_agent, get_storage
from app.api.routes.ai import ai_error, check_ai_rate_limit
from app.api.routes.businesses import Near, directory_query, directory_search, to_out
from app.api.routes.categories import category_labels
from app.api.routes.listings import search_listings
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models import AIUsage, Business, Category, Profile
from app.models.enums import CategoryKind, DirectoryStatus, Language, ListingType
from app.schemas.business import LANGUAGE_CODES, BusinessOut
from app.schemas.listing import ListingOut
from app.services.ai_intake import CategoryChoice, ChatMessage
from app.services.ai_search import (
    SearchAgent,
    SearchDirectoryArgs,
    SearchError,
    SearchMarketplaceArgs,
    SearchUsage,
)
from app.services.geocode import AddressNotFound, Geocoder, GeocoderUnavailable
from app.services.osm import AREAS as OSM_AREAS
from app.services.storage import PhotoStorage

log = logging.getLogger(__name__)
router = APIRouter(prefix="/assistant", tags=["assistant"])

FEATURE = "search_assistant"
MAX_MESSAGES = 30
MAX_CONVERSATION_CHARS = 12_000
TOOL_LIMIT = 10  # results per tool call
MAX_CARDS = 6


class AskMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1000)


class AskRequest(BaseModel):
    messages: list[AskMessage] = Field(min_length=1, max_length=MAX_MESSAGES)
    lang: Language = Language.EN

    @model_validator(mode="after")
    def _check(self) -> "AskRequest":
        if self.messages[-1].role != "user":
            raise ValueError("The last message must be from the user")
        if sum(len(m.content) for m in self.messages) > MAX_CONVERSATION_CHARS:
            raise ValueError("This conversation is too long. Please start a new one.")
        return self


class AskResponse(BaseModel):
    reply: str
    businesses: list[BusinessOut]
    listings: list[ListingOut]


def _clip(text: str | None, limit: int) -> str | None:
    if not text:
        return None
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def place_radius_km(rank: int) -> float:
    """How far around a named place to look: a town 25 km, a county 50 km, a state 150 km."""
    if rank >= 16:
        return 25.0
    if rank >= 12:
        return 50.0
    return 150.0


def _box(selector: str) -> tuple[float, float, float, float] | None:
    """(south, west, north, east) from an Overpass box selector like "(40.4,-74.6,40.6,-74.2)"."""
    m = re.search(r"\(([-\d.]+),([-\d.]+),([-\d.]+),([-\d.]+)\)\s*$", selector)
    return (float(m[1]), float(m[2]), float(m[3]), float(m[4])) if m else None


def coverage(db: Session | None = None) -> str:
    """Where the directory has entries, for the assistant to tell people. Areas added to the
    OpenStreetMap import only count once they really have entries (when `db` is given)."""
    areas = []
    for area in OSM_AREAS.values():
        box = _box(area.selector) if area.towns else None
        if box is None:
            continue
        if db is not None:
            south, west, north, east = box
            envelope = func.ST_MakeEnvelope(west, south, east, north, 4326)
            found = db.scalar(
                select(Business.id)
                .where(
                    Business.status == DirectoryStatus.ACTIVE,
                    func.ST_Intersects(cast(Business.location, Geometry), envelope),
                )
                .limit(1)
            )
            if found is None:
                continue
        areas.append(area.label)
    return "; ".join(["Northern Virginia (Loudoun and western Fairfax counties)", *areas])


class DatabaseTools:
    """The assistant's read-only tools. Remembers every entry it returned, so the answer
    can only show entries that really came from a search in this turn."""

    def __init__(
        self,
        db: Session,
        settings: Settings,
        storage: PhotoStorage | None,
        viewer: Profile,
        directory_slugs: set[str],
        marketplace_slugs: set[str],
        geocoder: Geocoder | None = None,
    ) -> None:
        self._geocoder = geocoder
        self._db = db
        self._settings = settings
        self._storage = storage
        self._viewer = viewer
        self._directory_slugs = directory_slugs
        self._marketplace_slugs = marketplace_slugs
        self.businesses: dict[str, BusinessOut] = {}
        self.listings: dict[str, ListingOut] = {}

    def search_directory(self, args: SearchDirectoryArgs) -> dict[str, Any]:
        if args.category_slug and args.category_slug not in self._directory_slugs:
            raise ValueError(f"Unknown directory category {args.category_slug!r}")
        language = args.language.lower() if args.language else None
        if language and language not in LANGUAGE_CODES:
            raise ValueError(f"Unknown language code {args.language!r}")
        q = (args.query or "")[:100] or None
        distances: dict[str, float | None] = {}
        place = (args.near_place or "").strip()[:120]
        if place:
            if self._geocoder is None:
                raise ValueError("Place search isn't available")
            try:
                spot = self._geocoder.geocode_place(place)
            except AddressNotFound:
                return {"total": 0, "results": [], "note": f"Couldn't find {place!r} on the map."}
            except GeocoderUnavailable:
                return {"total": 0, "results": [], "note": "Place search is unavailable right now."}
            radius = place_radius_km(spot.rank)
            located, total = directory_search(
                self._db,
                q=q,
                category=args.category_slug,
                language=language,
                near=Near(lat=spot.lat, lng=spot.lng, radius_km=radius),
                sort="nearest",
                limit=TOOL_LIMIT,
            )
            rows = [b for b, _ in located]
            distances = {str(b.id): d for b, d in located}
            if total == 0:
                return {
                    "total": 0,
                    "results": [],
                    "searched_near": spot.formatted[:120],
                    "radius_km": radius,
                    "note": (
                        f"No entries within {radius:g} km of {place}. AskMitra's directory "
                        f"covers: {coverage(self._db)}. Do not suggest entries from other areas."
                    ),
                }
        else:
            rows, total = directory_query(
                self._db,
                q=q,
                category=args.category_slug,
                language=language,
                towns=[t[:80] for t in args.towns[:10]],
                limit=TOOL_LIMIT,
            )
        results = []
        for b in rows:
            out = to_out(b, signed_in=True, viewer=self._viewer)
            self.businesses[str(out.id)] = out
            results.append(
                {
                    "id": str(out.id),
                    "name": out.name,
                    "category": out.category.slug if out.category else None,
                    "type": out.specialty,
                    "kind": out.kind.value,
                    "town": out.city,
                    "serves": out.service_area,
                    "hours": out.hours,
                    "languages": out.languages,
                    "phone": out.phone,
                    "verified": out.is_verified,
                    "from_public_records": out.source is not None,
                    "about": _clip(out.description_en, 240),
                    **({"distance_km": distances.get(str(out.id))} if place else {}),
                }
            )
        return {"total": total, "results": results}

    def search_marketplace(self, args: SearchMarketplaceArgs) -> dict[str, Any]:
        if args.category_slug and args.category_slug not in self._marketplace_slugs:
            raise ValueError(f"Unknown marketplace category {args.category_slug!r}")
        query = (args.query or "")[:100] or None

        def run(category: str | None) -> Any:
            return search_listings(
                db=self._db,
                settings=self._settings,
                storage=self._storage,
                q=query,
                listing_type=ListingType(args.listing_type) if args.listing_type else None,
                category=category,
                lat=None,
                lng=None,
                radius_km=None,
                zip=None,
                country=None,
                west=None,
                south=None,
                east=None,
                north=None,
                sort="relevance" if query else "newest",
                limit=TOOL_LIMIT,
                offset=0,
            )

        page = run(args.category_slug)
        note = None
        # Sellers often file an item under a neighbouring category (a crib under Furniture,
        # not Kids & Baby). When the keywords match nothing in the chosen category, look
        # everywhere instead of telling the person there is nothing.
        if page.total == 0 and query and args.category_slug:
            page = run(None)
            if page.total:
                note = (
                    f"Nothing matched in {args.category_slug}; these match the keywords "
                    "in other categories."
                )
        results = []
        for item in page.items:
            self.listings[str(item.id)] = item
            results.append(
                {
                    "id": str(item.id),
                    "title": item.title_en or item.title_te,
                    "type": item.listing_type.value,
                    "price": None if item.price_cents is None else item.price_cents / 100,
                    "currency": item.currency,
                    "negotiable": item.is_negotiable,
                    "town": item.city,
                    "category": item.category.slug if item.category else None,
                    "posted": item.created_at.date().isoformat(),
                    "about": _clip(item.description_en, 200),
                }
            )
        return {"total": page.total, "results": results, **({"note": note} if note else {})}


def _pick(ids: list[str], found: dict[str, Any]) -> list[Any]:
    """Entries the model chose, in its order, limited to what the tools really returned."""
    picked = []
    for raw in dict.fromkeys(ids):
        try:
            key = str(uuid.UUID(raw))
        except ValueError:
            continue
        if key in found:
            picked.append(found[key])
    return picked[:MAX_CARDS]


@router.post("/ask", response_model=AskResponse)
def ask(
    payload: AskRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    storage: PhotoStorage | None = Depends(get_storage),
    profile: Profile = Depends(get_current_profile),
    agent: SearchAgent = Depends(get_search_agent),
    geocoder: Geocoder = Depends(get_geocoder),
) -> AskResponse:
    check_ai_rate_limit(
        db,
        profile,
        settings,
        feature=FEATURE,
        limits=(settings.ai_chat_turns_per_hour, settings.ai_chat_turns_per_day),
    )
    usage = AIUsage(profile_id=profile.id, feature=FEATURE, outcome="pending")
    db.add(usage)
    db.commit()

    categories = db.scalars(
        select(Category).where(Category.is_active.is_(True)).order_by(Category.sort_order)
    ).all()
    directory = [c for c in categories if c.kind == CategoryKind.BUSINESS]
    marketplace = [c for c in categories if c.kind == CategoryKind.MARKETPLACE]
    labels = category_labels(marketplace)
    tools = DatabaseTools(
        db,
        settings,
        storage,
        profile,
        {c.slug for c in directory},
        {c.slug for c in marketplace},
        geocoder,
    )

    def record(outcome: str, result: SearchUsage | None) -> None:
        usage.outcome = outcome
        if result is not None:
            for name in (
                "model",
                "request_id",
                "input_tokens",
                "output_tokens",
                "cache_read_tokens",
                "cost_usd",
                "latency_ms",
            ):
                setattr(usage, name, getattr(result, name))
        db.commit()

    try:
        result = agent.answer(
            [ChatMessage(m.role, m.content) for m in payload.messages],
            tools,
            [CategoryChoice(c.slug, c.name_en) for c in directory],
            [CategoryChoice(c.slug, labels[c.id]) for c in marketplace],
            payload.lang.value,
            date.today().isoformat(),
        )
    except SearchError as exc:
        record(exc.outcome, exc.usage)
        raise ai_error(
            status.HTTP_502_BAD_GATEWAY,
            "ai_error",
            "The assistant couldn't answer just now. Please try again.",
        ) from exc

    record("ok", result.usage)
    return AskResponse(
        reply=result.answer.reply.strip()[:2000] or "…",
        businesses=_pick(result.answer.business_ids, tools.businesses),
        listings=_pick(result.answer.listing_ids, tools.listings),
    )
