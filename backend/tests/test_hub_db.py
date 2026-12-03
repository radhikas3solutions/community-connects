"""Business Hub overview: real counts, tips in priority order, permissions and isolation."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.db.session import get_sessionmaker
from app.models import Inquiry, Product, VendorMember
from app.models.enums import InquiryKind, ProductStatus, VendorRole
from tests.test_variants_db import _shop_with_item, _user

pytestmark = pytest.mark.db

V = "/api/v1/vendors"
P = "/api/v1/products"


def _hub(client: TestClient, shop: dict, headers: dict) -> dict:
    r = client.get(f"{V}/{shop['id']}/hub", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_overview_counts_and_tips(db_client: TestClient) -> None:
    client = db_client
    owner, shop, item = _shop_with_item(client)  # one live item: no photo, no Telugu title

    # A draft, an out-of-stock item and a low-stock item via options.
    client.post(f"{V}/{shop['id']}/products", json={"title_en": "Draft dupatta"}, headers=owner)
    gone = client.post(
        f"{V}/{shop['id']}/products",
        json={"title_en": "Silk saree", "price_cents": 9000, "stock_qty": 0, "status": "active"},
        headers=owner,
    ).json()
    client.post(
        f"{P}/{item['id']}/variants/generate",
        json={"values": {"size": ["m", "l"]}, "stock_qty": 2},
        headers=owner,
    )

    # Two new inquiries, one waiting more than a day.
    buyer, _ = _user(client)
    with get_sessionmaker()() as s:
        for age in (timedelta(hours=1), timedelta(hours=30)):
            s.add(
                Inquiry(
                    vendor_id=uuid.UUID(shop["id"]),
                    buyer_id=buyer,
                    kind=InquiryKind.QUESTION,
                    message="Do you have this in blue?",
                    contact_name="Sita",
                    created_at=datetime.now(UTC) - age,
                )
            )
        s.commit()

    data = _hub(client, shop, owner)
    cat = data["catalogue"]
    assert (cat["live"], cat["drafts"], cat["out_of_stock"], cat["low_stock"]) == (2, 1, 1, 1)
    assert (cat["no_photo"], cat["no_telugu"], cat["no_price"]) == (2, 2, 0)
    assert data["messages"] == {"new_inquiries": 2, "waiting_over_a_day": 1, "unread_chats": 0}
    assert "logo" in data["storefront_missing"]
    assert data["not_tracked"] == ["sales", "rental_income", "profit"]

    codes = [t["code"] for t in data["tips"]]
    assert codes[0] == "slow_replies"  # customers waiting come first
    assert codes.index("out_of_stock") < codes.index("no_telugu") < codes.index("storefront")
    out = next(t for t in data["tips"] if t["code"] == "out_of_stock")
    assert out["product_id"] == gone["id"]


def test_new_shop_gets_first_item_tip(db_client: TestClient) -> None:
    owner, shop, item = _shop_with_item(db_client)
    with get_sessionmaker()() as s:
        s.execute(
            update(Product)
            .where(Product.id == uuid.UUID(item["id"]))
            .values(status=ProductStatus.REMOVED)
        )
        s.commit()
    codes = [t["code"] for t in _hub(db_client, shop, owner)["tips"]]
    assert codes[0] == "first_item"


def test_staff_see_only_their_sections(db_client: TestClient) -> None:
    client = db_client
    _, shop, _ = _shop_with_item(client)
    uid, staff = _user(client)
    with get_sessionmaker()() as s:
        s.add(
            VendorMember(
                vendor_id=uuid.UUID(shop["id"]),
                profile_id=uid,
                role=VendorRole.STAFF,
                permissions=["inquiries"],
            )
        )
        s.commit()
    data = _hub(client, shop, staff)
    assert data["messages"] is not None
    assert data["catalogue"] is None and data["storefront_missing"] is None
    assert all(t["code"] not in {"no_photo", "storefront"} for t in data["tips"])


def test_other_people_cannot_see_a_shops_hub(db_client: TestClient) -> None:
    client = db_client
    _, shop, _ = _shop_with_item(client)
    _, stranger = _user(client)
    other_owner, _, _ = _shop_with_item(client)
    assert client.get(f"{V}/{shop['id']}/hub", headers=stranger).status_code == 403
    assert client.get(f"{V}/{shop['id']}/hub", headers=other_owner).status_code == 403
    assert client.get(f"{V}/{shop['id']}/hub").status_code == 401
    assert client.get(f"{V}/{uuid.uuid4()}/hub", headers=stranger).status_code == 404
