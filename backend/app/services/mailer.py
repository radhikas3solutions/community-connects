"""Transactional email (Resend). Off until RESEND_API_KEY is set; sending never blocks a request."""

import logging
from dataclasses import dataclass, field
from typing import Protocol

import httpx2

from app.core.config import Settings

log = logging.getLogger(__name__)

RESEND_API = "https://api.resend.com/emails"


class Mailer(Protocol):
    def send(
        self, *, to: list[str], subject: str, text: str, reply_to: str | None = None
    ) -> None: ...


class ResendMailer:
    def __init__(self, settings: Settings, client: httpx2.Client | None = None) -> None:
        self._key = settings.resend_api_key
        self._from = settings.email_from
        self._client = client or httpx2.Client(timeout=15)

    def send(self, *, to: list[str], subject: str, text: str, reply_to: str | None = None) -> None:
        body: dict[str, object] = {"from": self._from, "to": to, "subject": subject, "text": text}
        if reply_to:
            body["reply_to"] = reply_to
        try:
            r = self._client.post(
                RESEND_API, json=body, headers={"Authorization": f"Bearer {self._key}"}
            )
        except httpx2.HTTPError as exc:
            log.warning("email.failed reason=%s", type(exc).__name__)
            return
        if r.status_code >= 400:
            log.warning("email.failed status=%s body=%s", r.status_code, r.text[:300])
            return
        log.info("email.sent to=%d subject=%r", len(to), subject)


@dataclass
class FakeMailer:
    """Collects messages instead of sending them (tests)."""

    sent: list[dict[str, object]] = field(default_factory=list)

    def send(self, *, to: list[str], subject: str, text: str, reply_to: str | None = None) -> None:
        self.sent.append({"to": to, "subject": subject, "text": text, "reply_to": reply_to})
