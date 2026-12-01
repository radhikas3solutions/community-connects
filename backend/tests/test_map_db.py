"""Map pins: listings and shops inside the visible map box."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_geocoder, get_storage
from app.models.enums import UserRole
from app.services.geocode import FakeGeocoder
from app.services.storage import InMemoryStorage
from tests.images import make_photo
from tests.test_vendors_db import V, _approve, _create_shop, _user

pytestmark = pytest.mark.db

PINS = "/api/v1/map/pins"
ASHBURN = {"lat": 39.0438, "lng": -77.4874}
NOVA = {"west": -78.0, "south": 38.5, "east": -77.0, "north": 39.5}  # Northern Virginia
HYDERABAD = {"west": 78.0, "south": 17.0, "east": 79.0, "north": 18.0}


@pytest.fixture
def storage() -> InMemoryStorage:
    return InMemoryStorage()


@pytest.fixture
def client(db_client: TestClient, storage: InMemoryStorage) -> Iterator[TestClient]:
    overrides = db_client.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_storage] = lambda: storage
    yield db_client
    overrides.clear()


def _geocode_at(client: TestClient, lat: float, lng: float) -> None:
    fake = FakeGeocoder((lat, lng))
    client.app.dependency_overrides[get_geocoder] = lambda: fake  # type: ignore[attr-defined]


def _listing(client: TestClient, headers: dict, location: dict, **body) -> dict:
    body = {"listing_type": "sell", "title_en": "Teak dining table", "price_cents": 25000, **body}
    r = client.post("/api/v1/listings", json={**body, "location": location}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_pins_inside_the_box(client: TestClient) -> None:
    owner, staff = _user(client), _user(client, UserRole.MODERATOR)
    _geocode_at(client, **ASHBURN)
    shop = _create_shop(client, owner)
    _approve(client, staff, shop["id"])
    _create_shop(client, owner, name="Pending Silks")  # not approved: no pin
    listing = _listing(client, owner, ASHBURN, country="US")
    photo = [("photos", ("p.jpg", make_photo(), "image/jpeg"))]
    r = client.post(f"/api/v1/listings/{listing['id']}/images", files=photo, headers=owner)
    assert r.status_code == 201, r.text
    logo = {"photo": ("logo.png", make_photo(fmt="PNG"), "image/png")}
    assert client.post(f"{V}/{shop['id']}/logo", files=logo, headers=owner).status_code == 200

    pins = client.get(PINS, params=NOVA).json()
    assert pins["truncated"] is False
    [lp] = pins["listings"]
    assert lp["id"] == listing["id"] and lp["title_en"] == "Teak dining table"
    assert (lp["lat"], lp["lng"]) == (39.04, -77.49)  # stored rounded
    assert lp["currency"] == "USD" and lp["listing_type"] == "sell" and lp["price_cents"] == 25000
    assert lp["image_url"].startswith("https://storage.test/")
    [vp] = pins["vendors"]
    assert vp["slug"] == shop["slug"] and vp["name"] == "Lakshmi Silks"
    assert vp["country"] == "US" and vp["category_slug"] == "shop-clothing"
    assert (vp["lat"], vp["lng"]) == (39.0438, -77.4874)
    assert vp["logo_url"].startswith("https://storage.test/")

    elsewhere = client.get(PINS, params=HYDERABAD).json()
    assert elsewhere == {"listings": [], "vendors": [], "truncated": False}

    # Filters: text, category (applies to its own kind), kinds.
    assert client.get(PINS, params={**NOVA, "q": "teak"}).json()["vendors"] == []
    found = client.get(PINS, params={**NOVA, "q": "lakshmi"}).json()
    assert found["listings"] == [] and len(found["vendors"]) == 1
    by_shop_category = client.get(PINS, params={**NOVA, "category": "shop-clothing"}).json()
    assert by_shop_category["listings"] == [] and len(by_shop_category["vendors"]) == 1
    only = client.get(PINS, params={**NOVA, "kinds": "listings"}).json()
    assert len(only["listings"]) == 1 and only["vendors"] == []
    assert client.get(PINS, params={**NOVA, "kinds": "events"}).status_code == 422
    assert client.get(PINS, params={"west": -78, "south": 38}).status_code == 422
    assert client.get(PINS, params={**NOVA, "south": 40}).status_code == 422


def test_hidden_address_pins_are_fuzzed(client: TestClient) -> None:
    owner, staff = _user(client), _user(client, UserRole.MODERATOR)
    _geocode_at(client, 39.04384, -77.48736)
    shop = _create_shop(client, owner, show_exact_address=False)
    _approve(client, staff, shop["id"])
    [vp] = client.get(PINS, params=NOVA).json()["vendors"]
    assert (vp["lat"], vp["lng"]) == (39.04, -77.49)
    # The box test uses the rounded point too: a box around the exact spot that excludes the
    # rounded one finds nothing.
    tight = {"west": -77.4875, "south": 39.0437, "east": -77.4872, "north": 39.0440}
    assert client.get(PINS, params=tight).json()["vendors"] == []


def test_box_across_the_antimeridian(client: TestClient) -> None:
    owner = _user(client)
    fiji = _listing(client, owner, {"lat": -17.71, "lng": 178.07}, title_en="Suva bicycle")
    samoa = _listing(client, owner, {"lat": -13.83, "lng": -171.76}, title_en="Apia kayak")
    _listing(client, owner, ASHBURN)
    box = {"west": 170.0, "south": -25.0, "east": -165.0, "north": -5.0}
    ids = {p["id"] for p in client.get(PINS, params=box).json()["listings"]}
    assert ids == {fiji["id"], samoa["id"]}
