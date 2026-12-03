"""Listing quality score (0-100): how complete a listing is, with what to improve.

Deterministic and explainable: each part has a maximum and a tip code the site translates. It
measures completeness only; it is not a ranking or a sales prediction. Weights follow the
enhancement brief (title 15, description 15, photos 20, details 15, price 10, findability 10,
pickup 10, policy 5).
"""

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.models import Listing
from app.models.enums import ListingStatus, ListingType
from app.services import attributes


@dataclass
class Part:
    key: str
    points: int
    max: int
    tips: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)  # detail field keys still empty


@dataclass
class Quality:
    score: int
    parts: list[Part]


def _length(*texts: str | None) -> int:
    return max((len(t.strip()) for t in texts if t), default=0)


def score_listing(db: Session, listing: Listing) -> Quality:
    parts: list[Part] = []

    title = _length(listing.title_en, listing.title_te)
    if title == 0:
        parts.append(Part("title", 0, 15, ["title_missing"]))
    elif title < 20:
        parts.append(Part("title", 9, 15, ["title_short"]))
    else:
        parts.append(Part("title", 15, 15))

    description = _length(listing.description_en, listing.description_te)
    if description == 0:
        parts.append(Part("description", 0, 15, ["description_missing"]))
    elif description < 120:
        parts.append(Part("description", 8, 15, ["description_short"]))
    else:
        parts.append(Part("description", 15, 15))

    photos = len(listing.images)
    photo_points = [0, 8, 14][photos] if photos < 3 else 20
    parts.append(Part("photos", photo_points, 20, [] if photos >= 3 else ["photos_more"]))

    defs = attributes.definitions(db, listing.category_id)
    filled = listing.attributes or {}
    if listing.category_id is None:
        parts.append(Part("details", 0, 15, ["category_missing"]))
    elif not defs:
        parts.append(Part("details", 15, 15))
    else:
        missing = [a.key for a in defs if a.key not in filled]
        points = round(15 * (len(defs) - len(missing)) / len(defs))
        if any(a.required and a.key not in filled for a in defs):
            points = min(points, 5)
        parts.append(Part("details", points, 15, ["details_missing"] if missing else [], missing))

    if listing.listing_type in (ListingType.SELL, ListingType.RENT) and listing.price_cents is None:
        parts.append(Part("price", 0, 10, ["price_missing"]))
    else:
        parts.append(Part("price", 10, 10))

    find_points, find_tips = 0, []
    if listing.category_id is not None:
        find_points += 4
    else:
        find_tips.append("category_missing")
    if listing.title_te and listing.title_en:
        find_points += 6
    else:
        find_tips.append("bilingual_missing")
    parts.append(Part("findability", find_points, 10, find_tips))

    if listing.location is not None:
        parts.append(Part("pickup", 10, 10))
    elif listing.city or listing.zip_code:
        parts.append(Part("pickup", 7, 10, ["pickup_map"]))
    else:
        parts.append(Part("pickup", 0, 10, ["pickup_missing"]))

    ok = listing.status not in (ListingStatus.REMOVED, ListingStatus.PENDING_REVIEW)
    parts.append(Part("policy", 5 if ok else 0, 5, [] if ok else ["policy_review"]))

    return Quality(score=sum(p.points for p in parts), parts=parts)
