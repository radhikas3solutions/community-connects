"""Listing quality score: parts, tips and access."""

import io
import uuid

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_storage
from app.services.storage import InMemoryStorage
from tests.conftest import auth_header, make_token
from tests.images import make_photo

pytestmark = pytest.mark.db

L = "/api/v1/listings"


def _user(client: TestClient) -> dict:
    headers = auth_header(make_token(uuid.uuid4()))
    assert client.get("/api/v1/me", headers=headers).status_code == 200
    return headers


def test_score_grows_as_the_listing_is_completed(db_client: TestClient) -> None:
    storage = InMemoryStorage()
    db_client.app.dependency_overrides[get_storage] = lambda: storage  # type: ignore[attr-defined]
    h, other = _user(db_client), _user(db_client)
    cats = {c["slug"]: c for c in db_client.get("/api/v1/categories?kind=marketplace").json()}

    bare = db_client.post(
        L, json={"listing_type": "sell", "title_en": "Book", "price_cents": None}, headers=h
    )
    assert bare.status_code == 422  # items for sale need a price
    bare = db_client.post(
        L, json={"listing_type": "sell", "title_en": "Book", "price_cents": 500}, headers=h
    ).json()
    q = db_client.get(f"{L}/{bare['id']}/quality", headers=h).json()
    parts = {p["key"]: p for p in q["parts"]}
    assert sum(p["max"] for p in q["parts"]) == 100
    assert parts["title"]["tips"] == ["title_short"]
    assert parts["description"]["tips"] == ["description_missing"]
    assert parts["photos"]["points"] == 0 and parts["photos"]["tips"] == ["photos_more"]
    assert parts["details"]["tips"] == ["category_missing"]
    assert parts["pickup"]["tips"] == ["pickup_missing"]
    assert parts["price"]["points"] == 10
    low = q["score"]

    body = {
        "title_en": "Princeton Review SAT Prep 2025 with practice tests",
        "title_te": "SAT తయారీ పుస్తకం",
        "description_en": "Barely used SAT prep book with six full practice tests and an "
        "online access code that was never redeemed. No highlighting, clean pages throughout.",
        "category_id": cats["books-education"]["id"],
        "attributes": {"author": "The Princeton Review", "level": "test_prep"},
        "city": "Aldie",
    }
    assert db_client.patch(f"{L}/{bare['id']}", json=body, headers=h).status_code == 200
    photos = [("photos", (f"p{i}.jpg", io.BytesIO(make_photo()), "image/jpeg")) for i in range(3)]
    r = db_client.post(f"{L}/{bare['id']}/images", files=photos, headers=h)
    assert r.status_code == 201, r.text
    q = db_client.get(f"{L}/{bare['id']}/quality", headers=h).json()
    parts = {p["key"]: p for p in q["parts"]}
    assert parts["details"]["missing"] == ["isbn", "edition"]
    assert parts["details"]["points"] == 8  # 2 of 4 fields
    assert parts["photos"]["points"] == 20
    assert parts["findability"]["points"] == 10
    assert q["score"] > low

    # Only the owner (or staff) sees it.
    assert db_client.get(f"{L}/{bare['id']}/quality", headers=other).status_code == 403
    db_client.app.dependency_overrides.pop(get_storage, None)  # type: ignore[attr-defined]
