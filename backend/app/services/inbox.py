"""Inbox logic: turn stored Meta events into conversations and messages, and send replies.

Inbound handling is idempotent: messages are unique on the provider's id, statuses only move
forward, and the job that runs this may be retried safely.
"""

import logging
import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core import crypto
from app.models import ChannelAccount, Contact, Conversation, Message, MessageTemplate, WebhookEvent
from app.models.enums import (
    Channel,
    ChannelStatus,
    ConversationStatus,
    MessageDirection,
    MessageSource,
    MessageStatus,
)
from app.services import jobs
from app.services.meta import window
from app.services.meta.client import MetaClient, MetaError

log = logging.getLogger(__name__)

STATUS_ORDER = {
    MessageStatus.RECEIVED: 0,
    MessageStatus.SENT: 1,
    MessageStatus.DELIVERED: 2,
    MessageStatus.READ: 3,
    MessageStatus.FAILED: 4,
}
MEDIA_TYPES = {"image", "video", "audio", "document", "sticker"}


class SendError(RuntimeError):
    pass


def _ts(value: Any, fallback: datetime | None = None) -> datetime:
    try:
        n = int(value)
        return datetime.fromtimestamp(n / 1000 if n > 10**11 else n, tz=UTC)
    except (TypeError, ValueError):
        return fallback or datetime.now(UTC)


def _account(db: Session, channel: Channel, external_id: str | None) -> ChannelAccount | None:
    if not external_id:
        return None
    return db.scalars(
        select(ChannelAccount).where(
            ChannelAccount.channel == channel,
            ChannelAccount.external_id == external_id,
            ChannelAccount.status == ChannelStatus.CONNECTED,
        )
    ).first()


def _contact(
    db: Session,
    vendor_id: uuid.UUID,
    *,
    wa_id: str | None = None,
    ig_user_id: str | None = None,
    name: str | None = None,
) -> Contact:
    key = {"wa_id": wa_id} if wa_id else {"ig_user_id": ig_user_id}
    constraint = "uq_contacts_vendor_wa" if wa_id else "uq_contacts_vendor_ig"
    db.execute(
        insert(Contact)
        .values(id=uuid.uuid4(), vendor_id=vendor_id, name=name, **key)
        .on_conflict_do_nothing(constraint=constraint)
    )
    col = Contact.wa_id if wa_id else Contact.ig_user_id
    contact = db.scalars(
        select(Contact).where(Contact.vendor_id == vendor_id, col == (wa_id or ig_user_id))
    ).one()
    if name and not contact.name:
        contact.name = name
    return contact


def _conversation(db: Session, account: ChannelAccount, contact: Contact) -> Conversation:
    db.execute(
        insert(Conversation)
        .values(
            id=uuid.uuid4(),
            vendor_id=account.vendor_id,
            channel_account_id=account.id,
            contact_id=contact.id,
            channel=account.channel,
        )
        .on_conflict_do_nothing(constraint="uq_conversations_account_contact")
    )
    return db.scalars(
        select(Conversation).where(
            Conversation.channel_account_id == account.id, Conversation.contact_id == contact.id
        )
    ).one()


def _preview(msg: Message) -> str:
    if msg.text:
        return msg.text[:200]
    return f"[{msg.type}]"


