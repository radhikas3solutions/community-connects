"""Where members and directory entries are, roughly, for "near me".

A member's point is the centre of their ZIP / town. Directory entries imported from
OpenStreetMap keep their own point; the rest get the centre of their ZIP / town, looked up when
they're saved or, for older entries, by the `geo.backfill_businesses` job.

Geocoder trouble never fails a request: the point just stays empty.
"""

import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Any

from geoalchemy2.elements import WKTElement
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Business, Listing, Profile
from app.models.enums import DirectoryStatus
from app.services import jobs
from app.services.geocode import (
    AddressNotFound,
    Geocoder,
    GeocodeResult,
    GeocoderUnavailable,
    NominatimGeocoder,
)

log = logging.getLogger(__name__)

BACKFILL_KIND = "geo.backfill_businesses"
MAX_LOOKUPS_PER_RUN = 300
# Jobs run one at a time per worker: give the queue back now and then (and stay well under
# jobs.STALE_LOCK), continuing in a fresh job.
RUN_BUDGET = timedelta(seconds=90)
LOOKUP_PAUSE_S = 1.1  # Nominatim: at most one request a second
DEFAULT_BUSINESS_COUNTRY = "US"  # directory entries have US ZIPs (see schemas/business.py)
POINT_PRECISION = 4  # ~10 m: plenty for the centre of a ZIP or town


def point(lat: float, lng: float, precision: int = POINT_PRECISION) -> WKTElement:
    return WKTElement(f"POINT({round(lng, precision)} {round(lat, precision)})", srid=4326)


def osm_point(source: str | None, source_data: dict[str, Any] | None) -> WKTElement | None:
    """The point an OpenStreetMap import came with, if any."""
    if source != "osm" or not source_data:
        return None
    lat, lon = source_data.get("lat"), source_data.get("lon")
    if isinstance(lat, int | float) and isinstance(lon, int | float):
        return point(float(lat), float(lon), precision=6)
    return None


def _area(
    geocoder: Geocoder, zip_code: str | None, city: str | None, country: str | None
) -> GeocodeResult | None:
    """geocode_area, or None when it can't be found. GeocoderUnavailable propagates."""
    try:
        return geocoder.geocode_area(zip_code, city, country)
    except AddressNotFound:
        return None


# ---------------------------------------------------------------- members


def locate_profile(profile: Profile, geocoder: Geocoder) -> None:
    """Set the member's point from their ZIP / town (the caller commits). Never raises."""
    if not (profile.zip_code or profile.city):
        profile.location = None
        profile.location_checked_at = None
        return
    try:
        found = _area(geocoder, profile.zip_code, profile.city, profile.country)
    except GeocoderUnavailable as exc:
        # Unknown for now: GET /me tries again (location_checked_at stays empty).
        log.warning("near_me.profile_geocoder_unavailable profile=%s error=%s", profile.id, exc)
        profile.location = None
        profile.location_checked_at = None
        return
    profile.location_checked_at = datetime.now(UTC)
    if found is None:
        log.info("near_me.profile_area_not_found profile=%s", profile.id)
        profile.location = None
    else:
        profile.location = point(found.lat, found.lng)


def needs_location(profile: Profile) -> bool:
    return bool(
        (profile.zip_code or profile.city)
        and profile.location is None
        and profile.location_checked_at is None
    )


# ---------------------------------------------------------------- listings

LISTING_PRECISION = 2  # ~1 km, like a pickup point the seller picks on the map


def locate_listing(listing: Listing, geocoder: Geocoder) -> None:
    """A listing with no map point gets the centre of its ZIP / town, so it shows up "near
    you" (the caller commits). Never raises: on trouble the point just stays empty."""
    if listing.location is not None or not (listing.zip_code or listing.city):
        return
    try:
        found = _area(geocoder, listing.zip_code, listing.city, listing.country)
    except GeocoderUnavailable as exc:
        log.warning("near_me.listing_geocoder_unavailable id=%s error=%s", listing.id, exc)
        return
    if found is not None:
        listing.location = point(found.lat, found.lng, precision=LISTING_PRECISION)


# ---------------------------------------------------------------- directory entries


