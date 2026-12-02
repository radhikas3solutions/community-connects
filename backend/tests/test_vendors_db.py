"""Vendor marketplace: storefront sign-up -> review -> public shop, products, photos, inquiries."""

import uuid
from collections.abc import Iterator
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.api.deps import get_geocoder, get_mailer, get_storage
from app.db.session import get_sessionmaker
from app.models import Category, Profile, Vendor
from app.models.enums import UserRole
from app.services.geocode import FakeGeocoder
from app.services.mailer import FakeMailer
from app.services.storage import InMemoryStorage
from tests.conftest import auth_header, make_token
from tests.images import make_photo

pytestmark = pytest.mark.db

V = "/api/v1/vendors"
P = "/api/v1/products"


@pytest.fixture
def storage() -> InMemoryStorage:
    return InMemoryStorage()


@pytest.fixture
def client(db_client: TestClient, storage: InMemoryStorage) -> Iterator[TestClient]:
    overrides = db_client.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_storage] = lambda: storage
    yield db_client
    overrides.clear()


def _user(client: TestClient, role: UserRole = UserRole.USER, **meta) -> dict:
    uid = uuid.uuid4()
    headers = auth_header(make_token(uid, user_metadata=meta))
    assert client.get("/api/v1/me", headers=headers).status_code == 200
    if role != UserRole.USER:
        with get_sessionmaker()() as db:
            db.execute(update(Profile).where(Profile.id == uid).values(role=role))
            db.commit()
    return headers


def _category_id(slug: str) -> int:
    with get_sessionmaker()() as db:
        return db.scalars(select(Category.id).where(Category.slug == slug)).one()


def _shop(**overrides) -> dict:
    return {
        "name": "Lakshmi Silks",
        "name_te": "లక్ష్మి సిల్క్స్",
        "category_id": _category_id("shop-clothing"),
        "tagline": "Handloom sarees from Pochampally",
        "whatsapp": "+1 703 555 0142",
        "address_line1": "44050 Ashburn Plaza",
        "city": "Ashburn",
        "country": "US",
        "instagram": "@lakshmi_silks",
        **overrides,
    }


