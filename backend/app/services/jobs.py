"""A small job queue in Postgres (stands in for SQS; same shape, no new cloud account).

Workers claim ready jobs with FOR UPDATE SKIP LOCKED, so several can run at once without taking
the same job. Failures retry with exponential backoff; after max_attempts a job is `dead` and kept
for inspection until the retention job removes it.
"""

import logging
import traceback
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Job
from app.models.enums import JobStatus

log = logging.getLogger(__name__)

Handler = Callable[[Session, dict[str, Any]], None]
HANDLERS: dict[str, Handler] = {}

# A job "running" longer than this is assumed to belong to a crashed worker and is retried.
STALE_LOCK = timedelta(minutes=10)


def handler(kind: str) -> Callable[[Handler], Handler]:
    def register(fn: Handler) -> Handler:
        HANDLERS[kind] = fn
        return fn

    return register


def enqueue(
    db: Session,
    kind: str,
    payload: dict[str, Any] | None = None,
    *,
    run_at: datetime | None = None,
    dedupe_key: str | None = None,
    max_attempts: int = 5,
) -> uuid.UUID | None:
    """Add a job (the caller commits). With a dedupe_key already queued, returns None."""
    values: dict[str, Any] = {
        "id": uuid.uuid4(),
        "kind": kind,
        "payload": payload or {},
        "max_attempts": max_attempts,
        "dedupe_key": dedupe_key,
    }
    if run_at is not None:
        values["run_at"] = run_at
    stmt = insert(Job).values(**values).on_conflict_do_nothing(constraint="uq_jobs_dedupe_key")
    result = db.execute(stmt.returning(Job.id))
    return result.scalar_one_or_none()


def backoff(attempts: int) -> timedelta:
    return timedelta(seconds=min(30 * 2 ** max(attempts - 1, 0), 3600))


def claim(db: Session, worker: str, limit: int = 10, now: datetime | None = None) -> list[Job]:
    now = now or datetime.now(UTC)
    ready = or_(
        Job.status == JobStatus.QUEUED,
        (Job.status == JobStatus.RUNNING) & (Job.locked_at < now - STALE_LOCK),
    )
    jobs = list(
        db.scalars(
            select(Job)
            .where(ready, Job.run_at <= now)
            .order_by(Job.run_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    )
    for job in jobs:
        job.status, job.locked_by, job.locked_at = JobStatus.RUNNING, worker, now
        job.attempts += 1
    db.commit()
    return jobs


def run_job(db: Session, job: Job, now: datetime | None = None) -> None:
    now = now or datetime.now(UTC)
    fn = HANDLERS.get(job.kind)
    try:
        if fn is None:
            raise LookupError(f"No handler for job kind {job.kind!r}")
        fn(db, dict(job.payload))
    except Exception as exc:  # noqa: BLE001 - every failure is recorded and retried
        db.rollback()
        job = db.merge(job)
        job.last_error = "".join(traceback.format_exception_only(exc)).strip()[:2000]
        job.locked_by = job.locked_at = None
        if job.attempts >= job.max_attempts:
            job.status, job.finished_at = JobStatus.DEAD, now
            log.error("job.dead id=%s kind=%s error=%s", job.id, job.kind, job.last_error)
        else:
            job.status, job.run_at = JobStatus.QUEUED, now + backoff(job.attempts)
            log.warning("job.retry id=%s kind=%s attempt=%s", job.id, job.kind, job.attempts)
        db.commit()
        return
    db.execute(
        update(Job)
        .where(Job.id == job.id)
        .values(
            status=JobStatus.DONE, finished_at=now, locked_by=None, locked_at=None, last_error=None
        )
    )
    db.commit()


def run_once(db: Session, worker: str, limit: int = 10) -> int:
    """Claim and run up to `limit` jobs. Returns how many ran."""
    jobs = claim(db, worker, limit)
    for job in jobs:
        run_job(db, job)
    return len(jobs)
