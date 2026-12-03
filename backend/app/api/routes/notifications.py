"""The notification bell: your latest notifications, and marking them read."""

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.deps import get_current_profile
from app.db.session import get_db
from app.models import Notification, Profile

router = APIRouter(prefix="/notifications", tags=["notifications"])

LIMIT = 50


class NotificationOut(BaseModel):
    id: uuid.UUID
    kind: str
    title: str
    body: str | None
    link: str | None
    data: dict[str, Any]
    count: int
    read: bool
    updated_at: datetime


class NotificationsOut(BaseModel):
    unread: int
    items: list[NotificationOut]


class ReadIn(BaseModel):
    ids: list[uuid.UUID] | None = None  # None = all


@router.get("", response_model=NotificationsOut)
def my_notifications(
    db: Session = Depends(get_db), profile: Profile = Depends(get_current_profile)
) -> NotificationsOut:
    rows = db.scalars(
        select(Notification)
        .where(Notification.profile_id == profile.id)
        .order_by(Notification.updated_at.desc())
        .limit(LIMIT)
    )
    unread = db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.profile_id == profile.id, Notification.read_at.is_(None))
    )
    return NotificationsOut(
        unread=unread or 0,
        items=[
            NotificationOut(
                id=n.id,
                kind=n.kind,
                title=n.title,
                body=n.body,
                link=n.link,
                data=n.data or {},
                count=n.count,
                read=n.read_at is not None,
                updated_at=n.updated_at,
            )
            for n in rows
        ],
    )


@router.post("/read", response_model=NotificationsOut)
def mark_read(
    payload: ReadIn,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
) -> NotificationsOut:
    stmt = (
        update(Notification)
        .where(Notification.profile_id == profile.id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    if payload.ids is not None:
        stmt = stmt.where(Notification.id.in_(payload.ids))
    db.execute(stmt)
    db.commit()
    return my_notifications(db, profile)
