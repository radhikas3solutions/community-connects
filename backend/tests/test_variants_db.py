"""Product variants: generate combinations, save a list, SKUs, privacy of cost, permissions."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.db.session import get_sessionmaker
from app.models import Profile, VendorMember
from app.models.enums import UserRole, VendorRole
from tests.conftest import auth_header, make_token

pytestmark = pytest.mark.db

V = "/api/v1/vendors"
P = "/api/v1/products"


def _user(client: TestClient, role: UserRole = UserRole.USER) -> tuple[uuid.UUID, dict]:
    uid = uuid.uuid4()
    headers = auth_header(make_token(uid))
    assert client.get("/api/v1/me", headers=headers).status_code == 200
    if role != UserRole.USER:
        with get_sessionmaker()() as db:
            db.execute(update(Profile).where(Profile.id == uid).values(role=role))
            db.commit()
    return uid, headers


def _shop_with_item(client: TestClient) -> tuple[dict, dict, dict]:
    _, owner = _user(client)
    _, staff = _user(client, UserRole.MODERATOR)
    cats = {c["slug"]: c["id"] for c in client.get("/api/v1/categories?kind=shop").json()}
    body = {
        "name": "Lakshmi Silks",
        "category_id": cats["shop-clothing"],
        "whatsapp": "+1 703 555 0142",
        "address_line1": "44050 Ashburn Plaza",
        "city": "Ashburn",
        "country": "US",
    }
    shop = client.post(V, json=body, headers=owner).json()
    assert (
        client.post(
            f"{V}/{shop['id']}/review", json={"action": "approve"}, headers=staff
        ).status_code
        == 200
    )
    item = client.post(
        f"{V}/{shop['id']}/products",
        json={"title_en": "Cotton kurta", "price_cents": 3500, "status": "active"},
        headers=owner,
    ).json()
    return owner, shop, item


def test_generate_and_edit_variants(db_client: TestClient) -> None:
    client = db_client
    owner, shop, item = _shop_with_item(client)

    r = client.post(
        f"{P}/{item['id']}/variants/generate",
        json={"values": {"size": ["m", "L"], "color": ["Red", "Blue"]}, "stock_qty": 2},
        headers=owner,
    )
    assert r.status_code == 200, r.text
    variants = r.json()["variants"]
    assert [v["label"] for v in variants] == ["M / Red", "M / Blue", "L / Red", "L / Blue"]
    assert all(v["stock_qty"] == 2 and v["price_cents"] is None for v in variants)

    # Generating again adds only what's new.
    r = client.post(
        f"{P}/{item['id']}/variants/generate",
        json={"values": {"size": ["m", "xl"], "color": ["Red"]}},
        headers=owner,
    )
    assert [v["label"] for v in r.json()["variants"]][-1] == "XL / Red"
    assert len(r.json()["variants"]) == 5

    # Save a new list: keep two (one re-priced, one hidden with a cost), drop the rest, add one.
    first, second = variants[0], variants[1]
    body = {
        "variants": [
            {**first, "price_cents": 3900, "sku": "KUR-M-RED", "cost_cents": 1500},
            {**second, "is_active": False, "sku": "KUR-M-BLU"},
            {"options": {"option": "Gift box"}, "price_cents": 4500, "stock_qty": 1},
        ]
    }
    r = client.put(f"{P}/{item['id']}/variants", json=body, headers=owner)
    assert r.status_code == 200, r.text
    saved = r.json()["variants"]
    assert [v["label"] for v in saved] == ["M / Red", "M / Blue", "Gift box"]
    assert saved[0]["id"] == first["id"] and saved[0]["cost_cents"] == 1500

    # Shoppers see active options only, without cost or barcode.
    public = client.get(f"{P}/{item['id']}").json()["variants"]
    assert [v["label"] for v in public] == ["M / Red", "Gift box"]
    assert public[0]["cost_cents"] is None and public[0]["price_cents"] == 3900


def test_variant_rules(db_client: TestClient) -> None:
    client = db_client
    owner, shop, item = _shop_with_item(client)
    other = client.post(
        f"{V}/{shop['id']}/products",
        json={"title_en": "Silk saree", "price_cents": 9000, "status": "active"},
        headers=owner,
    ).json()
    put = lambda pid, variants: client.put(  # noqa: E731
        f"{P}/{pid}/variants", json={"variants": variants}, headers=owner
    )
    assert (
        put(item["id"], [{"options": {"weight": "5"}}]).status_code == 422
    )  # not a clothing field
    assert put(item["id"], [{"options": {}}]).status_code == 422
    twice = [{"options": {"size": "m"}}, {"options": {"size": "M"}}]
    assert put(item["id"], twice).status_code == 422
    same_sku = [{"options": {"size": "m"}, "sku": "A1"}, {"options": {"size": "l"}, "sku": "A1"}]
    assert put(item["id"], same_sku).status_code == 422
    assert put(item["id"], [{"options": {"size": "m"}, "sku": "A1"}]).status_code == 200
    assert put(other["id"], [{"options": {"size": "s"}, "sku": "A1"}]).status_code == 409

    # Strangers and staff without the products permission can't change options.
    _, stranger = _user(client)
    r = client.put(f"{P}/{item['id']}/variants", json={"variants": []}, headers=stranger)
    assert r.status_code == 403
    helper_id, helper = _user(client)
    with get_sessionmaker()() as db:
        db.add(
            VendorMember(
                vendor_id=uuid.UUID(shop["id"]),
                profile_id=helper_id,
                role=VendorRole.STAFF,
                permissions=["inquiries"],
            )
        )
        db.commit()
    r = client.put(f"{P}/{item['id']}/variants", json={"variants": []}, headers=helper)
    assert r.status_code == 403
