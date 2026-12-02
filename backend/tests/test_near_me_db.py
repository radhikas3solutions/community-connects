"""Near me: members' ZIP points, directory search around a point, the ZIP backfill job."""

import uuid

import pytest
from fastapi.testclient import TestClient
from geoalchemy2.elements import WKTElement
from sqlalchemy import select, update

from app.api.deps import get_geocoder
from app.db.session import get_sessionmaker
from app.models import Business, Category, Job, Profile
from app.models.enums import DirectoryStatus, EntryKind, UserRole
from app.services.geocode import FakeGeocoder, point_lat_lng
from app.services.near_me import BACKFILL_KIND, LOOKUP_PAUSE_S, backfill_businesses
from tests.conftest import auth_header, make_token

pytestmark = pytest.mark.db

API = "/api/v1/businesses"
ASHBURN = (39.0438, -77.4874)


def _use_geocoder(client: TestClient, geocoder: FakeGeocoder) -> FakeGeocoder:
    client.app.dependency_overrides[get_geocoder] = lambda: geocoder  # type: ignore[attr-defined]
    return geocoder


def _user(client: TestClient, role: UserRole = UserRole.USER) -> tuple[uuid.UUID, dict]:
    uid = uuid.uuid4()
    headers = auth_header(make_token(uid))
    assert client.get("/api/v1/me", headers=headers).status_code == 200
    if role != UserRole.USER:
        with get_sessionmaker()() as db:
            db.execute(update(Profile).where(Profile.id == uid).values(role=role))
            db.commit()
    return uid, headers


def _profile(uid: uuid.UUID) -> Profile:
    with get_sessionmaker()() as db:
        profile = db.get(Profile, uid)
        assert profile is not None
        db.expunge(profile)
        return profile


# ---------------------------------------------------------------- members


def test_profile_update_sets_location(db_client: TestClient) -> None:
    geocoder = _use_geocoder(db_client, FakeGeocoder(areas={"20147": (39.04381, -77.48749)}))
    uid, headers = _user(db_client)
    assert geocoder.area_calls == []  # no ZIP yet: nothing to look up

    r = db_client.patch(
        "/api/v1/me", json={"zip_code": "20147", "city": "Ashburn"}, headers=headers
    )
    assert r.status_code == 200, r.text
    assert r.json()["location"] == {"lat": 39.04, "lng": -77.49}  # coarse
    assert geocoder.area_calls == [("20147", "Ashburn", None)]
    saved = _profile(uid)
    assert saved.location_checked_at is not None
    assert point_lat_lng(saved.location) == (39.0438, -77.4875)

    # Other fields don't trigger a lookup.
    db_client.patch("/api/v1/me", json={"display_name": "Ravi"}, headers=headers)
    assert len(geocoder.area_calls) == 1

    # A ZIP that can't be found clears the point; the save still works.
    geocoder.unknown.add("00000")
    r = db_client.patch("/api/v1/me", json={"zip_code": "00000"}, headers=headers)
    assert r.status_code == 200 and r.json()["location"] is None
    assert _profile(uid).location_checked_at is not None

    # The geocoder being down doesn't fail the save either.
    geocoder.unavailable = True
    r = db_client.patch("/api/v1/me", json={"zip_code": "20148"}, headers=headers)
    assert r.status_code == 200 and r.json()["zip_code"] == "20148"
    assert _profile(uid).location_checked_at is None  # GET /me tries again


