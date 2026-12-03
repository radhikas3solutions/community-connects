"""Members message a listing's poster or a shop, inside AskMitra.

Who sees a chat: the member who started it, and the other side: the listing's poster, or the
shop's members who may handle inquiries. Nobody else, staff included (privacy); a chat that is
none of yours is reported as not found.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_profile, get_mailer
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models import Chat, ChatMessage, Listing, Product, Profile, Vendor, VendorMember
from app.models.enums import ChatSubject, ListingStatus, VendorPermission, VendorStatus
from app.services.mailer import Mailer
from app.services.notify import Email, notify

router = APIRouter(tags=["chats"])

MESSAGES_PER_MINUTE = 20
NEW_CHATS_PER_DAY = 30
HISTORY_LIMIT = 200
# Listings people can still ask about.
OPEN_LISTING = (ListingStatus.ACTIVE, ListingStatus.RESERVED)

Side = Literal["member", "owner", "shop"]


# ---------------------------------------------------------------- schemas


class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)

    @field_validator("body")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Write a message")
        return v


class ShopMessageIn(MessageIn):
    product_id: uuid.UUID | None = None


class MessageOut(BaseModel):
    id: uuid.UUID
    body: str
    mine: bool
    sender_name: str | None
    created_at: datetime


class ChatOut(BaseModel):
    id: uuid.UUID
    subject: ChatSubject
    side: Side  # how the viewer takes part
    title: str  # the listing or the shop
    about: str | None  # the shop item it started from, if any
    with_name: str  # the other side, as the viewer sees it
    listing_id: uuid.UUID | None
    listing_status: ListingStatus | None
    vendor_id: uuid.UUID | None
    vendor_slug: str | None
    last_message_at: datetime | None
    last_message_preview: str | None
    unread: bool


class ChatDetailOut(ChatOut):
    messages: list[MessageOut]


class UnreadOut(BaseModel):
    chats: int


# ---------------------------------------------------------------- helpers


def _name(profile: Profile | None) -> str:
    return (profile.display_name if profile else None) or "A neighbour"


def _shop_handler(db: Session, vendor_id: uuid.UUID, profile: Profile) -> bool:
    member = db.scalar(
        select(VendorMember).where(
            VendorMember.vendor_id == vendor_id, VendorMember.profile_id == profile.id
        )
    )
    return member is not None and member.can(VendorPermission.INQUIRIES)


def _side(db: Session, chat: Chat, profile: Profile) -> Side | None:
    if chat.member_id == profile.id:
        return "member"
    if chat.subject == ChatSubject.LISTING and chat.owner_id == profile.id:
        return "owner"
    if chat.subject == ChatSubject.SHOP and chat.vendor_id is not None:
        if _shop_handler(db, chat.vendor_id, profile):
            return "shop"
    return None


def _get_chat(db: Session, chat_id: uuid.UUID, profile: Profile) -> tuple[Chat, Side]:
    chat = db.get(Chat, chat_id)
    side = _side(db, chat, profile) if chat is not None else None
    if chat is None or side is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    return chat, side


def _title(chat: Chat) -> str:
    if chat.listing is not None:
        return chat.listing.title_en or chat.listing.title_te or "Listing"
    if chat.vendor is not None:
        return chat.vendor.name
    return "Conversation"


def _unread(chat: Chat, side: Side) -> bool:
    if chat.last_message_at is None:
        return False
    seen = chat.member_read_at if side == "member" else chat.owner_read_at
    return seen is None or chat.last_message_at > seen


def _out(chat: Chat, side: Side) -> ChatOut:
    if side == "member":
        with_name = chat.vendor.name if chat.vendor is not None else _name(chat.owner)
    else:
        with_name = _name(chat.member)
    product = chat.product
    return ChatOut(
        id=chat.id,
        subject=chat.subject,
        side=side,
        title=_title(chat),
        about=(product.title_en or product.title_te) if product is not None else None,
        with_name=with_name,
        listing_id=chat.listing_id,
        listing_status=chat.listing.status if chat.listing is not None else None,
        vendor_id=chat.vendor_id,
        vendor_slug=chat.vendor.slug if chat.vendor is not None else None,
        last_message_at=chat.last_message_at,
        last_message_preview=chat.last_message_preview,
        unread=_unread(chat, side),
    )


def _check_rate(db: Session, profile: Profile, *, new_chat: bool) -> None:
    now = datetime.now(UTC)
    sent = db.scalar(
        select(func.count())
        .select_from(ChatMessage)
        .where(
            ChatMessage.sender_id == profile.id,
            ChatMessage.created_at > now - timedelta(minutes=1),
        )
    )
    if (sent or 0) >= MESSAGES_PER_MINUTE:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "rate_limited", "message": "You're sending messages too fast."},
        )
    if new_chat:
        started = db.scalar(
            select(func.count())
            .select_from(Chat)
            .where(Chat.member_id == profile.id, Chat.created_at > now - timedelta(days=1))
        )
        if (started or 0) >= NEW_CHATS_PER_DAY:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "code": "rate_limited",
                    "message": "You've started a lot of conversations today. Try again tomorrow.",
                },
            )


def _recipients(db: Session, chat: Chat, sender_side: Side) -> list[uuid.UUID]:
    if sender_side != "member":
        return [chat.member_id]
    if chat.subject == ChatSubject.LISTING:
        return [chat.owner_id] if chat.owner_id else []
    members = db.scalars(select(VendorMember).where(VendorMember.vendor_id == chat.vendor_id))
    return [m.profile_id for m in members if m.can(VendorPermission.INQUIRIES)]


def _post(
    db: Session,
    chat: Chat,
    side: Side,
    sender: Profile,
    body: str,
    settings: Settings,
) -> tuple[ChatMessage, list[Email]]:
    now = datetime.now(UTC)
    message = ChatMessage(chat_id=chat.id, sender_id=sender.id, body=body)
    db.add(message)
    chat.last_message_at = now
    chat.last_message_preview = body[:200]
    if side == "member":
        chat.member_read_at = now
    else:
        chat.owner_read_at = now
    sender_name = chat.vendor.name if side == "shop" and chat.vendor else _name(sender)
    title = _title(chat)
    link = f"/messages/{chat.id}"
    emails = []
    for recipient in _recipients(db, chat, side):
        if recipient == sender.id:
            continue
        email = notify(
            db,
            recipient,
            kind="chat_message",
            title=f"{sender_name} · {title}",
            body=body,
            link=link,
            data={"chat_id": str(chat.id)},
            dedupe_key=f"chat:{chat.id}",
            email_subject=f"New message about {title} on AskMitra",
            email_text=(
                f"{sender_name} sent you a message about {title}:\n\n{body[:500]}\n\n"
                f"Reply on AskMitra: {settings.site_url}{link}\n"
            ),
        )
        if email is not None:
            emails.append(email)
    return message, emails


def _send(background: BackgroundTasks, mailer: Mailer | None, emails: list[Email]) -> None:
    if mailer is None:
        return
    for e in emails:
        background.add_task(mailer.send, to=[e.to], subject=e.subject, text=e.text)


def _messages(db: Session, chat: Chat, viewer: Profile, side: Side) -> list[MessageOut]:
    rows = list(
        db.scalars(
            select(ChatMessage)
            .where(ChatMessage.chat_id == chat.id)
            .order_by(ChatMessage.created_at.desc())
            .limit(HISTORY_LIMIT)
        )
    )
    rows.reverse()
    senders = {
        p.id: p
        for p in db.scalars(
            select(Profile).where(Profile.id.in_({m.sender_id for m in rows if m.sender_id}))
        )
    }
    out = []
    for m in rows:
        from_member = m.sender_id == chat.member_id
        mine = m.sender_id == viewer.id or (side == "shop" and not from_member)
        if from_member or chat.vendor is None:
            name = _name(senders.get(m.sender_id))
        else:
            name = chat.vendor.name
        out.append(
            MessageOut(id=m.id, body=m.body, mine=mine, sender_name=name, created_at=m.created_at)
        )
    return out


def _detail(db: Session, chat: Chat, viewer: Profile, side: Side) -> ChatDetailOut:
    return ChatDetailOut(
        **_out(chat, side).model_dump(), messages=_messages(db, chat, viewer, side)
    )


# ---------------------------------------------------------------- routes


@router.post(
    "/listings/{listing_id}/chats",
    response_model=ChatDetailOut,
    status_code=status.HTTP_201_CREATED,
)
def message_listing(
    listing_id: uuid.UUID,
    payload: MessageIn,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    settings: Settings = Depends(get_settings),
    mailer: Mailer | None = Depends(get_mailer),
) -> ChatDetailOut:
    """Message a listing's poster. Reuses the chat if you have written about it before."""
    listing = db.get(Listing, listing_id)
    if listing is None or listing.status not in OPEN_LISTING:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Listing not found")
    if listing.owner_id == profile.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "This is your own listing")
    chat = db.scalar(
        select(Chat).where(Chat.listing_id == listing.id, Chat.member_id == profile.id)
    )
    _check_rate(db, profile, new_chat=chat is None)
    if chat is None:
        chat = Chat(
            subject=ChatSubject.LISTING,
            listing_id=listing.id,
            member_id=profile.id,
            owner_id=listing.owner_id,
        )
        db.add(chat)
        db.flush()
        db.refresh(chat)
    _, emails = _post(db, chat, "member", profile, payload.body, settings)
    db.commit()
    _send(background, mailer, emails)
    db.refresh(chat)
    return _detail(db, chat, profile, "member")


