"""In-app notifications, with an email for the first unread one about the same thing.

Unread notifications that share a `dedupe_key` (e.g. one chat) are merged: the bell shows
"3 new messages from Ravi" instead of three rows, and only the first one sends an email, so a
burst of messages never floods anyone's inbox.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Notification, Profile


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    text: str


def notify(
    db: Session,
    profile_id: uuid.UUID,
    *,
    kind: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
    data: dict[str, Any] | None = None,
    dedupe_key: str | None = None,
    email_subject: str | None = None,
    email_text: str | None = None,
) -> Email | None:
    """Add (or merge into) a notification; the caller commits and sends the returned email."""
    body = body[:300] if body else None
    if dedupe_key is not None:
        existing = db.scalar(
            select(Notification).where(
                Notification.profile_id == profile_id,
                Notification.dedupe_key == dedupe_key,
                Notification.read_at.is_(None),
            )
        )
        if existing is not None:
            existing.title = title[:200]
            existing.body = body
            if link is not None:  # point at the latest thing the title now describes
                existing.link = link
            if data is not None:
                existing.data = data
            existing.count += 1
            existing.updated_at = datetime.now(UTC)
            return None
    db.add(
        Notification(
            profile_id=profile_id,
            kind=kind,
            title=title[:200],
            body=body,
            link=link,
            data=data or {},
            dedupe_key=dedupe_key,
        )
    )
    if email_subject is None or email_text is None:
        return None
    recipient = db.get(Profile, profile_id)
    if recipient is None or not recipient.email:
        return None
    return Email(to=recipient.email, subject=email_subject, text=email_text)
