"""Category details: definitions (with the parent's), cleaning, and re-checking on edits."""

import uuid

import pytest
from fastapi.testclient import TestClient

from tests.conftest import auth_header, make_token

pytestmark = pytest.mark.db

L = "/api/v1/listings"


def _user(client: TestClient) -> dict:
    headers = auth_header(make_token(uuid.uuid4()))
    assert client.get("/api/v1/me", headers=headers).status_code == 200
    return headers


def _cats(client: TestClient) -> dict[str, dict]:
    return {c["slug"]: c for c in client.get("/api/v1/categories?kind=marketplace").json()}


def test_categories_list_their_fields(db_client: TestClient) -> None:
    cats = _cats(db_client)
    books = {a["key"]: a for a in cats["books-education"]["attributes"]}
    assert set(books) == {"author", "isbn", "edition", "level"}
    assert books["level"]["kind"] == "select"
    assert {"value": "test_prep", "label_en": "Test prep (SAT, ACT…)"}.items() <= next(
        o for o in books["level"]["options"] if o["value"] == "test_prep"
    ).items()
    assert all(a["label_te"] for a in books.values())
    # Subcategories list only their own fields; the parent's come with the parent.
    assert [a["key"] for a in cats["sarees"]["attributes"]] == ["work", "blouse_included"]
    assert cats["electronics"]["attributes"][0]["key"] == "brand"


def test_listing_attributes_are_cleaned_and_inherit_the_parent(db_client: TestClient) -> None:
    h = _user(db_client)
    cats = _cats(db_client)
    body = {
        "listing_type": "sell",
        "title_en": "Kanchipuram silk saree",
        "price_cents": 15000,
        "category_id": cats["sarees"]["id"],
        "attributes": {
            "material": "Silk",  # parent's select field, by label
            "blouse_included": "yes",
            "work": "  zari   border ",
            "size": "m",  # not a saree field
            "colour": "red",  # unknown key
        },
    }
    r = db_client.post(L, json=body, headers=h)
    assert r.status_code == 201, r.text
    saree = r.json()
    assert saree["attributes"] == {
        "material": "silk",
        "blouse_included": True,
        "work": "zari border",
    }

    # Bad values are dropped, numbers become numbers.
    r = db_client.post(
        L,
        json={
            "listing_type": "sell",
            "title_en": "Honda Civic 2016",
            "price_cents": 900000,
            "category_id": cats["vehicles"]["id"],
            "attributes": {"make": "Honda", "year": "2016", "mileage": "84,000", "model": ""},
        },
        headers=h,
    )
    assert r.json()["attributes"] == {"make": "Honda", "year": 2016, "mileage": 84000}

    # Moving to another category keeps only what fits there.
    r = db_client.patch(
        f"{L}/{saree['id']}", json={"category_id": cats["womens-clothing"]["id"]}, headers=h
    )
    assert r.json()["attributes"] == {"material": "silk"}
    r = db_client.patch(f"{L}/{saree['id']}", json={"attributes": {"size": "XL"}}, headers=h)
    assert r.json()["attributes"] == {"size": "xl"}