def test_get_me_fills_missing_location_once(db_client: TestClient) -> None:
    geocoder = _use_geocoder(db_client, FakeGeocoder())
    uid, headers = _user(db_client)
    with get_sessionmaker()() as db:  # e.g. a ZIP saved before near me existed
        db.execute(update(Profile).where(Profile.id == uid).values(zip_code="20147"))
        db.commit()

    first = db_client.get("/api/v1/me", headers=headers).json()
    assert first["location"] == {"lat": 39.04, "lng": -77.49}
    db_client.get("/api/v1/me", headers=headers)
    assert geocoder.area_calls == [("20147", None, None)]

    # Not found: looked up once, then left alone.
    uid2, headers2 = _user(db_client)
    with get_sessionmaker()() as db:
        db.execute(update(Profile).where(Profile.id == uid2).values(zip_code="00000"))
        db.commit()
    geocoder.unknown.add("00000")
    for _ in range(2):
        r = db_client.get("/api/v1/me", headers=headers2)
        assert r.status_code == 200 and r.json()["location"] is None
    assert [c[0] for c in geocoder.area_calls].count("00000") == 1

    # Geocoder down: the request still works, and it's tried again next time.
    uid3, headers3 = _user(db_client)
    with get_sessionmaker()() as db:
        db.execute(update(Profile).where(Profile.id == uid3).values(zip_code="20166"))
        db.commit()
    geocoder.unavailable = True
    assert db_client.get("/api/v1/me", headers=headers3).status_code == 200
    geocoder.unavailable = False
    assert db_client.get("/api/v1/me", headers=headers3).json()["location"] is not None
    assert [c[0] for c in geocoder.area_calls].count("20166") == 2


# ---------------------------------------------------------------- directory search


def _category_id(slug: str) -> int:
    with get_sessionmaker()() as db:
        return db.scalars(select(Category.id).where(Category.slug == slug)).one()


def _entry(client: TestClient, staff: dict, name: str, phone: str, zip_code: str) -> str:
    body = {
        "kind": "business",
        "name": name,
        "category_id": _category_id("restaurants"),
        "phone": phone,
        "address": "1 Main St",
        "city": "Ashburn",
        "zip_code": zip_code,
    }
    r = client.post(API, json=body, headers=staff)  # staff entries are active right away
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _place(entry_id: str, point: tuple[float, float] | None) -> None:
    location = None if point is None else WKTElement(f"POINT({point[1]} {point[0]})", srid=4326)
    with get_sessionmaker()() as db:
        db.execute(
            update(Business).where(Business.id == uuid.UUID(entry_id)).values(location=location)
        )
        db.commit()


def test_directory_search_near_a_point(db_client: TestClient) -> None:
    geocoder = _use_geocoder(db_client, FakeGeocoder(point=ASHBURN))
    _, staff = _user(db_client, UserRole.MODERATOR)
    reston = _entry(db_client, staff, "Reston Biryani", "703-555-0101", "20190")
    sterling = _entry(db_client, staff, "Sterling Tiffins", "703-555-0102", "20164")
    richmond = _entry(db_client, staff, "Richmond Dosa", "804-555-0103", "23220")
    no_point = _entry(db_client, staff, "Brambleton Chaat", "703-555-0104", "20148")
    assert len(geocoder.area_calls) == 4  # each entry got its ZIP's centre when saved
    _place(reston, (38.9586, -77.3570))  # ~14 km
    _place(sterling, (39.0062, -77.4286))  # ~6.5 km
    _place(richmond, (37.5407, -77.4360))  # ~167 km
    _place(no_point, None)

    near = {"lat": ASHBURN[0], "lng": ASHBURN[1], "category": "restaurants"}
    r = db_client.get(API, params={**near, "sort": "nearest"})
    assert r.status_code == 200, r.text
    page = r.json()
    names = [b["name"] for b in page["items"]]
    assert names == ["Sterling Tiffins", "Reston Biryani"]  # default 40 km; Richmond is out
    assert page["total"] == 2
    assert 5 < page["items"][0]["distance_km"] < 8
    assert 12 < page["items"][1]["distance_km"] < 16

    # A bigger radius brings Richmond in, last.
    r = db_client.get(API, params={**near, "sort": "nearest", "radius_km": 200})
    assert [b["name"] for b in r.json()["items"]][-1] == "Richmond Dosa"

    # Entries not on the map come in only for the member's own ZIP, after the mapped ones.
    r = db_client.get(API, params={**near, "sort": "nearest", "zip": "20148"})
    items = r.json()["items"]
    assert [b["name"] for b in items] == [
        "Sterling Tiffins",
        "Reston Biryani",
        "Brambleton Chaat",
    ]
    assert items[-1]["distance_km"] is None
    # Default order (verified, then name) still puts the ZIP-only ones last.
    r = db_client.get(API, params={**near, "zip": "20148"})
    assert [b["name"] for b in r.json()["items"]][-1] == "Brambleton Chaat"

    # Without a point nothing changes, and there are no distances.
    r = db_client.get(API, params={"category": "restaurants"})
    assert r.json()["total"] == 4
    assert all(b["distance_km"] is None for b in r.json()["items"])

    assert db_client.get(API, params={"lat": 39}).status_code == 422
    assert db_client.get(API, params={"radius_km": 10}).status_code == 422
    assert db_client.get(API, params={**near, "radius_km": 500}).status_code == 422
    assert db_client.get(API, params={**near, "sort": "price"}).status_code == 422


