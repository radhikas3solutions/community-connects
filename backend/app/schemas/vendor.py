import re
import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.phone import normalize_phone
from app.models.enums import (
    InquiryKind,
    InquiryStatus,
    Plan,
    ProductKind,
    ProductStatus,
    SaleMode,
    VendorRole,
    VendorStatus,
)
from app.schemas.business import _normalize_phone
from app.schemas.category import CategoryOut
from app.schemas.common import (
    CURRENCY_PATTERN,
    POSTCODE_PATTERN,
    GeoPoint,
    country_code,
    currency_code,
)

# A sanity cap in the currency's smallest unit. High enough for currencies with small units
# (10,000,000 INR or JPY), still catches a slipped finger.
MAX_PRICE_CENTS = 1_000_000_000
SLUG_PATTERN = r"^[a-z0-9](?:[a-z0-9-]{1,62}[a-z0-9])$"
# Slugs that would clash with pages under /shop or look official.
RESERVED_SLUGS = {"new", "join", "admin", "search", "category", "c", "p", "askmitra", "help"}
VENDOR_EDITABLE_STATUSES = (
    ProductStatus.DRAFT,
    ProductStatus.ACTIVE,
    ProductStatus.HIDDEN,
    ProductStatus.SOLD_OUT,
)


def _clean(value: object) -> object:
    if not isinstance(value, str):
        return value
    value = value.strip()
    return value or None


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:60].strip("-")


CONTACT_MISSING = (
    "Add a phone, WhatsApp, Instagram, Facebook, email or website so buyers can reach you"
)


def _website(v: str | None) -> str | None:
    if v is None:
        return None
    if not re.match(r"^https?://", v, re.I):
        v = f"https://{v}"
    if not re.match(r"^https?://[^\s/$.?#][^\s]*\.[^\s]+$", v, re.I):
        raise ValueError("Enter a valid website address")
    return v


# ---------------------------------------------------------------- vendors

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def clean_hours(v: object) -> dict[str, list[list[str]]] | None:
    """Opening hours: {"mon": [["09:00", "13:00"], ["14:00", "18:00"]]}. Up to 3 ranges a day,
    in order and not overlapping; "24:00" may close a day. Days left out are closed. An empty
    week means hours aren't set."""
    if v is None:
        return None
    if not isinstance(v, dict):
        raise ValueError("Opening hours must list days")
    out: dict[str, list[list[str]]] = {}
    for day, ranges in v.items():
        if day not in DAYS:
            raise ValueError(f"Unknown day: {day}")
        if not isinstance(ranges, list) or len(ranges) > 3:
            raise ValueError("Up to 3 opening times a day")
        cleaned: list[list[str]] = []
        for r in ranges:
            if not isinstance(r, list | tuple) or len(r) != 2:
                raise ValueError("Each opening time needs a start and an end")
            start, end = (str(x).strip() for x in r)
            if not _TIME.match(start) or not (_TIME.match(end) or end == "24:00"):
                raise ValueError("Use times like 09:00 and 18:30")
            if end <= start:
                raise ValueError("Closing time must be after opening time")
            if cleaned and start < cleaned[-1][1]:
                raise ValueError("Opening times overlap")
            cleaned.append([start, end])
        if cleaned:
            out[day] = cleaned
    return {d: out[d] for d in DAYS if d in out} or None


