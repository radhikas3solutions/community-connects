import uuid

from pydantic import BaseModel

from app.models.enums import ListingType


class ListingPin(BaseModel):
    id: uuid.UUID
    title_en: str | None
    title_te: str | None
    price_cents: int | None
    currency: str
    listing_type: ListingType
    city: str | None
    lat: float  # already rounded to about 1 km when the listing was saved
    lng: float
    image_url: str | None = None  # the first photo, signed


class VendorPin(BaseModel):
    slug: str
    name: str
    name_te: str | None
    city: str | None
    country: str | None
    category_slug: str | None
    is_verified: bool
    lat: float  # rounded to about 1 km when the shop hides its exact address
    lng: float
    logo_url: str | None = None  # signed


class MapPins(BaseModel):
    listings: list[ListingPin]
    vendors: list[VendorPin]
    truncated: bool  # more pins than the limit in this box: zoom in to see them all
