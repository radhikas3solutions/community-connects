"""Near me without a database: member points, OpenStreetMap points, coarse output."""

import uuid
from datetime import UTC, datetime

from geoalchemy2.elements import WKTElement

from app.models import Profile
from app.schemas.profile import AdminProfileOut, ProfileOut
from app.services.geocode import FakeGeocoder, point_lat_lng
from app.services.near_me import locate_profile, needs_location, osm_point


def _profile(**values: object) -> Profile:
    return Profile(
        id=uuid.uuid4(),
        email="m@example.com",
        preferred_language="en",
        role="user",
        whatsapp_opt_in=False,
        created_at=datetime.now(UTC),
        **values,
    )


def test_locate_profile_sets_point_and_checked_at() -> None:
    geocoder = FakeGeocoder(areas={"20147": (39.04381, -77.48749)})
    profile = _profile(zip_code="20147", city="Ashburn")
    assert needs_location(profile)
    locate_profile(profile, geocoder)
    assert geocoder.area_calls == [("20147", "Ashburn", None)]
    assert point_lat_lng(profile.location) == (39.0438, -77.4875)
    assert profile.location_checked_at is not None and not needs_location(profile)


def test_locate_profile_not_found_and_unavailable() -> None:
    profile = _profile(zip_code="00000")
    locate_profile(profile, FakeGeocoder(unknown={"00000"}))
    assert profile.location is None and profile.location_checked_at is not None
    assert not needs_location(profile)  # not looked up again

    profile = _profile(zip_code="20147")
    locate_profile(profile, FakeGeocoder(unavailable=True))  # doesn't raise
    assert profile.location is None and profile.location_checked_at is None
    assert needs_location(profile)  # tried again later

    profile = _profile(location=WKTElement("POINT(1 2)", srid=4326))
    locate_profile(profile, FakeGeocoder())  # ZIP and town cleared
    assert profile.location is None and not needs_location(profile)


def test_osm_point() -> None:
    assert point_lat_lng(osm_point("osm", {"lat": 39.01, "lon": -77.5})) == (39.01, -77.5)
    assert osm_point("osm", {"lat": "39", "lon": None}) is None
    assert osm_point("npi", {"lat": 39.01, "lon": -77.5}) is None
    assert osm_point("osm", None) is None


def test_profile_out_location_is_coarse_and_own_only() -> None:
    profile = _profile(zip_code="20147", location=WKTElement("POINT(-77.48749 39.04381)", 4326))
    profile.is_banned = False
    out = ProfileOut.model_validate(profile)
    assert out.location is not None and (out.location.lat, out.location.lng) == (39.04, -77.49)
    assert ProfileOut.model_validate(_profile()).location is None
    assert "location" not in AdminProfileOut.model_fields