@router.post(
    "/vendors/{vendor_id}/chats",
    response_model=ChatDetailOut,
    status_code=status.HTTP_201_CREATED,
)
def message_shop(
    vendor_id: uuid.UUID,
    payload: ShopMessageIn,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    settings: Settings = Depends(get_settings),
    mailer: Mailer | None = Depends(get_mailer),
) -> ChatDetailOut:
    """Message a shop, optionally about one of its items. One chat per shop per member."""
    vendor = db.get(Vendor, vendor_id)
    if vendor is None or vendor.status != VendorStatus.ACTIVE:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Shop not found")
    if any(m.profile_id == profile.id for m in vendor.members):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "This is your own shop")
    product_id = None
    if payload.product_id is not None:
        product = db.get(Product, payload.product_id)
        if product is None or product.vendor_id != vendor.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
        product_id = product.id
    chat = db.scalar(select(Chat).where(Chat.vendor_id == vendor.id, Chat.member_id == profile.id))
    _check_rate(db, profile, new_chat=chat is None)
    if chat is None:
        chat = Chat(subject=ChatSubject.SHOP, vendor_id=vendor.id, member_id=profile.id)
        db.add(chat)
    if product_id is not None:
        chat.product_id = product_id  # the latest item asked about
    db.flush()
    db.refresh(chat)
    _, emails = _post(db, chat, "member", profile, payload.body, settings)
    db.commit()
    _send(background, mailer, emails)
    db.refresh(chat)
    return _detail(db, chat, profile, "member")


