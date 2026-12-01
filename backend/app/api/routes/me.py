from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_profile, get_geocoder
from app.db.session import get_db
from app.models import Profile
from app.schemas.profile import ProfileOut, ProfileUpdate
from app.services.geocode import Geocoder
from app.services.near_me import locate_profile, needs_location

router = APIRouter(prefix="/me", tags=["me"])

AREA_FIELDS = ("zip_code", "city", "country")


@router.get("", response_model=ProfileOut)
def read_me(
    profile: Profile = Depends(get_current_profile),
    db: Session = Depends(get_db),
    geocoder: Geocoder = Depends(get_geocoder),
) -> Profile:
    if needs_location(profile):
        # Once per ZIP: a ZIP that can't be found is marked checked and not looked up again.
        locate_profile(profile, geocoder)
        db.commit()
        db.refresh(profile)
    return profile


@router.patch("", response_model=ProfileOut)
def update_me(
    payload: ProfileUpdate,
    profile: Profile = Depends(get_current_profile),
    db: Session = Depends(get_db),
    geocoder: Geocoder = Depends(get_geocoder),
) -> Profile:
    before = tuple(getattr(profile, f) for f in AREA_FIELDS)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(profile, key, value)
    if tuple(getattr(profile, f) for f in AREA_FIELDS) != before:
        locate_profile(profile, geocoder)
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile
