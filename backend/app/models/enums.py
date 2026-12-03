from enum import StrEnum

from sqlalchemy import Enum as SAEnum


class UserRole(StrEnum):
    USER = "user"
    BUSINESS = "business"
    MODERATOR = "moderator"
    ADMIN = "admin"


class Language(StrEnum):
    EN = "en"
    TE = "te"


class CategoryKind(StrEnum):
    MARKETPLACE = "marketplace"  # items bought / sold / given away
    BUSINESS = "business"  # directory of local businesses & professionals
    COMMUNITY = "community"  # deals, jobs, movies, events (Phase 4)
    SHOP = "shop"  # vendor storefronts: clothing, jewelry, decor, food, caterers


class AttributeKind(StrEnum):
    TEXT = "text"
    NUMBER = "number"
    SELECT = "select"
    BOOLEAN = "boolean"


class ListingType(StrEnum):
    SELL = "sell"
    BUY = "buy"  # "wanted" posts
    FREE = "free"
    RENT = "rent"  # an item or a place for rent; priced like a sale


class ListingStatus(StrEnum):
    DRAFT = "draft"
    PENDING_REVIEW = "pending_review"
    ACTIVE = "active"
    RESERVED = "reserved"  # promised to someone; still visible, not yet handed over
    SOLD = "sold"
    REMOVED = "removed"


class ItemCondition(StrEnum):
    NEW = "new"
    LIKE_NEW = "like_new"
    GOOD = "good"
    FAIR = "fair"
    FOR_PARTS = "for_parts"


def str_enum(enum_cls: type[StrEnum], name: str) -> SAEnum:
    """Store enums as VARCHAR + CHECK constraint (easier to evolve than native PG enums)."""
    return SAEnum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda e: [m.value for m in e],
        validate_strings=True,
    )


class EntryKind(StrEnum):
    BUSINESS = "business"  # a shop, clinic, restaurant, firm: public address and phone
    # A helper, tutor or tailor working from home: contact details shown to members only.
    INDIVIDUAL = "individual"


class DirectoryStatus(StrEnum):
    PENDING_REVIEW = "pending_review"  # submitted, waiting for a moderator
    ACTIVE = "active"
    REJECTED = "rejected"
    REMOVED = "removed"


class VendorStatus(StrEnum):
    PENDING_REVIEW = "pending_review"  # new storefront, waiting for a moderator
    ACTIVE = "active"
    REJECTED = "rejected"
    SUSPENDED = "suspended"  # taken down by staff


class VendorRole(StrEnum):
    OWNER = "owner"
    STAFF = "staff"


class VendorPermission(StrEnum):
    """What a shop's staff member may do. Owners can do everything."""

    PRODUCTS = "products"  # catalogue, photos
    INVENTORY = "inventory"
    ORDERS = "orders"
    RENTALS = "rentals"
    INQUIRIES = "inquiries"  # inquiries, chats, inbox
    MARKETING = "marketing"
    FINANCE = "finance"  # stats, reports, billing views
    ADMIN = "admin"  # storefront settings, team


class ChatSubject(StrEnum):
    LISTING = "listing"  # about a neighbour's listing
    SHOP = "shop"  # with a shop (optionally about one of its items)


class ProductKind(StrEnum):
    PRODUCT = "product"  # something to buy: a saree, a necklace, a book
    AD = "ad"  # an offer or announcement: "Diwali sale, 20% off"
    MENU_ITEM = "menu_item"  # a dish (restaurants)
    CATERING_PACKAGE = "catering_package"  # caterers: priced per person or per tray
    SERVICE = "service"  # mehndi, decor setup, alterations


class ProductStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    HIDDEN = "hidden"  # the vendor took it off the storefront for now
    SOLD_OUT = "sold_out"
    TAKEN_DOWN = "taken_down"  # removed by a moderator
    REMOVED = "removed"  # deleted by the vendor (soft delete)


class SaleMode(StrEnum):
    CONTACT = "contact"  # buyers call, WhatsApp or send an inquiry
    CHECKOUT = "checkout"  # pay in AskMitra (Stripe Connect, a later phase)
    BOTH = "both"


class InquiryKind(StrEnum):
    QUESTION = "question"
    ORDER = "order"  # "I'd like 2 of these", the vendor confirms and arranges payment
    CATERING = "catering"  # event date, guest count, budget


class InquiryStatus(StrEnum):
    NEW = "new"
    REPLIED = "replied"
    CLOSED = "closed"


class Plan(StrEnum):
    """A vendor's subscription plan (limits live in app/core/plans.py)."""

    FREE = "free"
    STARTER = "starter"
    PRO = "pro"


class SubscriptionStatus(StrEnum):
    """Mirrors Stripe's subscription statuses."""

    INCOMPLETE = "incomplete"
    INCOMPLETE_EXPIRED = "incomplete_expired"
    TRIALING = "trialing"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    UNPAID = "unpaid"
    CANCELED = "canceled"
    PAUSED = "paused"


class BillingInterval(StrEnum):
    MONTH = "month"
    YEAR = "year"


class BoostSource(StrEnum):
    PAID = "paid"  # a one-off "Boost this item" purchase
    PLAN = "plan"  # Pro's monthly featured slot
    STAFF = "staff"  # given by an admin


class WebhookStatus(StrEnum):
    RECEIVED = "received"
    PROCESSED = "processed"
    IGNORED = "ignored"
    FAILED = "failed"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    DEAD = "dead"  # gave up after max_attempts


class ConsentAction(StrEnum):
    GRANTED = "granted"
    WITHDRAWN = "withdrawn"


class Channel(StrEnum):
    WHATSAPP = "whatsapp"
    INSTAGRAM = "instagram"


class ChannelStatus(StrEnum):
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"


class ConversationStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class MessageDirection(StrEnum):
    INBOUND = "in"
    OUTBOUND = "out"


class MessageSource(StrEnum):
    CUSTOMER = "customer"
    AGENT = "agent"  # sent from the AskMitra inbox
    BUSINESS_APP = "business_app"  # coexistence: sent from the WhatsApp Business app on the phone
    HISTORY = "history"  # coexistence history sync


class MessageStatus(StrEnum):
    RECEIVED = "received"
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"