def test_business_edit_updates_point(db_client: TestClient) -> None:
    geocoder = _use_geocoder(db_client, FakeGeocoder(areas={"20164": (39.006, -77.429)}))
    _, staff = _user(db_client, UserRole.MODERATOR)
    entry = _entry(db_client, staff, "Godavari Kitchen", "703-555-0105", "20147")
    r = db_client.patch(f"{API}/{entry}", json={"hours": "9-5"}, headers=staff)
    assert r.status_code == 200 and len(geocoder.area_calls) == 1  # hours: no lookup
    r = db_client.patch(f"{API}/{entry}", json={"zip_code": "20164"}, headers=staff)
    assert r.status_code == 200 and geocoder.area_calls[-1][0] == "20164"
    with get_sessionmaker()() as db:
        business = db.get(Business, uuid.UUID(entry))
        assert business is not None and point_lat_lng(business.location) == (39.006, -77.429)

    # Geocoder down: the save works and the backfill job is queued instead.
    geocoder.unavailable = True
    r = db_client.patch(f"{API}/{entry}", json={"zip_code": "20166"}, headers=staff)
    assert r.status_code == 200, r.text
    with get_sessionmaker()() as db:
        business = db.get(Business, uuid.UUID(entry))
        assert business is not None and business.location is None
        kinds = db.scalars(select(Job.kind)).all()
        assert BACKFILL_KIND in kinds


# ---------------------------------------------------------------- backfill job


def _business(db, name: str, **values: object) -> Business:  # type: ignore[no-untyped-def]
    fields: dict[str, object] = {
        "kind": EntryKind.BUSINESS,
        "status": DirectoryStatus.ACTIVE,
        "phone": "703-555-0110",
        "languages": [],
        **values,
    }
    business = Business(name=name, **fields)
    db.add(business)
    return business


def test_backfill_groups_by_zip(db_client: TestClient) -> None:
    geocoder = FakeGeocoder(
        areas={"20147": (39.04, -77.48), "20148": (38.99, -77.53), "leesburg": (39.11, -77.56)}
    )
    geocoder.unknown.add("99999")
    pauses: list[float] = []
    with get_sessionmaker()() as db:
        a = _business(db, "A", zip_code="20147", city="Ashburn")
        b = _business(db, "B", zip_code="20147", city="ashburn ")
        c = _business(db, "C", zip_code="20148", city="Brambleton")
        d = _business(db, "D", city="Leesburg")
        e = _business(db, "E", city=" leesburg")
        lost = _business(db, "Lost", zip_code="99999")
        osm = _business(
            db, "OSM", zip_code="20147", location=WKTElement("POINT(-77.1 39.1)", srid=4326)
        )
        gone = _business(db, "Gone", zip_code="20152", status=DirectoryStatus.REMOVED)
        nowhere = _business(db, "Nowhere")
        db.commit()
        ids = {x.name: x.id for x in (a, b, c, d, e, lost, osm, gone, nowhere)}

        assert backfill_businesses(db, geocoder, pause=pauses.append) == 4

    # One lookup per ZIP (or town without a ZIP), a second and a bit apart.
    calls = sorted(geocoder.area_calls, key=lambda c: (c[0] or "~", c[1] or ""))
    assert [(z, country) for z, _city, country in calls] == [
        ("20147", "US"),
        ("20148", "US"),
        ("99999", "US"),
        (None, "US"),
    ]
    assert calls[0][1] in ("Ashburn", "ashburn")  # a town from the group, to narrow the ZIP
    assert calls[1][1] == "Brambleton" and calls[2][1] is None
    assert calls[3][1] == "leesburg"  # towns without a ZIP are grouped ignoring case
    assert pauses == [LOOKUP_PAUSE_S] * 3

    with get_sessionmaker()() as db:
        got = {name: db.get(Business, i) for name, i in ids.items()}
        assert point_lat_lng(got["A"].location) == (39.04, -77.48)
        assert point_lat_lng(got["B"].location) == (39.04, -77.48)
        assert point_lat_lng(got["C"].location) == (38.99, -77.53)
        assert point_lat_lng(got["D"].location) == (39.11, -77.56)
        assert point_lat_lng(got["E"].location) == (39.11, -77.56)
        assert point_lat_lng(got["OSM"].location) == (39.1, -77.1)  # left alone
        assert got["Lost"].location is None and got["Lost"].location_checked_at is not None
        assert got["Gone"].location is None and got["Gone"].location_checked_at is None
        assert got["Nowhere"].location_checked_at is None
        assert db.scalars(select(Job).where(Job.kind == BACKFILL_KIND)).first() is None

    # Nothing left to do: no lookups (ZIPs that can't be found aren't retried).
    geocoder.area_calls.clear()
    with get_sessionmaker()() as db:
        assert backfill_businesses(db, geocoder, pause=pauses.append) == 0
    assert geocoder.area_calls == []


