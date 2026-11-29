"""Split a Meta webhook body into separate events, each with a stable idempotency key.

Meta retries deliveries and may batch several messages in one body, so we store and process each
message / status / Instagram event once, keyed by its own id.
"""

import hashlib
import json
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class MetaEvent:
    channel: str  # "whatsapp" | "instagram"
    kind: str  # "message" | "status" | "echo" | "history" | "account" | "template" | "other"
    key: str  # unique per provider; the idempotency key
    account_id: str | None  # WABA id / phone number id / Instagram account id
    data: dict[str, Any]


def _digest(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:40]


def split_events(body: dict[str, Any]) -> list[MetaEvent]:
    obj = body.get("object")
    out: list[MetaEvent] = []
    for entry in body.get("entry") or []:
        if obj == "whatsapp_business_account":
            out += _whatsapp(entry)
        elif obj == "instagram":
            out += _instagram(entry)
        else:
            out.append(MetaEvent("unknown", "other", f"other:{_digest(entry)}", None, entry))
    return out


def _whatsapp(entry: dict[str, Any]) -> list[MetaEvent]:
    out: list[MetaEvent] = []
    for change in entry.get("changes") or []:
        field = change.get("field")
        value = change.get("value") or {}
        phone_id = (value.get("metadata") or {}).get("phone_number_id") or entry.get("id")
        base = {
            "field": field,
            "metadata": value.get("metadata"),
            "contacts": value.get("contacts"),
        }
        if field == "messages":
            for m in value.get("messages") or []:
                out.append(
                    MetaEvent(
                        "whatsapp",
                        "message",
                        f"wa:msg:{m.get('id')}",
                        phone_id,
                        {**base, "message": m},
                    )
                )
            for s in value.get("statuses") or []:
                key = f"wa:status:{s.get('id')}:{s.get('status')}"
                out.append(MetaEvent("whatsapp", "status", key, phone_id, {**base, "status": s}))
        elif field == "smb_message_echoes":  # coexistence: sent from the WhatsApp Business app
            for m in value.get("message_echoes") or []:
                out.append(
                    MetaEvent(
                        "whatsapp",
                        "echo",
                        f"wa:echo:{m.get('id')}",
                        phone_id,
                        {**base, "message": m},
                    )
                )
        elif field in ("history", "smb_app_state_sync"):
            out.append(
                MetaEvent(
                    "whatsapp",
                    "history",
                    f"wa:{field}:{_digest(value)}",
                    phone_id,
                    {**base, "value": value},
                )
            )
        elif field == "message_template_status_update":
            out.append(
                MetaEvent(
                    "whatsapp",
                    "template",
                    f"wa:tpl:{_digest(value)}",
                    entry.get("id"),
                    {**base, "value": value},
                )
            )
        else:
            out.append(
                MetaEvent(
                    "whatsapp",
                    "account",
                    f"wa:{field}:{_digest(value)}",
                    entry.get("id"),
                    {**base, "value": value},
                )
            )
    return out


def _instagram(entry: dict[str, Any]) -> list[MetaEvent]:
    out: list[MetaEvent] = []
    ig_id = entry.get("id")
    for m in entry.get("messaging") or []:
        msg = m.get("message") or {}
        if msg.get("mid"):
            kind = "echo" if msg.get("is_echo") else "message"
            out.append(MetaEvent("instagram", kind, f"ig:msg:{msg['mid']}", ig_id, {"event": m}))
        elif m.get("read"):
            out.append(
                MetaEvent("instagram", "status", f"ig:read:{_digest(m)}", ig_id, {"event": m})
            )
        else:
            out.append(
                MetaEvent("instagram", "other", f"ig:other:{_digest(m)}", ig_id, {"event": m})
            )
    return out