def _add_message(
    db: Session,
    conv: Conversation,
    *,
    direction: MessageDirection,
    source: MessageSource,
    provider_id: str | None,
    type_: str,
    text: str | None,
    media: dict[str, Any] | None,
    status: MessageStatus,
    sent_at: datetime,
    sent_by: uuid.UUID | None = None,
    template_name: str | None = None,
) -> Message | None:
    """Insert once (unique provider id). Returns None when it was already stored."""
    values = {
        "id": uuid.uuid4(),
        "vendor_id": conv.vendor_id,
        "conversation_id": conv.id,
        "direction": direction,
        "source": source,
        "provider_message_id": provider_id,
        "type": type_,
        "text": text,
        "media": media,
        "status": status,
        "sent_at": sent_at,
        "sent_by": sent_by,
        "template_name": template_name,
    }
    stmt = insert(Message).values(**values)
    if provider_id:
        stmt = stmt.on_conflict_do_nothing(constraint="uq_messages_provider_message_id")
    new_id = db.execute(stmt.returning(Message.id)).scalar_one_or_none()
    if new_id is None:
        return None
    msg = db.get(Message, new_id)
    assert msg is not None
    if conv.last_message_at is None or sent_at >= conv.last_message_at:
        conv.last_message_at, conv.last_message_preview = sent_at, _preview(msg)
    if source == MessageSource.CUSTOMER:
        if conv.last_customer_message_at is None or sent_at > conv.last_customer_message_at:
            conv.last_customer_message_at = sent_at
        conv.unread_count += 1
        conv.status = ConversationStatus.OPEN
    return msg


# ---------------------------------------------------------------- WhatsApp parsing


def _wa_content(m: dict[str, Any]) -> tuple[str, str | None, dict[str, Any] | None]:
    """(type, text, media) for one WhatsApp message object."""
    t = m.get("type") or "unknown"
    if t == "text":
        return t, (m.get("text") or {}).get("body"), None
    if t in MEDIA_TYPES:
        obj = m.get(t) or {}
        media = {k: obj.get(k) for k in ("id", "mime_type", "caption", "filename") if obj.get(k)}
        return t, obj.get("caption"), media
    if t == "contacts":
        cards = m.get("contacts") or []
        names = ", ".join((c.get("name") or {}).get("formatted_name", "") for c in cards)
        return t, names or None, {"contacts": cards}
    if t == "location":
        loc = m.get("location") or {}
        return t, loc.get("name") or loc.get("address"), {"location": loc}
    if t == "interactive":
        it = m.get("interactive") or {}
        reply = it.get("button_reply") or it.get("list_reply") or {}
        return t, reply.get("title"), None
    if t == "button":
        return t, (m.get("button") or {}).get("text"), None
    if t == "reaction":
        return t, (m.get("reaction") or {}).get("emoji"), None
    return t, None, None


def handle_event(db: Session, ev: WebhookEvent) -> bool:
    """Apply one stored event. Returns True when it touched a connected shop's inbox."""
    data = ev.payload or {}
    if ev.channel == "whatsapp":
        account = _account(db, Channel.WHATSAPP, ev.account_id)
        if account is None:
            return False
        if ev.kind == "message":
            return _wa_message(db, account, data, MessageSource.CUSTOMER)
        if ev.kind == "echo":
            return _wa_message(db, account, data, MessageSource.BUSINESS_APP)
        if ev.kind == "status":
            return _wa_status(db, data.get("status") or {})
        if ev.kind == "history":
            return _wa_history(db, account, data.get("value") or {})
        return False
    if ev.channel == "instagram":
        account = _account(db, Channel.INSTAGRAM, ev.account_id)
        if account is None or ev.kind not in ("message", "echo"):
            return False
        return _ig_message(db, account, data.get("event") or {}, echo=ev.kind == "echo")
    return False


def _wa_message(
    db: Session, account: ChannelAccount, data: dict[str, Any], source: MessageSource
) -> bool:
    m = data.get("message") or {}
    customer = m.get("to") if source == MessageSource.BUSINESS_APP else m.get("from")
    if not customer:
        return False
    names = {
        c.get("wa_id"): (c.get("profile") or {}).get("name") for c in data.get("contacts") or []
    }
    contact = _contact(db, account.vendor_id, wa_id=customer, name=names.get(customer))
    conv = _conversation(db, account, contact)
    type_, text, media = _wa_content(m)
    inbound = source == MessageSource.CUSTOMER
    msg = _add_message(
        db,
        conv,
        direction=MessageDirection.INBOUND if inbound else MessageDirection.OUTBOUND,
        source=source,
        provider_id=m.get("id"),
        type_=type_,
        text=text,
        media=media,
        status=MessageStatus.RECEIVED if inbound else MessageStatus.SENT,
        sent_at=_ts(m.get("timestamp")),
    )
    if msg is not None and media and media.get("id"):
        jobs.enqueue(
            db, "inbox.fetch_media", {"message_id": str(msg.id)}, dedupe_key=f"media:{msg.id}"
        )
    return True


