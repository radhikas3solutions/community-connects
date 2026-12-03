"""Vendor marketplace: storefronts that small businesses run themselves.

A vendor (a saree boutique, a jeweller, a caterer, a restaurant) has a public storefront at
`/marketplace/<slug>`, members who manage it, products and ads, and inquiries from buyers.
"""

import uuid
from datetime import date, datetime
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.category import Category
from app.models.enums import (
    InquiryKind,
    InquiryStatus,
    ProductKind,
    ProductStatus,
    SaleMode,
    VendorPermission,
    VendorRole,
    VendorStatus,
    str_enum,
)
from app.models.profile import Profile

VENDOR_SEARCH_SQL = (
    "setweight(to_tsvector('english', coalesce(name, '')), 'A') || "
    "setweight(to_tsvector('english', coalesce(tagline, '')), 'B') || "
    "setweight(to_tsvector('english', coalesce(about_en, '')), 'C')"
)
PRODUCT_SEARCH_SQL = (
    "setweight(to_tsvector('english', coalesce(title_en, '')), 'A') || "
    "setweight(to_tsvector('english', coalesce(description_en, '')), 'B')"
)


class Vendor(TimestampMixin, Base):
    __tablename__ = "vendors"
    __table_args__ = (
        Index("ix_vendors_status_name", "status", "name"),
        Index("ix_vendors_country", "country"),
        Index("ix_vendors_search_vector", "search_vector", postgresql_using="gin"),
        Index(
            "ix_vendors_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # /marketplace/<slug>
    status: Mapped[VendorStatus] = mapped_column(
        str_enum(VendorStatus, "vendor_status"),
        default=VendorStatus.PENDING_REVIEW,
        server_default=VendorStatus.PENDING_REVIEW.value,
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), index=True
    )
    # The directory entry this storefront belongs to, when there is one.
    business_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("businesses.id", ondelete="SET NULL"), unique=True
    )

    name: Mapped[str] = mapped_column(String(120))
    name_te: Mapped[str | None] = mapped_column(String(240))
    tagline: Mapped[str | None] = mapped_column(String(160))  # "Handloom sarees from Pochampally"
    about_en: Mapped[str | None] = mapped_column(Text)
    about_te: Mapped[str | None] = mapped_column(Text)
    logo_path: Mapped[str | None] = mapped_column(String(255))  # storage object keys
    banner_path: Mapped[str | None] = mapped_column(String(255))

    phone: Mapped[str | None] = mapped_column(String(32))
    whatsapp: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(320))
    website: Mapped[str | None] = mapped_column(String(500))
    instagram: Mapped[str | None] = mapped_column(String(100))  # handle, without "@"
    facebook: Mapped[str | None] = mapped_column(String(500))

    # The shop's street address, checked with the geocoder (app/services/geocode.py) and
    # pinned on the map. Shops working from home can hide the street from the public
    # (show_exact_address=false): buyers then see the area, fuzzed to about 1 km.
    address_line1: Mapped[str | None] = mapped_column(String(200))
    address_line2: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(80))
    region: Mapped[str | None] = mapped_column(String(80))  # state / province
    zip_code: Mapped[str | None] = mapped_column(String(16))
    country: Mapped[str | None] = mapped_column(String(2))  # ISO 3166-1 alpha-2
    formatted_address: Mapped[str | None] = mapped_column(String(300))
    location = mapped_column(Geography(geometry_type="POINT", srid=4326, spatial_index=True))
    address_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    show_exact_address: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    service_area: Mapped[str | None] = mapped_column(String(200))
    offers_pickup: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    offers_delivery: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    offers_shipping: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    policies: Mapped[str | None] = mapped_column(Text)  # returns, cancellations, lead times

    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    review_note: Mapped[str | None] = mapped_column(String(500))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Opening hours by day: {"mon": [["09:00", "18:00"]], ...}; a missing day is closed.
    # None: the shop hasn't set hours (shown as nothing, not as "closed").
    hours: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    hours_note: Mapped[str | None] = mapped_column(String(200))  # "By appointment on Sundays"

    search_vector = mapped_column(TSVECTOR, Computed(VENDOR_SEARCH_SQL, persisted=True))

    category: Mapped[Category | None] = relationship(lazy="joined")
    members: Mapped[list["VendorMember"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", passive_deletes=True
    )


class VendorFollow(Base):
    """A member following a shop: they hear about its new items."""

    __tablename__ = "vendor_follows"
    __table_args__ = (Index("ix_vendor_follows_profile_created", "profile_id", "created_at"),)

    vendor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vendors.id", ondelete="CASCADE"), primary_key=True
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class VendorMember(TimestampMixin, Base):
    __tablename__ = "vendor_members"
    __table_args__ = (UniqueConstraint("vendor_id", "profile_id", name="uq_vendor_members_pair"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vendor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vendors.id", ondelete="CASCADE"), index=True
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[VendorRole] = mapped_column(
        str_enum(VendorRole, "vendor_role"),
        default=VendorRole.OWNER,
        server_default=VendorRole.OWNER.value,
    )
    # Staff only (owners can do everything): VendorPermission values.
    permissions: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")

    def can(self, permission: VendorPermission) -> bool:
        return self.role == VendorRole.OWNER or permission.value in (self.permissions or [])


class VendorInvitation(TimestampMixin, Base):
    """An emailed invitation to join a shop's team. Only a hash of the token is stored."""

    __tablename__ = "vendor_invitations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vendor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vendors.id", ondelete="CASCADE"), index=True
    )
    email: Mapped[str] = mapped_column(String(320))
    permissions: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    invited_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("profiles.id", ondelete="SET NULL")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("profiles.id", ondelete="SET NULL")
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProductImage(TimestampMixin, Base):
    __tablename__ = "product_images"
    __table_args__ = (UniqueConstraint("storage_path", name="uq_product_images_storage_path"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), index=True
    )
    # "vendors/{vendor_id}/{product_id}/{image_id}.jpg" in the private bucket
    storage_path: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(32), default="image/jpeg")
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    size_bytes: Mapped[int] = mapped_column(Integer)
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class ProductVariant(TimestampMixin, Base):
    """One option of a product (size M in red): its own SKU, price, cost and stock.

    `options` holds the variation values keyed by the category's detail fields
    ({"size": "m", "color": "Red"}); `label` is the readable form ("M / Red"). A variant without
    a price uses the product's. Cost is private to the shop.
    """

    __tablename__ = "product_variants"
    __table_args__ = (
        CheckConstraint("price_cents IS NULL OR price_cents >= 0", name="price_non_negative"),
        CheckConstraint(
            "compare_at_cents IS NULL OR compare_at_cents >= 0", name="compare_at_non_negative"
        ),
        CheckConstraint("cost_cents IS NULL OR cost_cents >= 0", name="cost_non_negative"),
        CheckConstraint("stock_qty IS NULL OR stock_qty >= 0", name="stock_non_negative"),
        UniqueConstraint("product_id", "label", name="uq_product_variants_label"),
        Index(
            "uq_product_variants_vendor_sku",
            "vendor_id",
            "sku",
            unique=True,
            postgresql_where=text("sku IS NOT NULL"),
        ),
        Index("ix_product_variants_product_position", "product_id", "position"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    vendor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vendors.id", ondelete="CASCADE"), index=True
    )
    options: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    label: Mapped[str] = mapped_column(String(120))
    sku: Mapped[str | None] = mapped_column(String(64))
    barcode: Mapped[str | None] = mapped_column(String(64))
    price_cents: Mapped[int | None] = mapped_column(Integer)
    compare_at_cents: Mapped[int | None] = mapped_column(Integer)
    cost_cents: Mapped[int | None] = mapped_column(Integer)
    stock_qty: Mapped[int | None] = mapped_column(Integer)  # null = not tracked
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")


class Product(TimestampMixin, Base):
    """Something a vendor offers: a product, an ad, a dish, a catering package or a service."""

    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("price_cents IS NULL OR price_cents >= 0", name="price_non_negative"),
        CheckConstraint(
            "compare_at_cents IS NULL OR compare_at_cents >= 0", name="compare_at_non_negative"
        ),
        CheckConstraint("stock_qty IS NULL OR stock_qty >= 0", name="stock_non_negative"),
        CheckConstraint("title_en IS NOT NULL OR title_te IS NOT NULL", name="has_title"),
        Index("ix_products_vendor_status", "vendor_id", "status"),
        Index("ix_products_status_created", "status", "created_at"),
        Index("ix_products_search_vector", "search_vector", postgresql_using="gin"),
        *(
            Index(
                f"ix_products_{col}_trgm",
                col,
                postgresql_using="gin",
                postgresql_ops={col: "gin_trgm_ops"},
            )
            for col in ("title_en", "title_te")
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vendor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vendors.id", ondelete="CASCADE"), index=True
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), index=True
    )
    kind: Mapped[ProductKind] = mapped_column(
        str_enum(ProductKind, "product_kind"),
        default=ProductKind.PRODUCT,
        server_default=ProductKind.PRODUCT.value,
    )
    status: Mapped[ProductStatus] = mapped_column(
        str_enum(ProductStatus, "product_status"),
        default=ProductStatus.DRAFT,
        server_default=ProductStatus.DRAFT.value,
    )
    sale_mode: Mapped[SaleMode] = mapped_column(
        str_enum(SaleMode, "sale_mode"),
        default=SaleMode.CONTACT,
        server_default=SaleMode.CONTACT.value,
    )

    title_en: Mapped[str | None] = mapped_column(String(140))
    title_te: Mapped[str | None] = mapped_column(String(280))
    description_en: Mapped[str | None] = mapped_column(Text)
    description_te: Mapped[str | None] = mapped_column(Text)

    price_cents: Mapped[int | None] = mapped_column(Integer)  # null = "ask for price"
    compare_at_cents: Mapped[int | None] = mapped_column(Integer)  # the "was" price on sale
    currency: Mapped[str] = mapped_column(String(3), default="USD", server_default="USD")
    price_unit: Mapped[str | None] = mapped_column(String(40))  # "per person", "per tray"
    min_order_qty: Mapped[int | None] = mapped_column(Integer)  # caterers: "minimum 25 guests"
    stock_qty: Mapped[int | None] = mapped_column(Integer)  # null = not tracked
    is_vegetarian: Mapped[bool | None] = mapped_column(Boolean)
    # Category details (size, material…), keyed by CategoryAttribute.key.
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    review_note: Mapped[str | None] = mapped_column(String(500))  # moderator's takedown reason
    # Hidden because the shop is over its plan's item limit (after a downgrade). Not deleted:
    # it comes back when the vendor upgrades or makes room.
    plan_hidden: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    search_vector = mapped_column(TSVECTOR, Computed(PRODUCT_SEARCH_SQL, persisted=True))

    vendor: Mapped[Vendor] = relationship(lazy="joined")
    category: Mapped[Category | None] = relationship(lazy="joined")
    images: Mapped[list[ProductImage]] = relationship(
        lazy="selectin",
        order_by=ProductImage.position,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    variants: Mapped[list[ProductVariant]] = relationship(
        lazy="selectin",
        order_by=(ProductVariant.position, ProductVariant.created_at),
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Inquiry(TimestampMixin, Base):
    """A buyer's message to a vendor: a question, an order request or a catering request."""

    __tablename__ = "inquiries"
    __table_args__ = (
        CheckConstraint("quantity IS NULL OR quantity > 0", name="quantity_positive"),
        CheckConstraint("guest_count IS NULL OR guest_count > 0", name="guests_positive"),
        Index("ix_inquiries_vendor_created", "vendor_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vendor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vendors.id", ondelete="CASCADE"))
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("products.id", ondelete="SET NULL"), index=True
    )
    buyer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[InquiryKind] = mapped_column(str_enum(InquiryKind, "inquiry_kind"))
    status: Mapped[InquiryStatus] = mapped_column(
        str_enum(InquiryStatus, "inquiry_status"),
        default=InquiryStatus.NEW,
        server_default=InquiryStatus.NEW.value,
    )
    message: Mapped[str] = mapped_column(Text)
    quantity: Mapped[int | None] = mapped_column(Integer)
    event_date: Mapped[date | None] = mapped_column(Date)
    guest_count: Mapped[int | None] = mapped_column(Integer)
    budget_cents: Mapped[int | None] = mapped_column(Integer)
    # How the vendor should reach the buyer (copied so it survives profile edits).
    contact_name: Mapped[str | None] = mapped_column(String(80))
    contact_phone: Mapped[str | None] = mapped_column(String(32))
    contact_email: Mapped[str | None] = mapped_column(String(320))
    vendor_note: Mapped[str | None] = mapped_column(String(1000))  # private, for the vendor

    buyer: Mapped[Profile] = relationship(lazy="joined")
    product: Mapped[Product | None] = relationship(lazy="joined")
    vendor: Mapped[Vendor] = relationship(lazy="joined")
