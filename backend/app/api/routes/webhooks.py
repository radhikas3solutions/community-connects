"""Inbound webhooks from Meta (WhatsApp Business Cloud API, Instagram).

GET answers Meta's subscription check. POST checks X-Hub-Signature-256 over the raw body, stores
each event once (idempotent on its id) and queues it; the response is fast and always 200 once the
signature is good, so Meta doesn't retry what we already have.

In mock mode, staff can inject sample events through the same path (`/dev/meta/simulate`).
"""

import json
import logging
import time
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import require_staff
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models import Profile
from app.services.meta.ingest import ingest
from app.services.meta.signature import SignatureError, verify_signature, verify_subscription

log = logging.getLogger(__name__)

router = APIRouter(tags=["webhooks"])

MAX_BODY = 1_000_000  # Meta batches are small; refuse anything absurd before hashing it


@router.get("/webhooks/meta", response_class=PlainTextResponse)
def meta_verify(
    mode: str | None = Query(default=None, alias="hub.mode"),
    token: str | None = Query(default=None, alias="hub.verify_token"),
    challenge: str = Query(default="", alias="hub.challenge"),
    settings: Settings = Depends(get_settings),
) -> str:
    if not verify_subscription(mode, token, settings.meta_webhook_verify_token):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Verification failed")
    return challenge


@router.post("/webhooks/meta")
async def meta_webhook(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, int]:
    if not settings.meta_app_secret:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Meta webhooks are not set up")
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Too large")
    try:
        verify_signature(body, x_hub_signature_256, settings.meta_app_secret)
    except SignatureError as exc:
        log.warning("meta.webhook.rejected reason=%s", exc)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid signature") from exc
    try:
        payload = json.loads(body)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid JSON") from exc
    return ingest(db, payload)


# ---------------------------------------------------------------- mock mode


class SimulateIn(BaseModel):
    kind: Literal["text", "image", "contact", "status", "instagram_text"] = "text"
    from_phone: str = Field(default="15551230000", pattern=r"^\d{8,15}$")
    phone_number_id: str = Field(default="mock-phone-number-id", max_length=64)
    text: str = Field(default="Hi! Is the blue tunic available in M?", max_length=4096)
    message_id: str | None = Field(default=None, max_length=128)  # repeat one to test idempotency


def sample_payload(s: SimulateIn) -> dict[str, Any]:
    """A webhook body shaped like Meta's, for mock mode and tests."""
    mid = s.message_id or f"wamid.mock.{uuid.uuid4().hex}"
    ts = str(int(time.time()))
    if s.kind == "instagram_text":
        return {
            "object": "instagram",
            "entry": [
                {
                    "id": "mock-ig-account",
                    "time": int(ts),
                    "messaging": [
                        {
                            "sender": {"id": "mock-igsid"},
                            "recipient": {"id": "mock-ig-account"},
                            "timestamp": int(ts) * 1000,
                            "message": {"mid": mid, "text": s.text},
                        }
                    ],
                }
            ],
        }
    message: dict[str, Any] = {"from": s.from_phone, "id": mid, "timestamp": ts}
    value: dict[str, Any] = {
        "messaging_product": "whatsapp",
        "metadata": {"display_phone_number": "15550000000", "phone_number_id": s.phone_number_id},
        "contacts": [{"profile": {"name": "Mock Customer"}, "wa_id": s.from_phone}],
    }
    if s.kind == "status":
        value["statuses"] = [
            {"id": mid, "status": "delivered", "timestamp": ts, "recipient_id": s.from_phone}
        ]
    else:
        if s.kind == "text":
            message |= {"type": "text", "text": {"body": s.text}}
        elif s.kind == "image":
            message |= {
                "type": "image",
                "image": {"id": "mock-media-id", "mime_type": "image/jpeg", "caption": s.text},
            }
        else:
            message |= {
                "type": "contacts",
                "contacts": [
                    {
                        "name": {"formatted_name": "Lakshmi Tailors"},
                        "phones": [{"phone": "+1 703 555 0142"}],
                    }
                ],
            }
        value["messages"] = [message]
    return {
        "object": "whatsapp_business_account",
        "entry": [{"id": "mock-waba", "changes": [{"field": "messages", "value": value}]}],
    }


@router.post("/dev/meta/simulate", tags=["dev"])
def simulate(
    payload: SimulateIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _: Profile = Depends(require_staff),
) -> dict[str, int]:
    if settings.meta_live:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return ingest(db, sample_payload(payload))
