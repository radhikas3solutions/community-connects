"""AI Listing Studio for shops: photos -> a draft shop item with details and suggested options."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.deps import get_drafter, get_storage
from app.db.session import get_sessionmaker
from app.models import AIUsage, VendorMember
from app.models.enums import VendorRole
from app.services.ai_listing import AttributeValue, ListingDraft, ProductOption
from app.services.storage import InMemoryStorage
from tests.images import make_photo
from tests.test_ai_db import FakeDrafter
from tests.test_variants_db import _shop_with_item, _user

pytestmark = pytest.mark.db

URL = "/api/v1/ai/draft-product"

DRAFT = ListingDraft(
    problem="none",
    title_en="Hand-block printed cotton kurta",
    description_en="Soft cotton kurta with hand-block prints, made in Jaipur.",
    title_te="చేతి బ్లాక్ ప్రింట్ కాటన్ కుర్తా",
    description_te="జైపూర్‌లో చేసిన మెత్తని కాటన్ కుర్తా.",
    category_slug="shop-clothing",
    condition="new",
    price_low_usd=None,
    price_high_usd=None,
    suggested_price_usd=45,
    confidence=0.8,
    attributes=[
        AttributeValue(key="material", value="Cotton"),
        AttributeValue(key="isbn", value="123"),  # not a clothing field: dropped
    ],
    options=[
        ProductOption(key="size", values=["S", "m", "L", "not-a-size"]),
        ProductOption(key="color", values=["Indigo", "Rust"]),
        ProductOption(key="weight", values=["1", "2"]),  # can't vary by this: dropped
        ProductOption(key="option", values=["Single"]),  # one value only: dropped
    ],
)


@pytest.fixture
def storage() -> InMemoryStorage:
    return InMemoryStorage()


@pytest.fixture
def drafter() -> FakeDrafter:
    return FakeDrafter(DRAFT)


@pytest.fixture
def client(
    db_client: TestClient, storage: InMemoryStorage, drafter: FakeDrafter
) -> Iterator[TestClient]:
    overrides = db_client.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_storage] = lambda: storage
    overrides[get_drafter] = lambda: drafter
    yield db_client
    overrides.clear()


def _photos(n: int = 2) -> list[tuple[str, tuple[str, bytes, str]]]:
    return [("photos", (f"p{i}.jpg", make_photo(), "image/jpeg")) for i in range(n)]


def _draft(client: TestClient, headers: dict, vendor_id: str, **data):
    return client.post(URL, files=_photos(), data={"vendor_id": vendor_id, **data}, headers=headers)


def test_draft_creates_private_shop_item(
    client: TestClient, storage: InMemoryStorage, drafter: FakeDrafter
) -> None:
    owner, shop, _ = _shop_with_item(client)
    r = _draft(client, owner, shop["id"], note="$45 each. Sizes S M L")
    assert r.status_code == 201, r.text
    body = r.json()
    item = body["product"]

    assert item["status"] == "draft" and item["kind"] == "product"
    assert item["title_en"] == DRAFT.title_en and item["title_te"] == DRAFT.title_te
    assert item["price_cents"] == 4500
    assert item["attributes"] == {"material": "cotton"}
    assert len(item["images"]) == 2
    assert all(p.startswith(f"vendors/{shop['id']}/{item['id']}/") for p in storage.objects)
    assert body["suggested_options"] == {"size": ["s", "m", "l"], "color": ["Indigo", "Rust"]}
    assert item["variants"] == []  # suggestions only; the owner adds them

    # Claude was asked for a shop item, with shop categories only.
    req = drafter.requests[0]
    assert req.for_shop and req.seller_note.endswith("Sizes S M L")
    slugs = {c.slug for c in req.categories}
    assert "shop-clothing" in slugs and "ethnic-wear" not in slugs

    # Drafts stay private.
    assert client.get(f"/api/v1/products/{item['id']}").status_code == 404
    with get_sessionmaker()() as s:
        usage = s.scalars(select(AIUsage).where(AIUsage.feature == "draft_product")).all()
    assert [u.outcome for u in usage][-1] == "ok"


def test_no_price_unless_stated(client: TestClient, drafter: FakeDrafter) -> None:
    drafter.draft_value = DRAFT.model_copy(
        update={"suggested_price_usd": None, "price_low_usd": 30, "price_high_usd": 60}
    )
    owner, shop, _ = _shop_with_item(client)
    r = _draft(client, owner, shop["id"])
    assert r.status_code == 201, r.text
    assert r.json()["product"]["price_cents"] is None


def test_other_people_cannot_draft_into_a_shop(
    client: TestClient, storage: InMemoryStorage, drafter: FakeDrafter
) -> None:
    _, shop, _ = _shop_with_item(client)
    _, stranger = _user(client)
    assert _draft(client, stranger, shop["id"]).status_code == 403
    assert _draft(client, stranger, str(uuid.uuid4())).status_code == 404
    assert drafter.requests == [] and storage.objects == {}


def test_staff_without_products_permission_cannot_draft(
    client: TestClient, drafter: FakeDrafter
) -> None:
    _, shop, _ = _shop_with_item(client)
    uid, member = _user(client)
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
    assert _draft(client, member, shop["id"]).status_code == 403
    assert drafter.requests == []


def test_flagged_photos_create_nothing(
    client: TestClient, storage: InMemoryStorage, drafter: FakeDrafter
) -> None:
    drafter.draft_value = DRAFT.model_copy(update={"problem": "prohibited"})
    owner, shop, _ = _shop_with_item(client)
    r = _draft(client, owner, shop["id"])
    assert r.status_code == 422 and r.json()["detail"]["code"] == "prohibited"
    items = client.get(f"/api/v1/vendors/{shop['id']}/products", headers=owner).json()
    assert len(items) == 1 and storage.objects == {}


def test_requires_sign_in(client: TestClient) -> None:
    _, shop, _ = _shop_with_item(client)
    r = client.post(URL, files=_photos(), data={"vendor_id": shop["id"]})
    assert r.status_code == 401