def test_backfill_continues_in_a_new_job(db_client: TestClient) -> None:
    geocoder = FakeGeocoder()
    with get_sessionmaker()() as db:
        for i, zip_code in enumerate(("20147", "20148", "20152")):
            _business(db, f"Shop {i}", zip_code=zip_code)
        db.commit()
        assert backfill_businesses(db, geocoder, max_lookups=2, pause=lambda _s: None) == 2
        assert db.scalars(select(Job.kind)).all() == [BACKFILL_KIND]  # more to do
        assert backfill_businesses(db, geocoder, max_lookups=2, pause=lambda _s: None) == 1
    assert len(geocoder.area_calls) == 3


# ---------------------------------------------------------------- listings

LISTINGS = "/api/v1/listings"


def test_listings_without_a_map_pick_show_up_near_you(db_client: TestClient) -> None:
    """A listing with only a ZIP (as AI drafts get from the profile) still shows "near you"."""
    aldie, richmond = (38.9757, -77.6411), (37.5407, -77.4360)
    _use_geocoder(
        db_client,
        FakeGeocoder(areas={"20105": aldie, "23220": richmond}, unknown={"20166"}),
    )
    _, h = _user(db_client)

    def post(title: str, zip_code: str) -> dict:
        body = {"listing_type": "sell", "title_en": title, "price_cents": 4000}
        body["zip_code"] = zip_code
        r = db_client.post(LISTINGS, json=body, headers=h)
        assert r.status_code == 201, r.text
        return r.json()

    crib = post("Aldie crib", "20105")
    assert crib["location"] == {"lat": 38.98, "lng": -77.64}  # its ZIP's centre, ~1 km
    far = post("Richmond stroller", "23220")
    unplaced = post("Sterling high chair", "20166")  # the ZIP can't be found
    assert unplaced["location"] is None

    near = {"lat": ASHBURN[0], "lng": ASHBURN[1], "radius_km": 40, "sort": "nearest"}

    def titles(**extra) -> list[str]:
        r = db_client.get(LISTINGS, params={**near, **extra})
        assert r.status_code == 200, r.text
        return [i["title_en"] for i in r.json()["items"]]

    assert titles() == ["Aldie crib"]
    # Listings with no point still show to people in their own ZIP, after the mapped ones.
    assert titles(zip="20166") == ["Aldie crib", "Sterling high chair"]
    assert titles(zip="SW1A 1AA") == ["Aldie crib"]  # any postcode is accepted

    # Moving a listing to another ZIP moves its point.
    r = db_client.patch(f"{LISTINGS}/{far['id']}", json={"zip_code": "20105"}, headers=h)
    assert r.json()["location"] == {"lat": 38.98, "lng": -77.64}
    assert sorted(titles()) == ["Aldie crib", "Richmond stroller"]
