"""A shop's team: invite staff by email, choose what each may do, remove them.

Owners (and staff with the "admin" permission) manage the team. Staff accounts need a plan that
includes them. An invitation is a single-use link sent by email; only a hash of its token is
stored, and it can only be accepted by someone signed in with the invited email address.
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_profile, get_mailer
from app.api.routes.vendors import _get_editable_vendor
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models import Profile, Vendor, VendorInvitation, VendorMember
from app.models.enums import VendorPermission, VendorRole, VendorStatus
from app.services.mailer import Mailer
from app.services.notify import notify
from app.services.vendor_plans import vendor_plan

router = APIRouter(tags=["team"])

INVITE_DAYS = 7
MAX_PENDING_INVITES = 10


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class PermissionsIn(BaseModel):
    permissions: list[VendorPermission] = Field(default_factory=list, max_length=8)

    @field_validator("permissions")
    @classmethod
    def _unique(cls, v: list[VendorPermission]) -> list[VendorPermission]:
        return list(dict.fromkeys(v))


class InviteIn(PermissionsIn):
    email: EmailStr


class MemberOut(BaseModel):
    id: uuid.UUID
    profile_id: uuid.UUID
    name: str | None
    email: str | None
    role: VendorRole
    permissions: list[str]
    is_you: bool


class InvitationOut(BaseModel):
    id: uuid.UUID
    email: str
    permissions: list[str]
    expires_at: datetime


class TeamOut(BaseModel):
    members: list[MemberOut]
    invitations: list[InvitationOut]
    staff_allowed: bool  # the shop's plan includes staff accounts
    all_permissions: list[VendorPermission]


class InviteCreatedOut(TeamOut):
    invite_link: str  # shown once, so the owner can also share it directly


class AcceptIn(BaseModel):
    token: str = Field(min_length=20, max_length=100)


class AcceptedOut(BaseModel):
    vendor_id: uuid.UUID
    vendor_slug: str
    vendor_name: str


def _team(db: Session, vendor: Vendor, viewer: Profile, settings: Settings) -> TeamOut:
    now = datetime.now(UTC)
    profiles = {
        p.id: p
        for p in db.scalars(
            select(Profile).where(Profile.id.in_([m.profile_id for m in vendor.members]))
        )
    }
    invitations = db.scalars(
        select(VendorInvitation)
        .where(
            VendorInvitation.vendor_id == vendor.id,
            VendorInvitation.accepted_at.is_(None),
            VendorInvitation.revoked_at.is_(None),
            VendorInvitation.expires_at > now,
        )
        .order_by(VendorInvitation.created_at)
    )
    members = sorted(vendor.members, key=lambda m: (m.role != VendorRole.OWNER, str(m.created_at)))
    return TeamOut(
        members=[
            MemberOut(
                id=m.id,
                profile_id=m.profile_id,
                name=getattr(profiles.get(m.profile_id), "display_name", None),
                email=getattr(profiles.get(m.profile_id), "email", None),
                role=m.role,
                permissions=(
                    [p.value for p in VendorPermission]
                    if m.role == VendorRole.OWNER
                    else list(m.permissions or [])
                ),
                is_you=m.profile_id == viewer.id,
            )
            for m in members
        ],
        invitations=[
            InvitationOut(
                id=i.id, email=i.email, permissions=list(i.permissions), expires_at=i.expires_at
            )
            for i in invitations
        ],
        staff_allowed=vendor_plan(db, vendor.id, settings).staff_accounts,
        all_permissions=list(VendorPermission),
    )


def _staff_member(vendor: Vendor, member_id: uuid.UUID) -> VendorMember:
    member = next((m for m in vendor.members if m.id == member_id), None)
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Team member not found")
    if member.role == VendorRole.OWNER:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The owner can't be changed")
    return member


@router.get("/vendors/{vendor_id}/team", response_model=TeamOut)
def get_team(
    vendor_id: uuid.UUID,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    settings: Settings = Depends(get_settings),
) -> TeamOut:
    vendor = _get_editable_vendor(db, vendor_id, profile, VendorPermission.ADMIN)
    return _team(db, vendor, profile, settings)


@router.post(
    "/vendors/{vendor_id}/team/invitations",
    response_model=InviteCreatedOut,
    status_code=status.HTTP_201_CREATED,
)
def invite(
    vendor_id: uuid.UUID,
    payload: InviteIn,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    settings: Settings = Depends(get_settings),
    mailer: Mailer | None = Depends(get_mailer),
) -> InviteCreatedOut:
    vendor = _get_editable_vendor(db, vendor_id, profile, VendorPermission.ADMIN)
    if not vendor_plan(db, vendor.id, settings).staff_accounts:
        raise HTTPException(
            status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "code": "plan_limit",
                "message": "Staff accounts need a plan that includes them",
            },
        )
    email = payload.email.lower()
    member_emails = {
        (p.email or "").lower()
        for p in db.scalars(
            select(Profile).where(Profile.id.in_([m.profile_id for m in vendor.members]))
        )
    }
    if email in member_emails:
        raise HTTPException(status.HTTP_409_CONFLICT, "Already on the team")
    now = datetime.now(UTC)
    pending = list(
        db.scalars(
            select(VendorInvitation).where(
                VendorInvitation.vendor_id == vendor.id,
                VendorInvitation.accepted_at.is_(None),
                VendorInvitation.revoked_at.is_(None),
                VendorInvitation.expires_at > now,
            )
        )
    )
    if len(pending) >= MAX_PENDING_INVITES:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many open invitations")
    for old in pending:
        if old.email == email:
            old.revoked_at = now  # a new invitation replaces the old one
    token = secrets.token_urlsafe(32)
    db.add(
        VendorInvitation(
            vendor_id=vendor.id,
            email=email,
            permissions=[p.value for p in payload.permissions],
            token_hash=_hash(token),
            invited_by=profile.id,
            expires_at=now + timedelta(days=INVITE_DAYS),
        )
    )
    db.commit()
    db.refresh(vendor)
    link = f"{settings.site_url}/vendor/team/join?token={token}"
    if mailer is not None:
        background.add_task(
            mailer.send,
            to=[email],
            subject=f"Join {vendor.name} on AskMitra",
            text=(
                f"{profile.display_name or 'The owner'} invited you to help run {vendor.name} "
                f"on AskMitra.\n\nAccept within {INVITE_DAYS} days (sign in with this email "
                f"address): {link}\n"
            ),
        )
    return InviteCreatedOut(**_team(db, vendor, profile, settings).model_dump(), invite_link=link)


@router.delete("/vendors/{vendor_id}/team/invitations/{invitation_id}", response_model=TeamOut)
def revoke(
    vendor_id: uuid.UUID,
    invitation_id: uuid.UUID,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    settings: Settings = Depends(get_settings),
) -> TeamOut:
    vendor = _get_editable_vendor(db, vendor_id, profile, VendorPermission.ADMIN)
    inv = db.get(VendorInvitation, invitation_id)
    if inv is None or inv.vendor_id != vendor.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invitation not found")
    inv.revoked_at = inv.revoked_at or datetime.now(UTC)
    db.commit()
    return _team(db, vendor, profile, settings)


@router.patch("/vendors/{vendor_id}/team/{member_id}", response_model=TeamOut)
def set_permissions(
    vendor_id: uuid.UUID,
    member_id: uuid.UUID,
    payload: PermissionsIn,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    settings: Settings = Depends(get_settings),
) -> TeamOut:
    vendor = _get_editable_vendor(db, vendor_id, profile, VendorPermission.ADMIN)
    member = _staff_member(vendor, member_id)
    member.permissions = [p.value for p in payload.permissions]
    db.commit()
    db.refresh(vendor)
    return _team(db, vendor, profile, settings)


@router.delete("/vendors/{vendor_id}/team/{member_id}", response_model=TeamOut)
def remove_member(
    vendor_id: uuid.UUID,
    member_id: uuid.UUID,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
    settings: Settings = Depends(get_settings),
) -> TeamOut:
    """Remove a staff member. Staff can also remove themselves (leave the shop)."""
    vendor = db.get(Vendor, vendor_id)
    if vendor is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Shop not found")
    leaving = next((m for m in vendor.members if m.id == member_id), None)
    if leaving is None or leaving.profile_id != profile.id:
        vendor = _get_editable_vendor(db, vendor_id, profile, VendorPermission.ADMIN)
    member = _staff_member(vendor, member_id)
    left_themselves = member.profile_id == profile.id
    vendor.members.remove(member)
    db.delete(member)
    db.commit()
    db.refresh(vendor)
    if left_themselves:
        return TeamOut(
            members=[], invitations=[], staff_allowed=False, all_permissions=list(VendorPermission)
        )
    return _team(db, vendor, profile, settings)


@router.post("/team/invitations/accept", response_model=AcceptedOut)
def accept(
    payload: AcceptIn,
    db: Session = Depends(get_db),
    profile: Profile = Depends(get_current_profile),
) -> AcceptedOut:
    now = datetime.now(UTC)
    inv = db.scalar(
        select(VendorInvitation).where(VendorInvitation.token_hash == _hash(payload.token))
    )
    if (
        inv is None
        or inv.revoked_at is not None
        or inv.accepted_at is not None
        or inv.expires_at <= now
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This invitation has expired or was used")
    if (profile.email or "").lower() != inv.email:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail={
                "code": "wrong_account",
                "message": f"Sign in as {inv.email} to accept this invitation",
            },
        )
    vendor = db.get(Vendor, inv.vendor_id)
    if vendor is None or vendor.status == VendorStatus.SUSPENDED:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Shop not found")
    if not any(m.profile_id == profile.id for m in vendor.members):
        vendor.members.append(
            VendorMember(
                profile_id=profile.id, role=VendorRole.STAFF, permissions=list(inv.permissions)
            )
        )
    inv.accepted_at = now
    inv.accepted_by = profile.id
    if inv.invited_by:
        notify(
            db,
            inv.invited_by,
            kind="team_joined",
            title=f"{profile.display_name or inv.email} joined {vendor.name}",
            link="/vendor/team",
        )
    db.commit()
    return AcceptedOut(vendor_id=vendor.id, vendor_slug=vendor.slug, vendor_name=vendor.name)