def _wa_history(db: Session, account: ChannelAccount, value: dict[str, Any]) -> bool:
    """Coexistence history sync: earlier chats from the WhatsApp Business app."""
    touched = False
    for item in value.get("history") or []:
        for thread in item.get("threads") or []:
            for m in thread.get("messages") or []:
                from_me = bool((m.get("history_context") or {}).get("from_me")) or m.get(
                    "from"
                ) != thread.get("id")
                customer = thread.get("id")
                if not customer:
                    continue
                contact = _contact(db, account.vendor_id, wa_id=customer)
                conv = _conversation(db, account, contact)
                type_, text, media = _wa_content(m)
                msg = _add_message(
                    db,
                    conv,
                    direction=MessageDirection.OUTBOUND if from_me else MessageDirection.INBOUND,
                    source=MessageSource.HISTORY,
                    provider_id=m.get("id"),
                    type_=type_,
                    text=text,
                    media=media,
                    status=MessageStatus.DELIVERED if from_me else MessageStatus.RECEIVED,
                    sent_at=_ts(m.get("timestamp")),
                )
                touched = touched or msg is not None
    return touched


def _wa_status(db: Session, s: dict[str, Any]) -> bool:
    try:
        new = MessageStatus(s.get("status"))
    except ValueError:
        return False
    msg = db.scalars(select(Message).where(Message.provider_message_id == s.get("id"))).first()
    if msg is None:
        return False
    if STATUS_ORDER[new] > STATUS_ORDER[msg.status]:
        msg.status = new
        if new == MessageStatus.FAILED:
            errs = s.get("errors") or [{}]
            msg.error = (errs[0].get("title") or errs[0].get("message") or "Failed")[:500]
    return True


def _ig_message(db: Session, account: ChannelAccount, e: dict[str, Any], *, echo: bool) -> bool:
    m = e.get("message") or {}
    customer = (e.get("recipient") if echo else e.get("sender") or {}) or {}
    contact = _contact(db, account.vendor_id, ig_user_id=customer.get("id"))
    conv = _conversation(db, account, contact)
    atts = m.get("attachments") or []
    media = {"attachments": atts} if atts else None
    type_ = (atts[0].get("type") if atts else "text") or "text"
    _add_message(
        db,
        conv,
        direction=MessageDirection.OUTBOUND if echo else MessageDirection.INBOUND,
        source=MessageSource.BUSINESS_APP if echo else MessageSource.CUSTOMER,
        provider_id=m.get("mid"),
        type_=type_,
        text=m.get("text"),
        media=media,
        status=MessageStatus.SENT if echo else MessageStatus.RECEIVED,
        sent_at=_ts(e.get("timestamp")),
    )
    return True


# ---------------------------------------------------------------- sending


def account_token(account: ChannelAccount) -> str:
    if not account.token_encrypted:
        raise SendError("This number is disconnected")
    return crypto.decrypt(account.token_encrypted)


