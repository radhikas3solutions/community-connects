"""Retention: clear old raw webhook payloads and remove finished or dead jobs."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Job, WebhookEvent
from app.models.enums import JobStatus

log = logging.getLogger(__name__)

DONE_JOBS_KEPT = timedelta(days=7)


def purge(db: Session, settings: Settings, now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(UTC)
    payloads = db.execute(
        update(WebhookEvent)
        .where(
            WebhookEvent.received_at < now - timedelta(days=settings.retention_webhook_days),
            WebhookEvent.payload.is_not(None),
        )
        .values(payload=None)
    ).rowcount
    done = db.execute(
        delete(Job).where(Job.status == JobStatus.DONE, Job.finished_at < now - DONE_JOBS_KEPT)
    ).rowcount
    dead = db.execute(
        delete(Job).where(
            Job.status == JobStatus.DEAD,
            Job.finished_at < now - timedelta(days=settings.retention_dead_job_days),
        )
    ).rowcount
    db.commit()
    counts = {
        "webhook_payloads_cleared": payloads,
        "done_jobs_deleted": done,
        "dead_jobs_deleted": dead,
    }
    log.info("retention.purge %s", counts)
    return counts