def locate_business(db: Session, business: Business, geocoder: Geocoder) -> None:
    """After an entry's address / town / ZIP changed (the caller commits). Never raises.

    OpenStreetMap points win. If the geocoder is down, the backfill job picks the entry up later.
    """
    found_osm = osm_point(business.source, business.source_data)
    if found_osm is not None:
        business.location = found_osm
        return
    business.location = None
    business.location_checked_at = None
    if not (business.zip_code or business.city):
        return
    try:
        found = _area(geocoder, business.zip_code, business.city, DEFAULT_BUSINESS_COUNTRY)
    except GeocoderUnavailable as exc:
        log.warning("near_me.business_geocoder_unavailable id=%s error=%s", business.id, exc)
        hour = datetime.now(UTC).strftime("%Y%m%d%H")
        jobs.enqueue(db, BACKFILL_KIND, dedupe_key=f"{BACKFILL_KIND}:{hour}")
        return
    business.location_checked_at = datetime.now(UTC)
    if found is not None:
        business.location = point(found.lat, found.lng)


def _missing_location() -> tuple[ColumnElement[bool], ...]:
    return (
        Business.location.is_(None),
        Business.location_checked_at.is_(None),
        Business.status != DirectoryStatus.REMOVED,
        (Business.zip_code.is_not(None)) | (Business.city.is_not(None)),
    )


def _group_key(zip_code: str | None, city: str | None) -> tuple[str | None, str | None]:
    """Entries with a ZIP are grouped by ZIP; the rest by town (case-insensitive)."""
    if zip_code:
        return zip_code.strip()[:5], None
    return None, (city or "").strip().lower() or None


def backfill_businesses(
    db: Session,
    geocoder: Geocoder,
    *,
    max_lookups: int = MAX_LOOKUPS_PER_RUN,
    budget: timedelta = RUN_BUDGET,
    pause: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> int:
    """Give directory entries without a point the centre of their ZIP (or town): one lookup per
    distinct ZIP / town. Re-enqueues itself when more remain. Returns the number of lookups.

    Commits after each group, so a crash or a geocoder outage keeps the progress made.
    """
    rows = db.execute(
        select(Business.zip_code, Business.city, func.count())
        .where(*_missing_location())
        .group_by(Business.zip_code, Business.city)
    ).all()
    groups: dict[tuple[str | None, str | None], str | None] = {}  # key -> a town to search with
    for zip_code, city, _n in rows:
        key = _group_key(zip_code, city)
        if key != (None, None):
            groups.setdefault(key, (city or "").strip() or None)
    ordered = sorted(groups, key=lambda k: (k[0] is None, k[0] or "", k[1] or ""))

    started = clock()
    lookups = 0
    for key in ordered:
        if lookups >= max_lookups or (lookups and clock() - started > budget.total_seconds()):
            break
        zip5, town = key
        if lookups:
            pause(LOOKUP_PAUSE_S)
        lookups += 1
        try:
            found = _area(
                geocoder,
                zip5,
                groups[key] if zip5 else town,
                DEFAULT_BUSINESS_COUNTRY,
            )
        except GeocoderUnavailable as exc:
            log.warning("near_me.backfill_geocoder_unavailable error=%s", exc)
            raise  # the job retries with backoff; finished groups are already committed
        members = select(Business).where(*_missing_location())
        if zip5:
            members = members.where(func.left(func.trim(Business.zip_code), 5) == zip5)
        else:
            members = members.where(
                Business.zip_code.is_(None) | (func.trim(Business.zip_code) == ""),
                func.lower(func.trim(Business.city)) == town,
            )
        now = datetime.now(UTC)
        for business in db.scalars(members):
            business.location_checked_at = now
            if found is not None:
                business.location = point(found.lat, found.lng)
        db.commit()

    remaining = len(ordered) - lookups
    if remaining > 0:
        jobs.enqueue(db, BACKFILL_KIND, run_at=datetime.now(UTC) + timedelta(seconds=5))
        db.commit()
    log.info("near_me.backfill lookups=%d remaining_groups=%d", lookups, max(remaining, 0))
    return lookups


@lru_cache
def _worker_geocoder() -> Geocoder:
    return NominatimGeocoder(get_settings())


@jobs.handler(BACKFILL_KIND)
def _backfill_job(db: Session, payload: dict[str, Any]) -> None:
    backfill_businesses(db, _worker_geocoder())
