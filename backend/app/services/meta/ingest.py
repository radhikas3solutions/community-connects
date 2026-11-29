"""Store inbound Meta events once and queue them. Used by the webhook and by mock mode."""

import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import WebhookEvent
from app.models.enums import WebhookStatus
from app.services import jobs
from app.services.meta.events import split_events

log = logging.getLogger(__name__)

PROVIDER = "meta"


def ingest(db: Session, body: dict[str, Any], new_ids: list[str] | None = None) -> dict[str, int]:
    """Insert each event (duplicates are skipped by the unique key) and enqueue the new ones."""
    new = dup = 0
    for ev in split_events(body):
        stmt = (
            insert(WebhookEvent)
            .values(
                provider=PROVIDER,
                event_key=ev.key[:255],
                channel=ev.channel,
                kind=ev.kind,
                account_id=ev.account_id,
                payload=ev.data,
            )
            .on_conflict_do_nothing(constraint="uq_webhook_events_provider_key")
            .returning(WebhookEvent.id)
        )
        event_id = db.execute(stmt).scalar_one_or_none()
        if event_id is None:
            dup += 1
            continue
        new += 1
        if new_ids is not None:
            new_ids.append(str(event_id))
        jobs.enqueue(
            db, "meta.event", {"event_id": str(event_id)}, dedupe_key=f"meta.event:{event_id}"
        )
    db.commit()
    if new or dup:
        log.info("meta.webhook new=%s duplicate=%s", new, dup)
    return {"new": new, "duplicate": dup}


@jobs.handler("meta.event")
def process_event(db: Session, payload: dict[str, Any]) -> None:
    """Apply an event to the shop inbox it belongs to; events for no connected shop are ignored."""
    from app.services import inbox  # imported here: inbox imports jobs, which imports nothing back

    ev = db.scalars(select(WebhookEvent).where(WebhookEvent.id == payload["event_id"])).first()
    if ev is None or ev.status != WebhookStatus.RECEIVED:
        return
    used = inbox.handle_event(db, ev)
    ev.status = WebhookStatus.PROCESSED if used else WebhookStatus.IGNORED
    ev.processed_at = datetime.now(UTC)
    db.commit()