class VendorBase(BaseModel):
    category_id: int | None = None
    name: str | None = Field(default=None, min_length=2, max_length=120)
    name_te: str | None = Field(default=None, max_length=240)
    tagline: str | None = Field(default=None, max_length=160)
    about_en: str | None = Field(default=None, max_length=5000)
    about_te: str | None = Field(default=None, max_length=10000)
    phone: str | None = None
    whatsapp: str | None = None
    email: str | None = Field(default=None, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    website: str | None = Field(default=None, max_length=500)
    instagram: str | None = Field(default=None, max_length=100)
    facebook: str | None = Field(default=None, max_length=500)
    address_line1: str | None = Field(default=None, max_length=200)
    address_line2: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=80)
    region: str | None = Field(default=None, max_length=80)  # state / province
    zip_code: str | None = Field(default=None, pattern=POSTCODE_PATTERN)
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")  # ISO 3166-1 alpha-2
    # False: buyers see the area (about 1 km), not the street. For shops run from home.
    show_exact_address: bool | None = None
    service_area: str | None = Field(default=None, max_length=200)
    offers_pickup: bool | None = None
    offers_delivery: bool | None = None
    offers_shipping: bool | None = None
    policies: str | None = Field(default=None, max_length=5000)
    hours: dict[str, list[list[str]]] | None = None
    hours_note: str | None = Field(default=None, max_length=200)

    @field_validator("hours", mode="before")
    @classmethod
    def _hours(cls, v: object) -> object:
        return clean_hours(v)

    @field_validator(
        "name",
        "name_te",
        "tagline",
        "about_en",
        "about_te",
        "email",
        "website",
        "instagram",
        "facebook",
        "address_line1",
        "address_line2",
        "city",
        "region",
        "zip_code",
        "service_area",
        "policies",
        "hours_note",
        mode="before",
    )
    @classmethod
    def _strip(cls, v: object) -> object:
        return _clean(v)

    @field_validator("country", mode="before")
    @classmethod
    def _country(cls, v: object) -> object:
        return country_code(v)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        # Any country; stored as typed ("+91 77023 45678"). A bare 10-digit number is US/Canada.
        v = _normalize_phone(v)
        if v is not None and normalize_phone(v) is None:
            raise ValueError("Enter a valid phone number with its country code")
        return v

    @field_validator("whatsapp")
    @classmethod
    def _whatsapp(cls, v: str | None) -> str | None:
        return _normalize_phone(v)

    @field_validator("website", "facebook")
    @classmethod
    def _url(cls, v: str | None) -> str | None:
        return _website(v)

    @field_validator("instagram")
    @classmethod
    def _instagram(cls, v: str | None) -> str | None:
        if v is None:
            return None
        handle = re.sub(r"^(https?://)?(www\.)?instagram\.com/", "", v, flags=re.I)
        handle = handle.strip("/").lstrip("@")
        if not re.match(r"^[A-Za-z0-9._]{1,30}$", handle):
            raise ValueError("Enter an Instagram handle, like @lakshmi_sarees")
        return handle


class VendorCreate(VendorBase):
    name: str = Field(min_length=2, max_length=120)
    category_id: int
    # A real street address, checked with the geocoder, so buyers can find the shop on the map.
    address_line1: str = Field(min_length=1, max_length=200)
    city: str = Field(min_length=1, max_length=80)
    country: str = Field(pattern=r"^[A-Z]{2}$")
    # Optional custom address: askmitra.ai/marketplace/<slug>. Made from the name when left out.
    slug: str | None = Field(default=None, pattern=SLUG_PATTERN)
    # Turn an existing directory entry (that this person added) into a storefront.
    business_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _check(self) -> "VendorCreate":
        # Many small shops sell only on Instagram or WhatsApp: any one way to reach them is enough.
        v = self
        if not any((v.phone, v.whatsapp, v.email, v.instagram, v.facebook, v.website)):
            raise ValueError(CONTACT_MISSING)
        if self.slug in RESERVED_SLUGS:
            raise ValueError("That shop address is reserved. Pick another one.")
        return self


class VendorUpdate(VendorBase):
    slug: str | None = Field(default=None, pattern=SLUG_PATTERN)

    @model_validator(mode="after")
    def _check(self) -> "VendorUpdate":
        if self.slug in RESERVED_SLUGS:
            raise ValueError("That shop address is reserved. Pick another one.")
        return self


class VendorReview(BaseModel):
    action: Literal["approve", "reject", "suspend"]
    note: str | None = Field(default=None, max_length=500)
    is_verified: bool | None = None


class VendorSummaryOut(BaseModel):
    """The vendor as shown on a product card."""

    id: uuid.UUID
    slug: str
    name: str
    name_te: str | None
    city: str | None
    country: str | None = None
    is_verified: bool
    logo_url: str | None = None
    # The map pin; about 1 km off when the shop hides its exact address.
    location: GeoPoint | None = None


class VendorOut(VendorSummaryOut):
    status: VendorStatus
    category: CategoryOut | None
    tagline: str | None
    about_en: str | None
    about_te: str | None
    phone: str | None
    whatsapp: str | None
    email: str | None
    website: str | None
    instagram: str | None
    facebook: str | None
    address_line1: str | None  # hidden (None) from the public when show_exact_address is off
    address_line2: str | None
    region: str | None
    zip_code: str | None
    formatted_address: str | None  # the geocoder's full address (hidden like address_line1)
    show_exact_address: bool
    address_verified: bool  # the address was found on the map
    service_area: str | None
    offers_pickup: bool
    offers_delivery: bool
    offers_shipping: bool
    policies: str | None
    hours: dict[str, list[list[str]]] | None = None
    hours_note: str | None = None
    business_id: uuid.UUID | None
    banner_url: str | None = None
    follower_count: int = 0
    following: bool | None = None  # signed-in viewers only
    product_count: int = 0
    plan: Plan = Plan.FREE  # the plan whose limits apply now
    # For the vendor's own members (and staff) only.
    my_role: VendorRole | None = None
    can_edit: bool = False
    review_note: str | None = None
    new_inquiries: int | None = None
    # Members only: the social inbox is switched on for this shop, and its unread count.
    inbox_enabled: bool = False
    inbox_unread: int | None = None
    created_at: datetime


