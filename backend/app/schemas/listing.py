import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import ItemCondition, Language, ListingStatus, ListingType
from app.schemas.category import CategoryOut
from app.schemas.common import (
    CURRENCY_PATTERN,
    POSTCODE_PATTERN,
    GeoPoint,
    ORMModel,
    country_code,
    currency_code,
)
from app.schemas.profile import PublicProfileOut

# A sanity cap in the currency's smallest unit ($10M, or 10M INR / JPY).
MAX_PRICE_CENTS = 1_000_000_000


class ListingBase(BaseModel):
    category_id: int | None = None
    condition: ItemCondition | None = None
    title_en: str | None = Field(default=None, min_length=3, max_length=140)
    title_te: str | None = Field(default=None, min_length=2, max_length=280)
    description_en: str | None = Field(default=None, max_length=5000)
    description_te: str | None = Field(default=None, max_length=10000)
    price_cents: int | None = Field(default=None, ge=0, le=MAX_PRICE_CENTS)
    is_negotiable: bool = False
    currency: str | None = Field(default=None, pattern=CURRENCY_PATTERN)  # ISO 4217
    city: str | None = Field(default=None, max_length=80)
    zip_code: str | None = Field(default=None, pattern=POSTCODE_PATTERN)
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")  # ISO 3166-1 alpha-2
    # Rounded to about 1 km before it's stored (the seller's home stays private).
    location: GeoPoint | None = None
    # Category details (size, brand, ISBN…): keys from the category's attributes; others dropped.
    attributes: dict[str, Any] | None = Field(default=None, max_length=40)

    @field_validator("country", mode="before")
    @classmethod
    def _country(cls, v: object) -> object:
        return country_code(v)

    @field_validator("currency", mode="before")
    @classmethod
    def _currency(cls, v: object) -> object:
        return currency_code(v)


# Listing types that must show a price before they go live.
PRICED = (ListingType.SELL, ListingType.RENT)


class ListingCreate(ListingBase):
    listing_type: ListingType
    currency: str = Field(default="USD", pattern=CURRENCY_PATTERN)
    source_language: Language = Language.EN

    @model_validator(mode="after")
    def _check(self) -> "ListingCreate":
        if not (self.title_en or self.title_te):
            raise ValueError("A title in English or Telugu is required")
        if self.listing_type == ListingType.FREE:
            if self.price_cents not in (None, 0):
                raise ValueError("Free listings cannot have a price")
            self.price_cents = 0
        elif self.listing_type in PRICED and self.price_cents is None:
            raise ValueError("Items for sale or rent need a price")
        return self


class ListingUpdate(ListingBase):
    # Owners may only move between these; moderation states are set by staff.
    status: ListingStatus | None = None

    @model_validator(mode="after")
    def _check_status(self) -> "ListingUpdate":
        allowed = {
            ListingStatus.DRAFT,
            ListingStatus.ACTIVE,
            ListingStatus.RESERVED,
            ListingStatus.SOLD,
        }
        if self.status is not None and self.status not in allowed:
            raise ValueError(f"status must be one of {sorted(s.value for s in allowed)}")
        return self


class ListingImageOut(BaseModel):
    id: uuid.UUID
    url: str
    width: int
    height: int


class ListingOut(ORMModel):
    id: uuid.UUID
    listing_type: ListingType
    status: ListingStatus
    condition: ItemCondition | None
    source_language: Language
    title_en: str | None
    title_te: str | None
    description_en: str | None
    description_te: str | None
    price_cents: int | None
    currency: str
    is_negotiable: bool
    attributes: dict[str, Any] = Field(default_factory=dict)
    city: str | None
    zip_code: str | None
    country: str | None = None
    # Populated from the query's lat/lng columns, not from the raw PostGIS value on the model.
    location: GeoPoint | None = Field(default=None, validation_alias="_computed_location")
    distance_km: float | None = None
    # Signed, expiring URLs; filled in by the route (the ORM objects only hold storage paths).
    images: list[ListingImageOut] = Field(default_factory=list, validation_alias="_signed_images")
    # Claude's suggestion when the listing was AI-drafted (shown to the seller while editing).
    ai_confidence: float | None = None
    ai_price_low_cents: int | None = None
    ai_price_high_cents: int | None = None
    category: CategoryOut | None
    owner: PublicProfileOut
    created_at: datetime
    updated_at: datetime
