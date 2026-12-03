"""Vendor social inbox API. Only members of the shop (owner or staff) can use it; AskMitra
moderators cannot read shops' customer conversations. Connecting or disconnecting a number is
owner-only. Every reply passes the messaging-window check in services/inbox.py.
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_profile, get_meta_client, get_storage
from app.core import crypto
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models import (
    ChannelAccount,
    Contact,
    Conversation,
    Message,
    MessageTemplate,
    Profile,
    Vendor,
)
from app.models.enums import (
    Channel,
    ChannelStatus,
    ConsentAction,
    ConversationStatus,
    VendorPermission,
    VendorRole,
)
from app.services import consent, inbox
from app.services.meta import window
from app.services.meta.client import MetaClient, MetaError
from app.services.storage import PhotoStorage

log = logging.getLogger(__name__)

router = APIRouter(prefix="/vendors/{vendor_id}/inbox", tags=["inbox"])


# ---------------------------------------------------------------- access


def _member_role(vendor: Vendor, profile: Profile) -> VendorRole:
    member = next((m for m in vendor.members if m.profile_id == profile.id), None)
    if member is None or not member.can(VendorPermission.INQUIRIES):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Only people who run this shop can use its inbox"
        )
    return member.role


def _vendor(db: Session, vendor_id: uuid.UUID) -> Vendor:
    vendor = db.get(Vendor, vendor_id)
    if vendor is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Shop not found")
    return vendor


def inbox_vendor(
    vendor_id: uuid.UUID,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    settings: Settings = Depends(get_settings),
) -> Vendor:
    vendor = _vendor(db, vendor_id)
    _member_role(vendor, profile)
    if not settings.inbox_enabled_for(vendor.slug):
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "inbox_off", "message": "Inbox is not available yet"},
        )
    return vendor


def _owner(vendor: Vendor, profile: Profile) -> None:
    if _member_role(vendor, profile) != VendorRole.OWNER:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the shop owner can do this")


def _conv(db: Session, vendor: Vendor, conversation_id: uuid.UUID) -> Conversation:
    conv = db.get(Conversation, conversation_id)
    if conv is None or conv.vendor_id != vendor.id:  # never reveal another shop's conversation
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    return conv


# ---------------------------------------------------------------- schemas


class AccountOut(BaseModel):
    id: uuid.UUID
    channel: Channel
    display_name: str | None
    display_phone: str | None
    status: ChannelStatus
    coexistence: bool
    mock: bool
    created_at: datetime


class StatusOut(BaseModel):
    enabled: bool
    mode: Literal["mock", "live"]
    meta_app_id: str | None
    embedded_signup_config_id: str | None
    is_owner: bool
    accounts: list[AccountOut]
    unread: int
    open: int


class ConnectIn(BaseModel):
    code: str | None = Field(default=None, max_length=2048)  # from FB.login (live mode)
    waba_id: str | None = Field(default=None, max_length=64)
    phone_number_id: str | None = Field(default=None, max_length=64)
    coexistence: bool = False
    consent: bool  # the owner ticked "AskMitra may receive and send messages for this number"

    @model_validator(mode="after")
    def _consent(self) -> "ConnectIn":
        if not self.consent:
            raise ValueError("Please confirm you allow AskMitra to handle this number's messages")
        return self


class ContactOut(BaseModel):
    id: uuid.UUID
    name: str | None
    wa_id: str | None
    ig_username: str | None


class ConversationOut(BaseModel):
    id: uuid.UUID
    channel: Channel
    status: ConversationStatus
    contact: ContactOut
    assigned_to: uuid.UUID | None
    last_message_at: datetime | None
    last_message_preview: str | None
    unread_count: int
    window: window.Allowed
    window_closes_at: datetime | None


class MessageOut(BaseModel):
    id: uuid.UUID
    direction: str
    source: str
    type: str
    text: str | None
    media_url: str | None
    media_type: str | None
    template_name: str | None
    status: str
    error: str | None
    sent_at: datetime


class ThreadOut(BaseModel):
    conversation: ConversationOut
    messages: list[MessageOut]


class SendIn(BaseModel):
    text: str | None = Field(default=None, min_length=1, max_length=4096)
    template_id: uuid.UUID | None = None
    params: list[str] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def _one(self) -> "SendIn":
        if (self.text is None) == (self.template_id is None):
            raise ValueError("Send either a text or a template")
        return self


class ConversationPatch(BaseModel):
    status: ConversationStatus | None = None
    assigned_to: uuid.UUID | None = None
    assign_to_me: bool = False
    unassign: bool = False


class TemplateOut(BaseModel):
    id: uuid.UUID
    name: str
    language: str
    category: str | None
    status: str
    body: str | None
    param_count: int


def _conv_out(c: Conversation, now: datetime) -> ConversationOut:
    allowed = window.allowed(
        c.channel,
        c.last_customer_message_at,
        now,
        human_agent_enabled=c.account.human_agent_enabled,
    )
    closes = (
        c.last_customer_message_at + window.STANDARD_WINDOW
        if allowed == window.Allowed.FREE_FORM
        else None
    )
    return ConversationOut(
        id=c.id,
        channel=c.channel,
        status=c.status,
        assigned_to=c.assigned_to,
        last_message_at=c.last_message_at,
        last_message_preview=c.last_message_preview,
        unread_count=c.unread_count,
        window=allowed,
        window_closes_at=closes,
        contact=ContactOut(
            id=c.contact.id,
            name=c.contact.name,
            wa_id=c.contact.wa_id,
            ig_username=c.contact.ig_username,
        ),
    )


def _account_out(a: ChannelAccount) -> AccountOut:
    return AccountOut(
        id=a.id,
        channel=a.channel,
        display_name=a.display_name,
        display_phone=a.display_phone,
        status=a.status,
        coexistence=a.coexistence,
        mock=a.mock,
        created_at=a.created_at,
    )


# ---------------------------------------------------------------- status and connecting


@router.get("/status", response_model=StatusOut)
def inbox_status(
    vendor_id: uuid.UUID,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    settings: Settings = Depends(get_settings),
) -> StatusOut:
    """Always answers for members (with enabled=false when the flag is off), so the dashboard can
    decide whether to show the Inbox tab."""
    vendor = _vendor(db, vendor_id)
    role = _member_role(vendor, profile)
    enabled = settings.inbox_enabled_for(vendor.slug)
    accounts = (
        list(
            db.scalars(
                select(ChannelAccount)
                .where(
                    ChannelAccount.vendor_id == vendor.id,
                    ChannelAccount.status == ChannelStatus.CONNECTED,
                )
                .order_by(ChannelAccount.created_at)
            )
        )
        if enabled
        else []
    )
    unread, open_ = (0, 0)
    if enabled:
        row = db.execute(
            select(
                func.coalesce(func.sum(Conversation.unread_count), 0),
                func.count().filter(Conversation.status == ConversationStatus.OPEN),
            ).where(Conversation.vendor_id == vendor.id)
        ).one()
        unread, open_ = int(row[0]), int(row[1])
    return StatusOut(
        enabled=enabled,
        mode="live" if settings.meta_live else "mock",
        meta_app_id=settings.meta_app_id or None,
        embedded_signup_config_id=settings.meta_embedded_signup_config_id or None,
        is_owner=role == VendorRole.OWNER,
        accounts=[_account_out(a) for a in accounts],
        unread=unread,
        open=open_,
    )


@router.post("/whatsapp/connect", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
def connect_whatsapp(
    payload: ConnectIn,
    vendor: Vendor = Depends(inbox_vendor),
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    settings: Settings = Depends(get_settings),
    client: MetaClient = Depends(get_meta_client),
) -> AccountOut:
    """Finish Embedded Signup: exchange the code, subscribe our app to the shop's WhatsApp
    Business Account and (unless the number stays on the WhatsApp Business app: coexistence)
    register the number for the Cloud API. In mock mode the ids may be left out."""
    _owner(vendor, profile)
    mock = not settings.meta_live
    if mock:
        suffix = uuid.uuid4().hex[:8]
        waba_id = payload.waba_id or f"mock-waba-{suffix}"
        phone_id = payload.phone_number_id or f"mock-phone-{suffix}"
        code = payload.code or "mock-code"
    else:
        if not (payload.code and payload.waba_id and payload.phone_number_id):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Finish WhatsApp signup first"
            )
        waba_id, phone_id, code = payload.waba_id, payload.phone_number_id, payload.code
    try:
        crypto.encrypt("probe")
    except crypto.CryptoError as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Encryption is not set up"
        ) from exc
    pin = inbox.new_pin()
    try:
        token = client.exchange_code(code=code)
        client.subscribe_app(waba_id=waba_id, token=token)
        if not payload.coexistence:
            client.register_number(phone_number_id=phone_id, token=token, pin=pin)
        details = client.phone_details(phone_number_id=phone_id, token=token)
    except MetaError as exc:
        log.warning("inbox.connect.failed vendor=%s error=%s", vendor.id, exc)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"WhatsApp said: {exc}") from exc

    account = db.scalars(
        select(ChannelAccount).where(
            ChannelAccount.channel == Channel.WHATSAPP, ChannelAccount.external_id == phone_id
        )
    ).first()
    if (
        account is not None
        and account.vendor_id != vendor.id
        and account.status == ChannelStatus.CONNECTED
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "This number is connected to another shop")
    if account is None:
        account = ChannelAccount(
            vendor_id=vendor.id, channel=Channel.WHATSAPP, external_id=phone_id
        )
        db.add(account)
    account.vendor_id = vendor.id
    account.waba_id = waba_id
    account.display_phone = details.get("display_phone_number")
    account.display_name = details.get("verified_name")
    account.token_encrypted = crypto.encrypt(token)
    account.pin_encrypted = None if payload.coexistence else crypto.encrypt(pin)
    account.coexistence = payload.coexistence
    account.mock = mock
    account.status = ChannelStatus.CONNECTED
    account.connected_by = profile.id
    account.disconnected_at = None
    consent.record(
        db,
        subject_type="vendor",
        subject_id=str(vendor.id),
        scope="whatsapp_inbox",
        action=ConsentAction.GRANTED,
        method="embedded_signup",
        actor_profile_id=profile.id,
        evidence={
            "phone_number_id": phone_id,
            "waba_id": waba_id,
            "coexistence": payload.coexistence,
        },
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This number is already connected") from exc
    try:
        inbox.sync_templates(db, client, account)
    except (MetaError, crypto.CryptoError) as exc:
        log.warning("inbox.templates.sync_failed account=%s error=%s", account.id, exc)
    log.info(
        "inbox.connected vendor=%s account=%s mock=%s coexistence=%s",
        vendor.id,
        account.id,
        mock,
        payload.coexistence,
    )
    return _account_out(account)


@router.delete("/accounts/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def disconnect(
    account_id: uuid.UUID,
    vendor: Vendor = Depends(inbox_vendor),
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
) -> None:
    """Stop using the number: the token is deleted; conversations stay readable."""
    _owner(vendor, profile)
    account = db.get(ChannelAccount, account_id)
    if account is None or account.vendor_id != vendor.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    account.status = ChannelStatus.DISCONNECTED
    account.token_encrypted = account.pin_encrypted = None
    account.disconnected_at = datetime.now(UTC)
    consent.record(
        db,
        subject_type="vendor",
        subject_id=str(vendor.id),
        scope=f"{account.channel}_inbox",
        action=ConsentAction.WITHDRAWN,
        method="dashboard",
        actor_profile_id=profile.id,
        evidence={"account_id": str(account.id)},
    )
    db.commit()


# ---------------------------------------------------------------- conversations


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(
    vendor: Vendor = Depends(inbox_vendor),
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    status_: ConversationStatus | None = Query(default=ConversationStatus.OPEN, alias="status"),
    channel: Channel | None = None,
    mine: bool = False,
    unread: bool = False,
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=100),
) -> list[ConversationOut]:
    stmt = select(Conversation).join(Contact).where(Conversation.vendor_id == vendor.id)
    if status_ is not None:
        stmt = stmt.where(Conversation.status == status_)
    if channel is not None:
        stmt = stmt.where(Conversation.channel == channel)
    if mine:
        stmt = stmt.where(Conversation.assigned_to == profile.id)
    if unread:
        stmt = stmt.where(Conversation.unread_count > 0)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Contact.name.ilike(like),
                Contact.wa_id.ilike(like),
                Conversation.last_message_preview.ilike(like),
            )
        )
    rows = db.scalars(
        stmt.order_by(Conversation.last_message_at.desc().nulls_last()).limit(limit)
    ).unique()
    now = datetime.now(UTC)
    return [_conv_out(c, now) for c in rows]


@router.get("/conversations/{conversation_id}", response_model=ThreadOut)
def thread(
    conversation_id: uuid.UUID,
    vendor: Vendor = Depends(inbox_vendor),
    db: Session = Depends(get_db),
    storage: PhotoStorage | None = Depends(get_storage),
    limit: int = Query(default=100, ge=1, le=300),
) -> ThreadOut:
    conv = _conv(db, vendor, conversation_id)
    msgs = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conv.id)
            .order_by(Message.sent_at.desc())
            .limit(limit)
        )
    )[::-1]
    paths = [m.media.get("storage_path") for m in msgs if m.media and m.media.get("storage_path")]
    urls = storage.signed_urls(paths) if storage is not None and paths else {}
    out = [
        MessageOut(
            id=m.id,
            direction=m.direction,
            source=m.source,
            type=m.type,
            text=m.text,
            media_url=urls.get((m.media or {}).get("storage_path", "")),
            media_type=(m.media or {}).get("mime_type"),
            template_name=m.template_name,
            status=m.status,
            error=m.error,
            sent_at=m.sent_at,
        )
        for m in msgs
    ]
    return ThreadOut(conversation=_conv_out(conv, datetime.now(UTC)), messages=out)


@router.post("/conversations/{conversation_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def read(
    conversation_id: uuid.UUID,
    vendor: Vendor = Depends(inbox_vendor),
    db: Session = Depends(get_db),
) -> None:
    inbox.mark_read(db, _conv(db, vendor, conversation_id))


@router.patch("/conversations/{conversation_id}", response_model=ConversationOut)
def update_conversation(
    conversation_id: uuid.UUID,
    payload: ConversationPatch,
    vendor: Vendor = Depends(inbox_vendor),
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
) -> ConversationOut:
    conv = _conv(db, vendor, conversation_id)
    if payload.status is not None:
        conv.status = payload.status
    if payload.unassign:
        conv.assigned_to = None
    elif payload.assign_to_me:
        conv.assigned_to = profile.id
    elif payload.assigned_to is not None:
        if payload.assigned_to not in {m.profile_id for m in vendor.members}:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Assign to someone who runs this shop"
            )
        conv.assigned_to = payload.assigned_to
    db.commit()
    return _conv_out(conv, datetime.now(UTC))


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageOut,
    status_code=status.HTTP_201_CREATED,
)
def reply(
    conversation_id: uuid.UUID,
    payload: SendIn,
    vendor: Vendor = Depends(inbox_vendor),
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    client: MetaClient = Depends(get_meta_client),
) -> MessageOut:
    conv = _conv(db, vendor, conversation_id)
    template = None
    if payload.template_id is not None:
        template = db.get(MessageTemplate, payload.template_id)
        if template is None or template.channel_account_id != conv.channel_account_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Template not found")
        if template.status != "APPROVED":
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "This template isn't approved by Meta"
            )
        if len(payload.params) != template.param_count:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"This template needs {template.param_count} values",
            )
    try:
        msg = inbox.send(
            db,
            client,
            conv,
            sent_by=profile.id,
            text=payload.text,
            template=template,
            params=payload.params,
        )
    except window.WindowClosed as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={
                "code": "window_closed",
                "allowed": exc.allowed.value,
                "message": (
                    "More than 24 hours since the customer's last message: "
                    "send an approved template instead."
                )
                if exc.allowed == window.Allowed.TEMPLATE_ONLY
                else "This conversation can't receive messages right now.",
            },
        ) from exc
    except inbox.SendError as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, detail={"code": "send_failed", "message": str(exc)}
        ) from exc
    return MessageOut(
        id=msg.id,
        direction=msg.direction,
        source=msg.source,
        type=msg.type,
        text=msg.text,
        media_url=None,
        media_type=None,
        template_name=msg.template_name,
        status=msg.status,
        error=msg.error,
        sent_at=msg.sent_at,
    )


# ---------------------------------------------------------------- mock mode: try it


class TryIn(BaseModel):
    kind: Literal["text", "image", "contact"] = "text"
    text: str = Field(default="Hi! Is this available in size M?", min_length=1, max_length=1000)
    from_phone: str = Field(default="15551230000", pattern=r"^\d{8,15}$")
    name: str = Field(default="Test Customer", max_length=80)


@router.post("/try", response_model=ConversationOut)
def try_message(
    payload: TryIn,
    vendor: Vendor = Depends(inbox_vendor),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ConversationOut:
    """Mock mode only: a pretend customer messages this shop's mock number, through the same
    webhook pipeline real messages use. Never available when Meta is live."""
    from app.api.routes.webhooks import SimulateIn, sample_payload
    from app.services.meta.ingest import ingest, process_event

    account = db.scalars(
        select(ChannelAccount).where(
            ChannelAccount.vendor_id == vendor.id,
            ChannelAccount.mock.is_(True),
            ChannelAccount.status == ChannelStatus.CONNECTED,
        )
    ).first()
    if settings.meta_live or account is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Connect a test number first")
    body = sample_payload(
        SimulateIn(
            kind=payload.kind,
            text=payload.text,
            from_phone=payload.from_phone,
            phone_number_id=account.external_id,
        )
    )
    body["entry"][0]["changes"][0]["value"]["contacts"][0]["profile"]["name"] = payload.name
    ids: list[str] = []
    ingest(db, body, ids)
    for event_id in ids:  # apply now so the shop sees it at once; the queued job then no-ops
        process_event(db, {"event_id": event_id})
    conv = db.scalars(
        select(Conversation)
        .join(Contact)
        .where(Conversation.channel_account_id == account.id, Contact.wa_id == payload.from_phone)
    ).one()
    db.refresh(conv)
    return _conv_out(conv, datetime.now(UTC))


# ---------------------------------------------------------------- templates


@router.get("/templates", response_model=list[TemplateOut])
def templates(
    vendor: Vendor = Depends(inbox_vendor), db: Session = Depends(get_db)
) -> list[TemplateOut]:
    rows = db.scalars(
        select(MessageTemplate)
        .join(ChannelAccount)
        .where(
            MessageTemplate.vendor_id == vendor.id,
            MessageTemplate.status == "APPROVED",
            ChannelAccount.status == ChannelStatus.CONNECTED,
        )
        .order_by(MessageTemplate.name, MessageTemplate.language)
    )
    return [
        TemplateOut(
            id=t.id,
            name=t.name,
            language=t.language,
            category=t.category,
            status=t.status,
            body=t.body,
            param_count=t.param_count,
        )
        for t in rows
    ]


@router.post("/templates/sync", response_model=list[TemplateOut])
def sync(
    vendor: Vendor = Depends(inbox_vendor),
    db: Session = Depends(get_db),
    client: MetaClient = Depends(get_meta_client),
) -> list[TemplateOut]:
    accounts = db.scalars(
        select(ChannelAccount).where(
            ChannelAccount.vendor_id == vendor.id,
            ChannelAccount.channel == Channel.WHATSAPP,
            ChannelAccount.status == ChannelStatus.CONNECTED,
        )
    )
    for account in accounts:
        try:
            inbox.sync_templates(db, client, account)
        except MetaError as exc:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"WhatsApp said: {exc}") from exc
    return templates(vendor, db)