# ---------------------------------------------------------------- products


class ProductBase(BaseModel):
    category_id: int | None = None
    kind: ProductKind | None = None
    sale_mode: SaleMode | None = None
    title_en: str | None = Field(default=None, min_length=2, max_length=140)
    title_te: str | None = Field(default=None, min_length=2, max_length=280)
    description_en: str | None = Field(default=None, max_length=5000)
    description_te: str | None = Field(default=None, max_length=10000)
    price_cents: int | None = Field(default=None, ge=0, le=MAX_PRICE_CENTS)
    compare_at_cents: int | None = Field(default=None, ge=0, le=MAX_PRICE_CENTS)
    price_unit: str | None = Field(default=None, max_length=40)
    min_order_qty: int | None = Field(default=None, ge=1, le=100_000)
    stock_qty: int | None = Field(default=None, ge=0, le=1_000_000)
    is_vegetarian: bool | None = None
    # Category details (size, material…); keys outside the category's fields are dropped.
    attributes: dict[str, Any] | None = Field(default=None, max_length=40)
    position: int | None = Field(default=None, ge=0, le=10_000)
    currency: str | None = Field(default=None, pattern=CURRENCY_PATTERN)  # ISO 4217

    @field_validator(
        "title_en", "title_te", "description_en", "description_te", "price_unit", mode="before"
    )
    @classmethod
    def _strip(cls, v: object) -> object:
        return _clean(v)

    @field_validator("currency", mode="before")
    @classmethod
    def _currency(cls, v: object) -> object:
        return currency_code(v)

    @field_validator("sale_mode")
    @classmethod
    def _contact_only(cls, v: SaleMode | None) -> SaleMode | None:
        # In-app checkout arrives with Stripe Connect (docs/VENDOR_MARKETPLACE.md, phase 4).
        if v is not None and v != SaleMode.CONTACT:
            raise ValueError("Checkout in AskMitra isn't available yet")
        return v


class ProductCreate(ProductBase):
    kind: ProductKind = ProductKind.PRODUCT
    currency: str = Field(default="USD", pattern=CURRENCY_PATTERN)
    status: Literal["draft", "active"] = "draft"

    @model_validator(mode="after")
    def _check(self) -> "ProductCreate":
        if not (self.title_en or self.title_te):
            raise ValueError("A title in English or Telugu is required")
        return self


class ProductUpdate(ProductBase):
    status: ProductStatus | None = None

    @model_validator(mode="after")
    def _check_status(self) -> "ProductUpdate":
        if self.status is not None and self.status not in VENDOR_EDITABLE_STATUSES:
            allowed = sorted(s.value for s in VENDOR_EDITABLE_STATUSES)
            raise ValueError(f"status must be one of {allowed}")
        return self


class ProductModeration(BaseModel):
    action: Literal["take_down", "restore"]
    note: str | None = Field(default=None, max_length=500)


class ProductImageOut(BaseModel):
    id: uuid.UUID
    url: str
    width: int
    height: int


class VariantIn(BaseModel):
    id: uuid.UUID | None = None  # keep an existing option; omit for a new one
    options: dict[str, Any] = Field(max_length=4)
    sku: str | None = Field(default=None, max_length=64)
    barcode: str | None = Field(default=None, max_length=64)
    price_cents: int | None = Field(default=None, ge=0, le=MAX_PRICE_CENTS)
    compare_at_cents: int | None = Field(default=None, ge=0, le=MAX_PRICE_CENTS)
    cost_cents: int | None = Field(default=None, ge=0, le=MAX_PRICE_CENTS)
    stock_qty: int | None = Field(default=None, ge=0, le=1_000_000)
    is_active: bool = True


class VariantsIn(BaseModel):
    variants: list[VariantIn] = Field(max_length=100)