def _create_shop(client: TestClient, headers: dict, **overrides) -> dict:
    r = client.post(V, json=_shop(**overrides), headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def _approve(client: TestClient, staff: dict, vendor_id: str) -> None:
    r = client.post(f"{V}/{vendor_id}/review", json={"action": "approve"}, headers=staff)
    assert r.status_code == 200, r.text


def _product(client: TestClient, headers: dict, vendor_id: str, **body) -> dict:
    body.setdefault("title_en", "Pochampally ikat silk saree")
    body.setdefault("price_cents", 18900)
    body.setdefault("status", "active")
    r = client.post(f"{V}/{vendor_id}/products", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_shop_categories_seeded(client: TestClient) -> None:
    cats = client.get("/api/v1/categories", params={"kind": "shop"}).json()
    slugs = {c["slug"] for c in cats}
    expected = {"shop-clothing", "shop-jewelry", "shop-books", "shop-caterers", "shop-event-decor"}
    assert expected <= slugs
    assert all(c["name_te"] for c in cats)


def test_signup_review_and_public_storefront(client: TestClient) -> None:
    owner, staff, stranger = _user(client), _user(client, UserRole.MODERATOR), _user(client)
    shop = _create_shop(client, owner)
    assert shop["status"] == "pending_review"
    assert shop["slug"] == "lakshmi-silks"
    assert shop["instagram"] == "lakshmi_silks"
    assert shop["my_role"] == "owner" and shop["can_edit"]

    # Pending shops are hidden from everyone but members and staff.
    assert client.get(f"{V}/lakshmi-silks").status_code == 404
    assert client.get(f"{V}/lakshmi-silks", headers=stranger).status_code == 404
    assert client.get(f"{V}/lakshmi-silks", headers=owner).status_code == 200
    queue = client.get(f"{V}/review-queue", headers=staff).json()
    assert [v["id"] for v in queue] == [shop["id"]]
    assert client.get(f"{V}/review-queue", headers=owner).status_code == 403

    # Products added while pending don't show up publicly yet.
    item = _product(client, owner, shop["id"])
    assert client.get(P).json()["total"] == 0
    assert client.get(f"{P}/{item['id']}").status_code == 404

    _approve(client, staff, shop["id"])
    public = client.get(f"{V}/lakshmi-silks").json()
    assert public["status"] == "active" and public["product_count"] == 1
    assert public["can_edit"] is False and public["review_note"] is None
    assert public["new_inquiries"] is None  # members only
    found = client.get(P, params={"category": "shop-clothing"}).json()
    assert [p["id"] for p in found["items"]] == [item["id"]]
    assert found["items"][0]["vendor"]["slug"] == "lakshmi-silks"
    assert client.get(V, params={"q": "lakshmi"}).json()["total"] == 1


def test_slug_rules(client: TestClient) -> None:
    owner = _user(client)
    first = _create_shop(client, owner)
    second = _create_shop(client, owner)  # same name: numbered address
    assert second["slug"] == f"{first['slug']}-2"
    r = client.post(V, json=_shop(slug="lakshmi-silks"), headers=owner)
    assert r.status_code == 409
    assert client.post(V, json=_shop(slug="admin"), headers=owner).status_code == 422
    r = client.patch(f"{V}/{second['id']}", json={"slug": "lakshmi-sarees"}, headers=owner)
    assert r.status_code == 200 and r.json()["slug"] == "lakshmi-sarees"
    # Three shops per account.
    _create_shop(client, owner, name="Third")
    assert client.post(V, json=_shop(name="Fourth"), headers=owner).status_code == 429


def test_needs_contact_and_shop_category(client: TestClient) -> None:
    owner = _user(client)
    r = client.post(V, json=_shop(whatsapp=None, instagram=None), headers=owner)
    assert r.status_code == 422
    # No website, phone or email: Instagram alone is enough for a small shop.
    r = client.post(V, json=_shop(name="Insta Only", whatsapp=None), headers=owner)
    assert r.status_code == 201, r.text
    r = client.post(V, json=_shop(category_id=_category_id("restaurants")), headers=owner)
    assert r.status_code == 422  # a directory category, not a shop category
    shop = _create_shop(client, owner)
    r = client.patch(f"{V}/{shop['id']}", json={"whatsapp": None, "instagram": None}, headers=owner)
    assert r.status_code == 422


def test_only_members_edit(client: TestClient) -> None:
    owner, other, staff = _user(client), _user(client), _user(client, UserRole.ADMIN)
    shop = _create_shop(client, owner)
    assert client.patch(f"{V}/{shop['id']}", json={"city": "X"}, headers=other).status_code == 403
    assert client.get(f"{V}/{shop['id']}/products", headers=other).status_code == 403
    item = _product(client, owner, shop["id"])
    r = client.patch(f"{P}/{item['id']}", json={"price_cents": 1}, headers=other)
    assert r.status_code == 403
    r = client.patch(f"{V}/{shop['id']}", json={"city": "Sterling"}, headers=staff)
    assert r.status_code == 200 and r.json()["city"] == "Sterling"


def test_rejected_shop_resubmits_on_edit(client: TestClient) -> None:
    owner, staff = _user(client), _user(client, UserRole.MODERATOR)
    shop = _create_shop(client, owner)
    r = client.post(
        f"{V}/{shop['id']}/review", json={"action": "reject", "note": "Add photos"}, headers=staff
    )
    assert r.json()["status"] == "rejected"
    mine = client.get(f"{V}/mine", headers=owner).json()
    assert mine[0]["review_note"] == "Add photos"
    r = client.patch(f"{V}/{shop['id']}", json={"tagline": "Now with photos"}, headers=owner)
    assert r.json()["status"] == "pending_review"


def test_suspended_shop_is_locked(client: TestClient) -> None:
    owner, staff = _user(client), _user(client, UserRole.MODERATOR)
    shop = _create_shop(client, owner)
    _approve(client, staff, shop["id"])
    item = _product(client, owner, shop["id"])
    client.post(f"{V}/{shop['id']}/review", json={"action": "suspend"}, headers=staff)
    assert client.get(f"{V}/{shop['slug']}").status_code == 404
    assert client.get(f"{P}/{item['id']}").status_code == 404
    assert client.patch(f"{V}/{shop['id']}", json={"city": "X"}, headers=owner).status_code == 403


def test_product_lifecycle_and_search(client: TestClient) -> None:
    owner, staff = _user(client), _user(client, UserRole.MODERATOR)
    shop = _create_shop(client, owner)
    _approve(client, staff, shop["id"])

    draft = _product(client, owner, shop["id"], status="draft", title_en="Kundan necklace set")
    assert draft["category"]["slug"] == "shop-clothing"  # defaults to the shop's category
    assert client.get(f"{P}/{draft['id']}").status_code == 404  # drafts are private
    assert client.get(f"{P}/{draft['id']}", headers=owner).status_code == 200

    jewelry = _category_id("shop-jewelry")
    r = client.patch(
        f"{P}/{draft['id']}",
        json={"status": "active", "category_id": jewelry, "compare_at_cents": 9000},
        headers=owner,
    )
    assert r.status_code == 422  # "was" price must be above the price (18900)
    r = client.patch(
        f"{P}/{draft['id']}",
        json={"status": "active", "category_id": jewelry, "price_cents": 6500},
        headers=owner,
    )
    assert r.status_code == 200 and r.json()["status"] == "active"
    _product(
        client,
        owner,
        shop["id"],
        title_en="Catering: Andhra thali",
        kind="catering_package",
        price_cents=1800,
        price_unit="per person",
        min_order_qty=25,
        is_vegetarian=True,
    )

    assert client.get(P, params={"q": "necklace"}).json()["total"] == 1
    assert client.get(P, params={"q": "lakshmi"}).json()["total"] == 2  # matches the shop name
    assert client.get(P, params={"category": "shop-jewelry"}).json()["total"] == 1
    assert client.get(P, params={"kind": "catering_package"}).json()["total"] == 1
    assert client.get(P, params={"max_price": 2000}).json()["total"] == 1
    cheap_first = client.get(P, params={"sort": "price_asc"}).json()["items"]
    assert [p["price_cents"] for p in cheap_first] == [1800, 6500]
    assert client.get(P, params={"city": "ashburn"}).json()["total"] == 2
    assert client.get(P, params={"city": "Reston"}).json()["total"] == 0

    # Checkout isn't available yet.
    r = client.patch(f"{P}/{draft['id']}", json={"sale_mode": "checkout"}, headers=owner)
    assert r.status_code == 422

    # Hidden and deleted items leave the shop.
    client.patch(f"{P}/{draft['id']}", json={"status": "hidden"}, headers=owner)
    assert client.get(P, params={"q": "necklace"}).json()["total"] == 0
    assert client.delete(f"{P}/{draft['id']}", headers=owner).status_code == 204
    dashboard = client.get(f"{V}/{shop['id']}/products", headers=owner).json()
    assert draft["id"] not in {p["id"] for p in dashboard}


def test_moderator_takedown(client: TestClient) -> None:
    owner, staff = _user(client), _user(client, UserRole.MODERATOR)
    shop = _create_shop(client, owner)
    _approve(client, staff, shop["id"])
    item = _product(client, owner, shop["id"])
    r = client.post(
        f"{P}/{item['id']}/moderate",
        json={"action": "take_down", "note": "Counterfeit brand"},
        headers=staff,
    )
    assert r.json()["status"] == "taken_down"
    assert client.get(f"{P}/{item['id']}").status_code == 404
    r = client.patch(f"{P}/{item['id']}", json={"status": "active"}, headers=owner)
    assert r.status_code == 409
    mine = client.get(f"{V}/{shop['id']}/products", headers=owner).json()
    assert mine[0]["review_note"] == "Counterfeit brand"
    assert (
        client.post(
            f"{P}/{item['id']}/moderate", json={"action": "restore"}, headers=owner
        ).status_code
        == 403
    )


def test_photos_logo_and_banner(client: TestClient, storage: InMemoryStorage) -> None:
    owner = _user(client)
    shop = _create_shop(client, owner)
    item = _product(client, owner, shop["id"])
    files = [("photos", (f"p{i}.jpg", make_photo(), "image/jpeg")) for i in range(2)]
    r = client.post(f"{P}/{item['id']}/images", files=files, headers=owner)
    assert r.status_code == 201, r.text
    images = r.json()["images"]
    assert len(images) == 2 and images[0]["url"].startswith("https://storage.test/vendors/")

    r = client.delete(f"{P}/{item['id']}/images/{images[0]['id']}", headers=owner)
    assert r.status_code == 204
    assert len(storage.objects) == 1

    logo = {"photo": ("logo.png", make_photo(fmt="PNG"), "image/png")}
    r = client.post(f"{V}/{shop['id']}/logo", files=logo, headers=owner)
    assert r.status_code == 200 and r.json()["logo_url"]
    first_logo = [p for p in storage.objects if "/logo/" in p]
    r = client.post(f"{V}/{shop['id']}/logo", files=logo, headers=owner)
    assert first_logo[0] not in storage.objects  # the replaced logo is deleted
    banner = {"photo": ("b.jpg", make_photo(size=(1200, 400)), "image/jpeg")}
    assert client.post(f"{V}/{shop['id']}/banner", files=banner, headers=owner).json()["banner_url"]


def test_inquiries(client: TestClient) -> None:
    owner, staff = _user(client), _user(client, UserRole.MODERATOR)
    buyer = _user(client, first_name="Ravi", last_name="K", phone="+17035550190")
    shop = _create_shop(client, owner, category_id=_category_id("shop-caterers"))
    _approve(client, staff, shop["id"])
    package = _product(client, owner, shop["id"], title_en="Wedding lunch", kind="catering_package")

    url = f"{V}/{shop['id']}/inquiries"
    assert client.post(url, json={"message": "Hi"}).status_code == 401
    r = client.post(
        url,
        json={"kind": "catering", "message": "Lunch for a naming ceremony", "guest_count": 60},
        headers=buyer,
    )
    assert r.status_code == 422  # catering needs the event date too
    event = (date.today() + timedelta(days=30)).isoformat()
    r = client.post(
        url,
        json={
            "kind": "catering",
            "product_id": package["id"],
            "message": "Lunch for a naming ceremony",
            "event_date": event,
            "guest_count": 60,
            "budget_cents": 120000,
        },
        headers=buyer,
    )
    assert r.status_code == 201, r.text
    sent = r.json()
    assert sent["contact_name"] == "Ravi K" and sent["contact_phone"] == "+17035550190"
    assert sent["product"]["title_en"] == "Wedding lunch"

    assert client.get(f"{V}/{shop['slug']}", headers=owner).json()["new_inquiries"] == 1
    assert client.get(url, headers=buyer).status_code == 403
    inbox = client.get(url, headers=owner).json()
    assert [i["id"] for i in inbox] == [sent["id"]]

    r = client.patch(
        f"/api/v1/inquiries/{sent['id']}",
        json={"status": "replied", "vendor_note": "Called, quoting $1,100"},
        headers=owner,
    )
    assert r.json()["status"] == "replied"
    assert (
        client.patch(
            f"/api/v1/inquiries/{sent['id']}", json={"status": "closed"}, headers=buyer
        ).status_code
        == 403
    )
    mine = client.get("/api/v1/inquiries/mine", headers=buyer).json()
    assert mine[0]["status"] == "replied" and mine[0]["vendor_note"] is None  # private note

    # Inquiries only go to live shops, about their own items.
    other = _create_shop(client, owner, name="Other Shop")
    r = client.post(f"{V}/{other['id']}/inquiries", json={"message": "Hello"}, headers=buyer)
    assert r.status_code == 404
    r = client.post(url, json={"message": "Hello", "product_id": str(uuid.uuid4())}, headers=buyer)
    assert r.status_code == 404


def test_link_directory_entry(client: TestClient) -> None:
    owner, other = _user(client), _user(client)
    r = client.post(
        "/api/v1/businesses",
        json={
            "kind": "business",
            "name": "Godavari Caterers",
            "category_id": _category_id("catering-tiffin"),
            "phone": "(703) 555-0100",
        },
        headers=owner,
    )
    business_id = r.json()["id"]
    body = _shop(name="Godavari Caterers", business_id=business_id)
    assert client.post(V, json=body, headers=other).status_code == 403
    shop = client.post(V, json=body, headers=owner).json()
    assert shop["business_id"] == business_id
    assert client.post(V, json=body, headers=owner).status_code == 409


def test_inquiry_emails_the_shop(client: TestClient) -> None:
    mailer = FakeMailer()
    client.app.dependency_overrides[get_mailer] = lambda: mailer  # type: ignore[attr-defined]
    owner, staff = _user(client), _user(client, UserRole.MODERATOR)
    buyer = _user(client, first_name="Ravi", last_name="K", phone="+17035550190")
    shop = _create_shop(client, owner, email="Hello@Lakshmi.test")
    _approve(client, staff, shop["id"])
    saree = _product(client, owner, shop["id"], title_en="Ikat saree")

    r = client.post(
        f"{V}/{shop['id']}/inquiries",
        json={"message": "Is this available in blue?", "product_id": saree["id"]},
        headers=buyer,
    )
    assert r.status_code == 201, r.text
    assert len(mailer.sent) == 1
    mail = mailer.sent[0]
    # The shop's public email and its owner's account email (the test token's address).
    assert mail["to"] == ["hello@lakshmi.test", "user@example.com"]
    assert mail["subject"] == "New question for Lakshmi Silks: Ikat saree"
    text = str(mail["text"])
    assert "Is this available in blue?" in text
    assert "From: Ravi K" in text and "Phone: +17035550190" in text
    assert "/vendor/inquiries" in text
    assert mail["reply_to"] == "user@example.com"


def test_inquiry_without_email_setup_still_works(client: TestClient) -> None:
    client.app.dependency_overrides[get_mailer] = lambda: None  # type: ignore[attr-defined]
    owner, staff, buyer = _user(client), _user(client, UserRole.MODERATOR), _user(client)
    shop = _create_shop(client, owner)
    _approve(client, staff, shop["id"])
    r = client.post(f"{V}/{shop['id']}/inquiries", json={"message": "Hi"}, headers=buyer)
    assert r.status_code == 201, r.text


# ---------------------------------------------------------------- street addresses and the map


def _use_geocoder(client: TestClient, geocoder: FakeGeocoder) -> FakeGeocoder:
    client.app.dependency_overrides[get_geocoder] = lambda: geocoder  # type: ignore[attr-defined]
    return geocoder


def test_shop_needs_a_street_address(client: TestClient) -> None:
    owner = _user(client)
    for missing in ("address_line1", "city", "country"):
        assert client.post(V, json=_shop(**{missing: None}), headers=owner).status_code == 422
    assert client.get(f"{V}/mine", headers=owner).json() == []


def test_address_is_geocoded(client: TestClient) -> None:
    geocoder = _use_geocoder(client, FakeGeocoder((17.4239, 78.4738)))
    owner = _user(client)
    shop = _create_shop(
        client,
        owner,
        address_line1="8-2-293, Road No. 36",
        address_line2="Jubilee Hills",
        city="Hyderabad",
        country="in",
        phone="+91 77023 45678",  # any country's number
    )
    assert shop["phone"] == "+91 77023 45678"
    assert shop["country"] == "IN" and shop["address_verified"] is True
    assert shop["location"] == {"lat": 17.4239, "lng": 78.4738}
    assert shop["address_line1"] == "8-2-293, Road No. 36"  # kept as typed
    assert shop["zip_code"] == "20147"  # a blank postcode is filled from the match
    assert shop["formatted_address"].startswith("8-2-293")
    assert shop["show_exact_address"] is True
    [query] = geocoder.calls
    assert (query.line2, query.city, query.country) == ("Jubilee Hills", "Hyderabad", "IN")


def test_unknown_address_is_rejected(client: TestClient) -> None:
    _use_geocoder(client, FakeGeocoder(unknown={"1 Nowhere Lane"}))
    owner = _user(client)
    r = client.post(V, json=_shop(address_line1="1 Nowhere Lane"), headers=owner)
    assert r.status_code == 422
    assert r.json()["detail"] == (
        "We couldn't find that address. Check the street, city and postcode."
    )
    shop = _create_shop(client, owner)
    r = client.patch(f"{V}/{shop['id']}", json={"address_line1": "1 Nowhere Lane"}, headers=owner)
    assert r.status_code == 422
    _use_geocoder(client, FakeGeocoder(unavailable=True))
    r = client.post(V, json=_shop(), headers=owner)
    assert r.status_code == 503 and "try again" in r.json()["detail"]


def test_old_shop_must_add_an_address(client: TestClient) -> None:
    owner, staff = _user(client), _user(client, UserRole.MODERATOR)
    shop = _create_shop(client, owner)
    with get_sessionmaker()() as db:  # a shop from before addresses were required
        db.execute(
            update(Vendor)
            .where(Vendor.id == uuid.UUID(shop["id"]))
            .values(address_line1=None, country=None, location=None, address_verified_at=None)
        )
        db.commit()
    r = client.patch(f"{V}/{shop['id']}", json={"tagline": "New saris"}, headers=owner)
    assert r.status_code == 422
    assert r.json()["detail"] == "Add your shop's street address so buyers can find you on the map"
    # Moderators can still fix other things.
    r = client.patch(f"{V}/{shop['id']}", json={"tagline": "Fixed typo"}, headers=staff)
    assert r.status_code == 200, r.text

    r = client.patch(
        f"{V}/{shop['id']}",
        json={"address_line1": "44050 Ashburn Plaza", "country": "US", "tagline": "New saris"},
        headers=owner,
    )
    assert r.status_code == 200, r.text
    assert r.json()["address_verified"] and r.json()["location"] is not None
    # Clearing the street isn't allowed either.
    r = client.patch(f"{V}/{shop['id']}", json={"address_line1": None}, headers=owner)
    assert r.status_code == 422


def test_private_address_hidden_from_public(client: TestClient) -> None:
    _use_geocoder(client, FakeGeocoder((39.04384, -77.48736)))
    owner, staff, stranger = _user(client), _user(client, UserRole.MODERATOR), _user(client)
    shop = _create_shop(client, owner, address_line2="Unit 4", show_exact_address=False)
    _approve(client, staff, shop["id"])

    public = client.get(f"{V}/{shop['slug']}", headers=stranger).json()
    assert public["show_exact_address"] is False
    assert public["address_line1"] is None and public["address_line2"] is None
    assert public["formatted_address"] is None
    assert public["city"] == "Ashburn" and public["address_verified"] is True
    assert public["location"] == {"lat": 39.04, "lng": -77.49}  # about 1 km
    listed = client.get(V, params={"country": "us"}).json()["items"]
    assert listed[0]["location"] == {"lat": 39.04, "lng": -77.49}
    assert client.get(V, params={"country": "IN"}).json()["total"] == 0

    mine = client.get(f"{V}/{shop['slug']}", headers=owner).json()
    assert mine["address_line1"] == "44050 Ashburn Plaza" and mine["address_line2"] == "Unit 4"
    assert mine["location"] == {"lat": 39.04384, "lng": -77.48736}

    r = client.patch(f"{V}/{shop['id']}", json={"show_exact_address": True}, headers=owner)
    assert r.status_code == 200
    public = client.get(f"{V}/{shop['slug']}").json()
    assert public["address_line1"] == "44050 Ashburn Plaza"
    assert public["location"] == {"lat": 39.04384, "lng": -77.48736}


def test_vendors_near_a_point(client: TestClient) -> None:
    owner, staff = _user(client), _user(client, UserRole.MODERATOR)
    _use_geocoder(client, FakeGeocoder((39.0438, -77.4874)))  # Ashburn
    near = _create_shop(client, owner, name="Ashburn Sarees")
    _use_geocoder(client, FakeGeocoder((37.5407, -77.4360)))  # Richmond, ~150 km
    far = _create_shop(client, owner, name="Richmond Sarees")
    for shop in (near, far):
        _approve(client, staff, shop["id"])

    fairfax = {"lat": 38.8462, "lng": -77.3064}
    found = client.get(V, params={**fairfax, "radius_km": 40}).json()
    assert [v["slug"] for v in found["items"]] == [near["slug"]]
    nearest = client.get(V, params=fairfax).json()["items"]
    assert [v["slug"] for v in nearest] == [near["slug"], far["slug"]]
    assert client.get(V, params={"radius_km": 40}).status_code == 422


def test_products_filtered_by_country(client: TestClient) -> None:
    owner, staff = _user(client), _user(client, UserRole.MODERATOR)
    shop = _create_shop(client, owner)
    _approve(client, staff, shop["id"])
    item = _product(client, owner, shop["id"], currency="inr", price_cents=3_500_000_00)
    assert item["currency"] == "INR" and item["price_cents"] == 3_500_000_00
    assert client.get(P, params={"country": "US"}).json()["total"] == 1
    assert client.get(P, params={"country": "IN"}).json()["total"] == 0