@router.get("/chats", response_model=list[ChatOut])
def my_chats(
    db: Session = Depends(get_db), profile: Profile = Depends(get_current_profile)
) -> list[ChatOut]:
    """Everything you take part in: your own chats, chats about your listings, and chats with
    shops you handle inquiries for. Newest first."""
    shop_ids = [
        m.vendor_id
        for m in db.scalars(select(VendorMember).where(VendorMember.profile_id == profile.id))
        if m.can(VendorPermission.INQUIRIES)
    ]
    conditions = [Chat.member_id == profile.id, Chat.owner_id == profile.id]
    if shop_ids:
        conditions.append(Chat.vendor_id.in_(shop_ids))
    chats = db.scalars(
        select(Chat)
        .where(or_(*conditions), Chat.last_message_at.is_not(None))
        .order_by(Chat.last_message_at.desc())
        .limit(200)
    ).unique()
    out = []
    for chat in chats:
        side = _side(db, chat, profile)
        if side is not None:
            out.append(_out(chat, side))
    return out


@router.get("/chats/unread", response_model=UnreadOut)
def unread_chats(
    db: Session = Depends(get_db), profile: Profile = Depends(get_current_profile)
) -> UnreadOut:
    return UnreadOut(chats=sum(1 for c in my_chats(db, profile) if c.unread))


@router.get("/chats/{chat_id}", response_model=ChatDetailOut)
def get_chat(
    chat_id: uuid.UUID,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
) -> ChatDetailOut:
    """A conversation and its latest messages. Opening it marks it read for your side."""
    chat, side = _get_chat(db, chat_id, profile)
    now = datetime.now(UTC)
    if side == "member":
        chat.member_read_at = now
    else:
        chat.owner_read_at = now
    db.commit()
    db.refresh(chat)
    return _detail(db, chat, profile, side)


@router.post(
    "/chats/{chat_id}/messages",
    response_model=ChatDetailOut,
    status_code=status.HTTP_201_CREATED,
)
def reply(
    chat_id: uuid.UUID,
    payload: MessageIn,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    settings: Settings = Depends(get_settings),
    mailer: Mailer | None = Depends(get_mailer),
) -> ChatDetailOut:
    chat, side = _get_chat(db, chat_id, profile)
    _check_rate(db, profile, new_chat=False)
    _, emails = _post(db, chat, side, profile, payload.body, settings)
    db.commit()
    _send(background, mailer, emails)
    db.refresh(chat)
    return _detail(db, chat, profile, side)