class GenerateVariantsIn(BaseModel):
    """Every combination of these values, e.g. {"size": ["s", "m"], "color": ["Red", "Blue"]}."""

    values: dict[str, list[str]] = Field(max_length=3)
    price_cents: int | None = Field(default=None, ge=0, le=MAX_PRICE_CENTS)
    stock_qty: int | None = Field(default=None, ge=0, le=1_000_000)


class VariantOut(BaseModel):
    id: uuid.UUID
    options: dict[str, Any]
    label: str
    sku: str | None
    price_cents: int | None  # null = the item's price
    compare_at_cents: int | None
    stock_qty: int | None
    is_active: bool
    # Shop members only:
    barcode: str | None = None
    cost_cents: int | None = None


class ProductOut(BaseModel):
    id: uuid.UUID
    kind: ProductKind
    status: ProductStatus
    sale_mode: SaleMode
    title_en: str | None
    title_te: str | None
    description_en: str | None
    description_te: str | None
    price_cents: int | None
    compare_at_cents: int | None
    currency: str
    price_unit: str | None
    min_order_qty: int | None
    stock_qty: int | None
    is_vegetarian: bool | None
    attributes: dict[str, Any] = Field(default_factory=dict)
    position: int
    category: CategoryOut | None
    vendor: VendorSummaryOut
    images: list[ProductImageOut] = Field(default_factory=list)
    # Active options for shoppers; every option (with cost and barcode) for the shop.
    variants: list[VariantOut] = Field(default_factory=list)
    review_note: str | None = None  # members and staff only
    is_featured: bool = False  # boosted right now
    plan_hidden: bool = False  # members only: hidden because the shop is over its plan limit
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------- inquiries


class InquiryCreate(BaseModel):
    kind: InquiryKind = InquiryKind.QUESTION
    product_id: uuid.UUID | None = None
    message: str = Field(min_length=2, max_length=3000)
    quantity: int | None = Field(default=None, ge=1, le=10_000)
    event_date: date | None = None
    guest_count: int | None = Field(default=None, ge=1, le=100_000)
    budget_cents: int | None = Field(default=None, ge=0, le=MAX_PRICE_CENTS)
    contact_name: str | None = Field(default=None, max_length=80)
    contact_phone: str | None = None
    contact_email: str | None = Field(
        default=None, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    )

    @field_validator("message", "contact_name", "contact_email", mode="before")
    @classmethod
    def _strip(cls, v: object) -> object:
        return _clean(v)

    @field_validator("contact_phone")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        return _normalize_phone(v)

    @model_validator(mode="after")
    def _check(self) -> "InquiryCreate":
        if self.kind == InquiryKind.CATERING and not (self.event_date and self.guest_count):
            raise ValueError("Add the event date and number of guests")
        if self.event_date is not None and self.event_date < date.today():
            raise ValueError("The event date is in the past")
        return self


class InquiryUpdate(BaseModel):
    status: InquiryStatus | None = None
    vendor_note: str | None = Field(default=None, max_length=1000)


class InquiryProductOut(BaseModel):
    id: uuid.UUID
    title_en: str | None
    title_te: str | None


class InquiryOut(BaseModel):
    id: uuid.UUID
    kind: InquiryKind
    status: InquiryStatus
    message: str
    quantity: int | None
    event_date: date | None
    guest_count: int | None
    budget_cents: int | None
    contact_name: str | None
    contact_phone: str | None
    contact_email: str | None
    vendor_note: str | None = None  # the vendor's own notes; never shown to the buyer
    product: InquiryProductOut | None
    vendor: VendorSummaryOut
    created_at: datetime


class ProductDraftOut(BaseModel):
    """An AI-drafted shop item (saved as a draft) and the options the AI saw, for review."""

    product: ProductOut
    suggested_options: dict[str, list[str]]


class HubCatalogueOut(BaseModel):
    live: int
    drafts: int
    hidden: int
    plan_hidden: int
    out_of_stock: int
    low_stock: int
    no_photo: int
    no_telugu: int
    no_price: int


class HubMessagesOut(BaseModel):
    new_inquiries: int
    waiting_over_a_day: int
    unread_chats: int


class HubTipOut(BaseModel):
    code: str
    count: int
    product_id: uuid.UUID | None


class HubOverviewOut(BaseModel):
    """Business Hub overview. A section is null when the viewer isn't allowed to see it."""

    catalogue: HubCatalogueOut | None
    messages: HubMessagesOut | None
    storefront_missing: list[str] | None
    not_tracked: list[str]
    tips: list[HubTipOut]


class FollowOut(BaseModel):
    following: bool
    follower_count: int
