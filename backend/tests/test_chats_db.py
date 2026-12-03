"""Chats with a listing's poster or a shop, notifications, and reserving a listing."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.api.deps import get_mailer
from app.db.session import get_sessionmaker
from app.models import Profile, VendorMember
from app.models.enums import UserRole, VendorRole
from app.services.mailer import FakeMailer
from tests.conftest import auth_header, make_token

pytestmark = pytest.mark.db

L = "/api/v1/listings"
V = "/api/v1/vendors"
C = "/api/v1/chats"
N = "/api/v1/notifications"


@pytest.fixture
def mail(db_client: TestClient) -> Iterator[tuple[TestClient, FakeMailer]]:
    mailer = FakeMailer()
    db_client.app.dependency_overrides[get_mailer] = lambda: mailer  # type: ignore[attr-defined]
    yield db_client, mailer
    db_client.app.dependency_overrides.pop(get_mailer, None)  # type: ignore[attr-defined]


def _user(client: TestClient, name: str, role: UserRole = UserRole.USER) -> tuple[uuid.UUID, dict]:
    uid = uuid.uuid4()
    email = f"{name.lower()}-{uid.hex[:6]}@example.com"
    headers = auth_header(make_token(uid, email=email))
    assert client.get("/api/v1/me", headers=headers).status_code == 200
    with get_sessionmaker()() as db:
        db.execute(update(Profile).where(Profile.id == uid).values(display_name=name, role=role))
        db.commit()
    return uid, headers


def _listing(client: TestClient, headers: dict, **body) -> dict:
    body = {"listing_type": "sell", "title_en": "Teak dining table", "price_cents": 25000, **body}
    r = client.post(L, json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_buyer_and_poster_chat_privately(mail: tuple[TestClient, FakeMailer]) -> None:
    client, mailer = mail
    _, poster = _user(client, "Lakshmi")
    _, buyer = _user(client, "Ravi")
    _, stranger = _user(client, "Mallesh")
    _, admin = _user(client, "Admin", UserRole.ADMIN)
    table = _listing(client, poster)

    r = client.post(
        f"{L}/{table['id']}/chats", json={"body": "  Is it available?  "}, headers=buyer
    )
    assert r.status_code == 201, r.text
    chat = r.json()
    assert chat["side"] == "member" and chat["with_name"] == "Lakshmi"
    assert [(m["body"], m["mine"]) for m in chat["messages"]] == [("Is it available?", True)]
    assert len(mailer.sent) == 1 and "Teak dining table" in str(mailer.sent[0]["subject"])

    # Writing again about the same listing reuses the chat.
    again = client.post(f"{L}/{table['id']}/chats", json={"body": "Tomorrow?"}, headers=buyer)
    assert again.json()["id"] == chat["id"]
    assert len(mailer.sent) == 1  # one email until the poster reads it

    # The poster sees it as unread, with one merged notification.
    inbox = client.get(C, headers=poster).json()
    assert [(c["id"], c["side"], c["unread"]) for c in inbox] == [(chat["id"], "owner", True)]
    assert client.get(f"{C}/unread", headers=poster).json() == {"chats": 1}
    bell = client.get(N, headers=poster).json()
    assert bell["unread"] == 1 and bell["items"][0]["count"] == 2
    assert bell["items"][0]["link"] == f"/messages/{chat['id']}"

    opened = client.get(f"{C}/{chat['id']}", headers=poster).json()
    assert [m["mine"] for m in opened["messages"]] == [False, False]
    assert client.get(f"{C}/unread", headers=poster).json() == {"chats": 0}
    r = client.post(f"{C}/{chat['id']}/messages", json={"body": "Yes, come by"}, headers=poster)
    assert r.status_code == 201
    assert client.get(f"{C}/unread", headers=buyer).json() == {"chats": 1}

    # Nobody else can read or post, staff included.
    for outsider in (stranger, admin):
        assert client.get(f"{C}/{chat['id']}", headers=outsider).status_code == 404
        r = client.post(f"{C}/{chat['id']}/messages", json={"body": "hi"}, headers=outsider)
        assert r.status_code == 404
        assert client.get(C, headers=outsider).json() == []

    assert client.post(N + "/read", json={}, headers=poster).json()["unread"] == 0


def test_chat_rules(db_client: TestClient) -> None:
    client = db_client
    _, poster = _user(client, "Lakshmi")
    _, buyer = _user(client, "Ravi")
    table = _listing(client, poster)
    r = client.post(f"{L}/{table['id']}/chats", json={"body": "mine?"}, headers=poster)
    assert r.status_code == 422  # not your own listing
    assert (
        client.post(f"{L}/{table['id']}/chats", json={"body": "   "}, headers=buyer).status_code
        == 422
    )
    assert (
        client.post(f"{L}/{uuid.uuid4()}/chats", json={"body": "hi"}, headers=buyer).status_code
        == 404
    )
    r = client.post(f"{L}/{table['id']}/chats", json={"body": "hi"})
    assert r.status_code == 401
    # A listing moved back to draft can't be messaged.
    assert (
        client.patch(f"{L}/{table['id']}", json={"status": "draft"}, headers=poster).status_code
        == 200
    )
    assert (
        client.post(f"{L}/{table['id']}/chats", json={"body": "hi"}, headers=buyer).status_code
        == 404
    )


def test_reserved_listing_stays_visible_and_can_be_messaged(db_client: TestClient) -> None:
    client = db_client
    _, poster = _user(client, "Lakshmi")
    _, buyer = _user(client, "Ravi")
    crib = _listing(client, poster, listing_type="free", title_en="Wooden crib", price_cents=None)
    r = client.patch(f"{L}/{crib['id']}", json={"status": "reserved"}, headers=poster)
    assert r.status_code == 200 and r.json()["status"] == "reserved"
    assert [i["id"] for i in client.get(L, params={"q": "crib"}).json()["items"]] == [crib["id"]]
    assert client.get(f"{L}/{crib['id']}").status_code == 200
    r = client.post(f"{L}/{crib['id']}/chats", json={"body": "If it falls through?"}, headers=buyer)
    assert r.status_code == 201
    client.patch(f"{L}/{crib['id']}", json={"status": "sold"}, headers=poster)
    assert client.get(L, params={"q": "crib"}).json()["items"] == []
    r = client.post(f"{L}/{crib['id']}/chats", json={"body": "Still there?"}, headers=buyer)
    assert r.status_code == 404  # given away: no new messages


def test_shop_chats_reach_members_who_handle_inquiries(db_client: TestClient) -> None:
    client = db_client
    owner_id, owner = _user(client, "Lakshmi")
    helper_id, helper = _user(client, "Sita")
    packer_id, packer = _user(client, "Gopal")
    _, staff = _user(client, "Mod", UserRole.MODERATOR)
    _, buyer = _user(client, "Ravi")
    body = {
        "name": "Lakshmi Silks",
        "category_id": None,
        "whatsapp": "+1 703 555 0142",
        "address_line1": "44050 Ashburn Plaza",
        "city": "Ashburn",
        "country": "US",
    }
    cats = {c["slug"]: c["id"] for c in client.get("/api/v1/categories?kind=shop").json()}
    body["category_id"] = cats["shop-clothing"]
    shop = client.post(V, json=body, headers=owner).json()
    r = client.post(f"{V}/{shop['id']}/review", json={"action": "approve"}, headers=staff)
    assert r.status_code == 200
    item = client.post(
        f"{V}/{shop['id']}/products",
        json={"title_en": "Ikat saree", "price_cents": 18900, "status": "active"},
        headers=owner,
    ).json()
    with get_sessionmaker()() as db:
        db.add(
            VendorMember(
                vendor_id=uuid.UUID(shop["id"]),
                profile_id=helper_id,
                role=VendorRole.STAFF,
                permissions=["inquiries"],
            )
        )
        db.add(
            VendorMember(
                vendor_id=uuid.UUID(shop["id"]),
                profile_id=packer_id,
                role=VendorRole.STAFF,
                permissions=["products"],
            )
        )
        db.commit()

    r = client.post(
        f"{V}/{shop['id']}/chats",
        json={"body": "Do you have it in blue?", "product_id": item["id"]},
        headers=buyer,
    )
    assert r.status_code == 201, r.text
    chat = r.json()
    assert chat["with_name"] == "Lakshmi Silks" and chat["about"] == "Ikat saree"
    assert (
        client.post(f"{V}/{shop['id']}/chats", json={"body": "x"}, headers=owner).status_code == 422
    )

    for person in (owner, helper):
        assert [c["side"] for c in client.get(C, headers=person).json()] == ["shop"]
        assert client.get(N, headers=person).json()["unread"] == 1
    assert client.get(C, headers=packer).json() == []
    assert client.get(f"{C}/{chat['id']}", headers=packer).status_code == 404

    r = client.post(f"{C}/{chat['id']}/messages", json={"body": "Yes!"}, headers=helper)
    assert r.status_code == 201
    seen_by_buyer = client.get(f"{C}/{chat['id']}", headers=buyer).json()["messages"]
    assert [(m["sender_name"], m["mine"]) for m in seen_by_buyer] == [
        ("Ravi", True),
        ("Lakshmi Silks", False),
    ]
    assert owner_id  # the owner was notified too (above)


def test_message_rate_limit(db_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.api.routes import chats

    monkeypatch.setattr(chats, "MESSAGES_PER_MINUTE", 3)
    client = db_client
    _, poster = _user(client, "Lakshmi")
    _, buyer = _user(client, "Ravi")
    table = _listing(client, poster)
    codes = [
        client.post(f"{L}/{table['id']}/chats", json={"body": f"{i}"}, headers=buyer).status_code
        for i in range(4)
    ]
    assert codes == [201, 201, 201, 429]
