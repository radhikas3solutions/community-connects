"""Write to the consent audit log. Rows are only ever added."""

import hashlib
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ConsentEvent
from app.models.enums import ConsentAction


def phone_subject(phone: str) -> str:
    """Consent about a phone number is keyed by a hash, so the audit log holds no raw numbers."""
    digits = "".join(c for c in phone if c.isdigit())
    return hashlib.sha256(digits.encode()).hexdigest()


def record(
    db: Session,
    *,
    subject_type: str,
    subject_id: str,
    scope: str,
    action: ConsentAction,
    method: str,
    actor_profile_id: uuid.UUID | None = None,
    evidence: dict[str, Any] | None = None,
) -> ConsentEvent:
    event = ConsentEvent(
        subject_type=subject_type,
        subject_id=subject_id,
        scope=scope,
        action=action,
        method=method,
        actor_profile_id=actor_profile_id,
        evidence=evidence,
    )
    db.add(event)
    return event


def current(db: Session, *, subject_type: str, subject_id: str, scope: str) -> bool:
    """True when the latest event for this subject and scope is a grant."""
    latest = db.scalars(
        select(ConsentEvent.action)
        .where(
            ConsentEvent.subject_type == subject_type,
            ConsentEvent.subject_id == subject_id,
            ConsentEvent.scope == scope,
        )
        .order_by(ConsentEvent.created_at.desc(), ConsentEvent.id.desc())
        .limit(1)
    ).first()
    return latest == ConsentAction.GRANTED