def send(
    db: Session,
    client: MetaClient,
    conv: Conversation,
    *,
    sent_by: uuid.UUID,
    text: str | None = None,
    template: MessageTemplate | None = None,
    params: list[str] | None = None,
    now: datetime | None = None,
) -> Message:
    """Send a reply, enforcing the messaging window. Raises window.WindowClosed or SendError."""
    now = now or datetime.now(UTC)
    account = conv.account
    if account.status != ChannelStatus.CONNECTED:
        raise SendError("This number is disconnected")
    window.check(
        conv.channel,
        conv.last_customer_message_at,
        now,
        is_template=template is not None,
        human_agent_enabled=account.human_agent_enabled,
    )
    if conv.channel != Channel.WHATSAPP:
        raise SendError("Replies on this channel arrive in a later phase")
    to = conv.contact.wa_id or ""
    token = account_token(account)
    try:
        if template is not None:
            components = (
                [
                    {
                        "type": "body",
                        "parameters": [{"type": "text", "text": p} for p in params or []],
                    }
                ]
                if template.param_count
                else None
            )
            provider_id = client.send_whatsapp_template(
                phone_number_id=account.external_id,
                token=token,
                to=to,
                template=template.name,
                language=template.language,
                components=components,
            )
            body = template.body or ""
            for i, p in enumerate(params or [], start=1):
                body = body.replace(f"{{{{{i}}}}}", p)
            text = body
        else:
            provider_id = client.send_whatsapp_text(
                phone_number_id=account.external_id, token=token, to=to, text=text or ""
            )
    except MetaError as exc:
        raise SendError(str(exc)) from exc
    msg = _add_message(
        db,
        conv,
        direction=MessageDirection.OUTBOUND,
        source=MessageSource.AGENT,
        provider_id=provider_id,
        type_="template" if template else "text",
        text=text,
        media=None,
        status=MessageStatus.SENT,
        sent_at=now,
        sent_by=sent_by,
        template_name=template.name if template else None,
    )
    assert msg is not None
    conv.unread_count = 0
    db.commit()
    return msg


def new_pin() -> str:
    return f"{secrets.randbelow(10**6):06d}"


def sync_templates(db: Session, client: MetaClient, account: ChannelAccount) -> int:
    rows = client.list_templates(waba_id=account.waba_id or "", token=account_token(account))
    seen = 0
    for t in rows:
        body = next(
            (c.get("text") for c in t.get("components") or [] if c.get("type") == "BODY"), None
        )
        values = {
            "vendor_id": account.vendor_id,
            "channel_account_id": account.id,
            "name": t["name"],
            "language": t["language"],
            "category": t.get("category"),
            "status": t.get("status", ""),
            "body": body,
            "param_count": (body or "").count("{{"),
        }
        db.execute(
            insert(MessageTemplate)
            .values(id=uuid.uuid4(), **values)
            .on_conflict_do_update(
                constraint="uq_message_templates_account_name_lang",
                set_={k: values[k] for k in ("category", "status", "body", "param_count")},
            )
        )
        seen += 1
    db.commit()
    return seen


def mark_read(db: Session, conv: Conversation) -> None:
    db.execute(update(Conversation).where(Conversation.id == conv.id).values(unread_count=0))
    db.commit()


# ---------------------------------------------------------------- media (worker)

MAX_MEDIA_BYTES = 16 * 1024 * 1024


@jobs.handler("inbox.fetch_media")
def fetch_media(db: Session, payload: dict[str, Any]) -> None:
    """Copy an inbound attachment from Meta (its URL expires in minutes) to private storage."""
    from app.api.deps import get_meta_client, get_storage
    from app.core.config import get_settings

    msg = db.get(Message, uuid.UUID(payload["message_id"]))
    if msg is None or not msg.media or msg.media.get("storage_path") or not msg.media.get("id"):
        return
    storage = get_storage(get_settings())
    if storage is None:
        return  # storage not configured (local dev): keep the reference only
    conv = db.get(Conversation, msg.conversation_id)
    assert conv is not None
    data, mime = get_meta_client(get_settings()).get_media(
        media_id=msg.media["id"], token=account_token(conv.account)
    )
    if not data or len(data) > MAX_MEDIA_BYTES:
        msg.media = {**msg.media, "skipped": "empty" if not data else "too_large"}
        db.commit()
        return
    ext = {
        "image/jpeg": "jpg",
        "image/png": "png",
        "image/webp": "webp",
        "application/pdf": "pdf",
    }.get(mime, "bin")
    path = f"inbox/{msg.vendor_id}/{msg.id}.{ext}"
    storage.upload(path, data, mime)
    msg.media = {**msg.media, "storage_path": path, "mime_type": mime}
    db.commit()
