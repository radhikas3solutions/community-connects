import re
import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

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
from app.schemas.business import _normalize_phone, is_callable_phone
from app.schemas.category import CategoryOut

MAX_PRICE_CENTS = 10_000_000  # $100,000 per item: a sanity cap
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


def _website(v: str | None) -> str | None:
    if v is None:
        return None
    if not re.match(r"^https?://", v, re.I):
        v = f"https://{v}"
    if not re.match(r"^https?://[^\s/$.?#][^\s]*\.[^\s]+$", v, re.I):
        raise ValueError("Enter a valid website address")
    return v


# ---------------------------------------------------------------- vendors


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
    city: str | None = Field(default=None, max_length=80)
    zip_code: str | None = Field(default=None, pattern=r"^\d{5}(-\d{4})?$")
    service_area: str | None = Field(default=None, max_length=200)
    offers_pickup: bool | None = None
    offers_delivery: bool | None = None
    offers_shipping: bool | None = None
    policies: str | None = Field(default=None, max_length=5000)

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
        "city",
        "zip_code",
        "service_area",
        "policies",
        mode="before",
    )
    @classmethod
    def _strip(cls, v: object) -> object:
        return _clean(v)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        v = _normalize_phone(v)
        if v is not None and not is_callable_phone(v):
            raise ValueError("Enter a 10-digit US phone number, like 703-555-0123")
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
    # Optional custom address: askmitra.ai/marketplace/<slug>. Made from the name when left out.
    slug: str | None = Field(default=None, pattern=SLUG_PATTERN)
    # Turn an existing directory entry (that this person added) into a storefront.
    business_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _check(self) -> "VendorCreate":
        if not (self.phone or self.whatsapp or self.email):
            raise ValueError("Add a phone, WhatsApp or email so buyers can reach you")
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
    is_verified: bool
    logo_url: str | None = None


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
    zip_code: str | None
    service_area: str | None
    offers_pickup: bool
    offers_delivery: bool
    offers_shipping: bool
    policies: str | None
    business_id: uuid.UUID | None
    banner_url: str | None = None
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
    position: int | None = Field(default=None, ge=0, le=10_000)

    @field_validator(
        "title_en", "title_te", "description_en", "description_te", "price_unit", mode="before"
    )
    @classmethod
    def _strip(cls, v: object) -> object:
        return _clean(v)

    @field_validator("sale_mode")
    @classmethod
    def _contact_only(cls, v: SaleMode | None) -> SaleMode | None:
        # In-app checkout arrives with Stripe Connect (docs/VENDOR_MARKETPLACE.md, phase 4).
        if v is not None and v != SaleMode.CONTACT:
            raise ValueError("Checkout in AskMitra isn't available yet")
        return v


class ProductCreate(ProductBase):
    kind: ProductKind = ProductKind.PRODUCT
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
    position: int
    category: CategoryOut | None
    vendor: VendorSummaryOut
    images: list[ProductImageOut] = Field(default_factory=list)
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
