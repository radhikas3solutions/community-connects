"""A shop's team: invitations, per-area permissions, removal."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.api.deps import get_mailer
from app.db.session import get_sessionmaker
from app.models import Profile, VendorSubscription
from app.models.enums import Plan, UserRole
from app.services.mailer import FakeMailer
from tests.conftest import auth_header, make_token

pytestmark = pytest.mark.db

V = "/api/v1/vendors"


@pytest.fixture
def mail(db_client: TestClient) -> Iterator[tuple[TestClient, FakeMailer]]:
    mailer = FakeMailer()
    db_client.app.dependency_overrides[get_mailer] = lambda: mailer  # type: ignore[attr-defined]
    yield db_client, mailer
    db_client.app.dependency_overrides.pop(get_mailer, None)  # type: ignore[attr-defined]


def _user(client: TestClient, email: str, role: UserRole = UserRole.USER) -> dict:
    uid = uuid.uuid4()
    headers = auth_header(make_token(uid, email=email))
    assert client.get("/api/v1/me", headers=headers).status_code == 200
    if role != UserRole.USER:
        with get_sessionmaker()() as db:
            db.execute(update(Profile).where(Profile.id == uid).values(role=role))
            db.commit()
    return headers


def _shop(client: TestClient, owner: dict, *, pro: bool = True) -> dict:
    cats = {c["slug"]: c["id"] for c in client.get("/api/v1/categories?kind=shop").json()}
    body = {
        "name": "Lakshmi Silks",
        "category_id": cats["shop-clothing"],
        "whatsapp": "+1 703 555 0142",
        "address_line1": "44050 Ashburn Plaza",
        "city": "Ashburn",
        "country": "US",
    }
    r = client.post(V, json=body, headers=owner)
    assert r.status_code == 201, r.text
    shop = r.json()
    if pro:
        with get_sessionmaker()() as db:
            db.add(VendorSubscription(vendor_id=uuid.UUID(shop["id"]), plan_override=Plan.PRO))
            db.commit()
    return shop


def _token(link: str) -> str:
    return link.split("token=", 1)[1]


def test_invite_accept_and_permissions(mail: tuple[TestClient, FakeMailer]) -> None:
    client, mailer = mail
    owner = _user(client, "owner@example.com")
    sita = _user(client, "sita@example.com")
    someone = _user(client, "someone@example.com")
    shop = _shop(client, owner)

    r = client.post(
        f"{V}/{shop['id']}/team/invitations",
        json={"email": "Sita@Example.com", "permissions": ["inquiries", "inquiries"]},
        headers=owner,
    )
    assert r.status_code == 201, r.text
    team = r.json()
    assert [i["email"] for i in team["invitations"]] == ["sita@example.com"]
    assert team["invitations"][0]["permissions"] == ["inquiries"]
    assert mailer.sent[0]["to"] == ["sita@example.com"]
    token = _token(team["invite_link"])

    # Only the invited address can accept, and only once.
    accept = "/api/v1/team/invitations/accept"
    assert client.post(accept, json={"token": token}, headers=someone).status_code == 403
    r = client.post(accept, json={"token": token}, headers=sita)
    assert r.status_code == 200 and r.json()["vendor_name"] == "Lakshmi Silks"
    assert client.post(accept, json={"token": token}, headers=sita).status_code == 404
    assert client.get("/api/v1/notifications", headers=owner).json()["unread"] == 1

    # Sita can answer inquiries but not edit products, the storefront or the team.
    assert client.get(f"{V}/{shop['id']}/inquiries", headers=sita).status_code == 200
    r = client.post(
        f"{V}/{shop['id']}/products", json={"title_en": "Saree", "price_cents": 100}, headers=sita
    )
    assert r.status_code == 403 and r.json()["detail"]["permission"] == "products"
    assert client.patch(f"{V}/{shop['id']}", json={"tagline": "x"}, headers=sita).status_code == 403
    assert client.get(f"{V}/{shop['id']}/team", headers=sita).status_code == 403
    assert client.get(f"{V}/{shop['id']}/stats", headers=sita).status_code == 403

    # The owner grants products.
    members = client.get(f"{V}/{shop['id']}/team", headers=owner).json()["members"]
    assert [(m["role"], m["is_you"]) for m in members] == [("owner", True), ("staff", False)]
    sita_member = members[1]["id"]
    r = client.patch(
        f"{V}/{shop['id']}/team/{sita_member}",
        json={"permissions": ["inquiries", "products"]},
        headers=owner,
    )
    assert r.status_code == 200
    r = client.post(
        f"{V}/{shop['id']}/products", json={"title_en": "Saree", "price_cents": 100}, headers=sita
    )
    assert r.status_code == 201, r.text

    # The owner can't be changed; strangers can't manage the team.
    owner_member = members[0]["id"]
    r = client.patch(
        f"{V}/{shop['id']}/team/{owner_member}", json={"permissions": []}, headers=owner
    )
    assert r.status_code == 422
    assert client.get(f"{V}/{shop['id']}/team", headers=someone).status_code == 403

    # Sita leaves.
    assert client.delete(f"{V}/{shop['id']}/team/{sita_member}", headers=sita).status_code == 200
    assert client.get(f"{V}/{shop['id']}/inquiries", headers=sita).status_code == 403


def test_invitations_need_a_plan_with_staff_and_can_be_revoked(db_client: TestClient) -> None:
    client = db_client
    owner = _user(client, "owner@example.com")
    free_shop = _shop(client, owner, pro=False)
    r = client.post(
        f"{V}/{free_shop['id']}/team/invitations",
        json={"email": "gopal@example.com"},
        headers=owner,
    )
    assert r.status_code == 402

    shop = _shop(client, _user(client, "owner2@example.com"), pro=True)
    owner2 = _user(client, "owner2b@example.com")  # not a member
    assert client.get(f"{V}/{shop['id']}/team", headers=owner2).status_code == 403


def test_revoked_invitation_cannot_be_used(db_client: TestClient) -> None:
    client = db_client
    owner = _user(client, "owner@example.com")
    gopal = _user(client, "gopal@example.com")
    shop = _shop(client, owner)
    r = client.post(
        f"{V}/{shop['id']}/team/invitations", json={"email": "gopal@example.com"}, headers=owner
    )
    invitation = r.json()["invitations"][0]["id"]
    token = _token(r.json()["invite_link"])
    r = client.delete(f"{V}/{shop['id']}/team/invitations/{invitation}", headers=owner)
    assert r.status_code == 200 and r.json()["invitations"] == []
    r = client.post("/api/v1/team/invitations/accept", json={"token": token}, headers=gopal)
    assert r.status_code == 404
