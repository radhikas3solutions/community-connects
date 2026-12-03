"""Phase 2 vendor inbox (WhatsApp, mock mode): connect, receive, reply, windows, tenancy."""

import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.api.deps import get_meta_client
from app.api.routes.webhooks import SimulateIn, sample_payload
from app.core import crypto
from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.models import (
    ChannelAccount,
    ConsentEvent,
    Conversation,
    Message,
    VendorMember,
    WebhookEvent,
)
from app.models.enums import UserRole, VendorRole, WebhookStatus
from app.services import jobs
from app.services.meta.client import MockMetaClient
from app.services.meta.signature import sign
from tests.conftest import TEST_META_APP_SECRET
from tests.test_vendors_db import _approve, _create_shop, _user

pytestmark = pytest.mark.db

V = "/api/v1/vendors"


@pytest.fixture
def meta() -> MockMetaClient:
    return MockMetaClient()


@pytest.fixture
def client(db_client: TestClient, meta: MockMetaClient) -> Iterator[TestClient]:
    db_client.app.dependency_overrides[get_meta_client] = lambda: meta  # type: ignore[attr-defined]
    yield db_client
    db_client.app.dependency_overrides.clear()  # type: ignore[attr-defined]


def _hook(client: TestClient, body: dict) -> dict:
    raw = json.dumps(body).encode()
    r = client.post(
        "/api/v1/webhooks/meta",
        content=raw,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": sign(raw, TEST_META_APP_SECRET),
        },
    )
    assert r.status_code == 200, r.text
    return r.json()


def _drain() -> None:
    with get_sessionmaker()() as db:
        while jobs.run_once(db, "test"):
            pass


def _setup(client: TestClient) -> tuple[dict, dict, dict]:
    owner, staff = _user(client), _user(client, UserRole.MODERATOR)
    shop = _create_shop(client, owner)
    _approve(client, staff, shop["id"])
    r = client.post(
        f"{V}/{shop['id']}/inbox/whatsapp/connect", json={"consent": True}, headers=owner
    )
    assert r.status_code == 201, r.text
    return owner, shop, r.json()


def _phone_id(account_id: str) -> str:
    with get_sessionmaker()() as db:
        return db.get(ChannelAccount, uuid.UUID(account_id)).external_id  # type: ignore[union-attr]


def _receive(
    client: TestClient, account: dict, mid: str, text: str = "Is the saree available?", **kw
) -> None:
    _hook(
        client,
        sample_payload(
            SimulateIn(message_id=mid, text=text, phone_number_id=_phone_id(account["id"]), **kw)
        ),
    )
    _drain()


def test_status_and_access(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    owner, shop, account = _setup(client)
    stranger, moderator = _user(client), _user(client, UserRole.MODERATOR)
    url = f"{V}/{shop['id']}/inbox/status"
    s = client.get(url, headers=owner).json()
    assert s["enabled"] and s["mode"] == "mock" and s["is_owner"]
    assert [a["id"] for a in s["accounts"]] == [account["id"]]
    assert client.get(url, headers=stranger).status_code == 403
    # AskMitra moderators can't read shops' customer conversations.
    assert client.get(url, headers=moderator).status_code == 403
    assert client.get(f"{V}/{shop['id']}/inbox/conversations", headers=moderator).status_code == 403
    monkeypatch.setattr(get_settings(), "inbox_enabled_shops", "someone-else")
    assert client.get(url, headers=owner).json()["enabled"] is False
    assert client.get(f"{V}/{shop['id']}/inbox/conversations", headers=owner).status_code == 404


def test_connect_encrypts_token_logs_consent_and_syncs_templates(
    client: TestClient, meta: MockMetaClient
) -> None:
    owner, shop, account = _setup(client)
    assert account["mock"] is True and account["display_phone"]
    assert "token" not in json.dumps(account)
    with get_sessionmaker()() as db:
        row = db.get(ChannelAccount, uuid.UUID(account["id"]))
        assert row is not None and row.token_encrypted and "mock-token" not in row.token_encrypted
        assert crypto.decrypt(row.token_encrypted).startswith("mock-token")
        ev = db.scalars(select(ConsentEvent).where(ConsentEvent.scope == "whatsapp_inbox")).one()
        assert ev.action == "granted" and ev.method == "embedded_signup"
    assert [k["kind"] for k in meta.sent] == ["subscribe", "register"]
    names = {
        (t["name"], t["language"])
        for t in client.get(f"{V}/{shop['id']}/inbox/templates", headers=owner).json()
    }
    assert ("follow_up", "te") in names and ("hello_world", "en_US") in names
    # Consent is required.
    r = client.post(
        f"{V}/{shop['id']}/inbox/whatsapp/connect", json={"consent": False}, headers=owner
    )
    assert r.status_code == 422


def test_coexistence_skips_registration(client: TestClient, meta: MockMetaClient) -> None:
    owner, staff = _user(client), _user(client, UserRole.MODERATOR)
    shop = _create_shop(client, owner)
    _approve(client, staff, shop["id"])
    r = client.post(
        f"{V}/{shop['id']}/inbox/whatsapp/connect",
        json={"consent": True, "coexistence": True},
        headers=owner,
    )
    assert r.status_code == 201 and r.json()["coexistence"] is True
    assert [k["kind"] for k in meta.sent] == ["subscribe"]


def test_only_owner_connects(client: TestClient) -> None:
    owner, shop, _ = _setup(client)
    helper = _user(client)
    helper_id = client.get("/api/v1/me", headers=helper).json()["id"]
    with get_sessionmaker()() as db:
        db.add(
            VendorMember(
                vendor_id=uuid.UUID(shop["id"]),
                profile_id=uuid.UUID(helper_id),
                role=VendorRole.STAFF,
                permissions=["inquiries"],
            )
        )
        db.commit()
    assert client.get(f"{V}/{shop['id']}/inbox/status", headers=helper).json()["is_owner"] is False
    # Staff without the "inquiries" permission can't open the inbox at all.
    other = _user(client)
    other_id = client.get("/api/v1/me", headers=other).json()["id"]
    with get_sessionmaker()() as db:
        db.add(
            VendorMember(
                vendor_id=uuid.UUID(shop["id"]),
                profile_id=uuid.UUID(other_id),
                role=VendorRole.STAFF,
                permissions=["products"],
            )
        )
        db.commit()
    assert client.get(f"{V}/{shop['id']}/inbox/status", headers=other).status_code == 403
    r = client.post(
        f"{V}/{shop['id']}/inbox/whatsapp/connect", json={"consent": True}, headers=helper
    )
    assert r.status_code == 403


def test_receive_reply_and_idempotency(client: TestClient, meta: MockMetaClient) -> None:
    owner, shop, account = _setup(client)
    _receive(client, account, "wamid.in1")
    _receive(client, account, "wamid.in1")  # Meta retried
    base = f"{V}/{shop['id']}/inbox"
    convs = client.get(f"{base}/conversations", headers=owner).json()
    assert len(convs) == 1
    c = convs[0]
    assert c["contact"]["name"] == "Mock Customer" and c["unread_count"] == 1
    assert c["window"] == "free_form" and c["window_closes_at"]
    thread = client.get(f"{base}/conversations/{c['id']}", headers=owner).json()
    assert [m["text"] for m in thread["messages"]] == ["Is the saree available?"]

    r = client.post(
        f"{base}/conversations/{c['id']}/messages",
        json={"text": "Yes, in red and blue."},
        headers=owner,
    )
    assert r.status_code == 201, r.text
    sent = r.json()
    assert sent["status"] == "sent" and sent["direction"] == "out"
    assert meta.sent[-1]["kind"] == "text" and meta.sent[-1]["to"] == "15551230000"
    # Replying marks it read.
    assert client.get(f"{base}/conversations", headers=owner).json()[0]["unread_count"] == 0

    # Status updates move forward only.
    provider_id = meta.sent[-1]["id"]
    for st in ("read", "delivered"):
        body = sample_payload(
            SimulateIn(
                kind="status", message_id=provider_id, phone_number_id=_phone_id(account["id"])
            )
        )
        body["entry"][0]["changes"][0]["value"]["statuses"][0]["status"] = st
        _hook(client, body)
    _drain()
    with get_sessionmaker()() as db:
        assert (
            db.scalars(
                select(Message.status).where(Message.provider_message_id == provider_id)
            ).one()
            == "read"
        )


def test_window_closed_needs_template(client: TestClient, meta: MockMetaClient) -> None:
    owner, shop, account = _setup(client)
    _receive(client, account, "wamid.old")
    base = f"{V}/{shop['id']}/inbox"
    cid = client.get(f"{base}/conversations", headers=owner).json()[0]["id"]
    with get_sessionmaker()() as db:
        db.execute(
            update(Conversation)
            .where(Conversation.id == uuid.UUID(cid))
            .values(last_customer_message_at=datetime.now(UTC) - timedelta(hours=25))
        )
        db.commit()
    assert client.get(f"{base}/conversations", headers=owner).json()[0]["window"] == "template_only"
    r = client.post(f"{base}/conversations/{cid}/messages", json={"text": "Hello?"}, headers=owner)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "window_closed"
    sends_before = len(meta.sent)

    tpl = next(
        t
        for t in client.get(f"{base}/templates", headers=owner).json()
        if t["name"] == "follow_up" and t["language"] == "en_US"
    )
    bad = client.post(
        f"{base}/conversations/{cid}/messages",
        json={"template_id": tpl["id"], "params": ["Ravi"]},
        headers=owner,
    )
    assert bad.status_code == 422
    assert len(meta.sent) == sends_before  # nothing went out
    ok = client.post(
        f"{base}/conversations/{cid}/messages",
        json={"template_id": tpl["id"], "params": ["Ravi", "the silk saree"]},
        headers=owner,
    )
    assert ok.status_code == 201, ok.text
    assert ok.json()["text"] == "Hi Ravi, following up on your question about the silk saree."
    assert meta.sent[-1]["kind"] == "template" and meta.sent[-1]["template"] == "follow_up"


def test_tenant_isolation(client: TestClient) -> None:
    owner_a, shop_a, account_a = _setup(client)
    owner_b, shop_b, _ = _setup(client)
    _receive(client, account_a, "wamid.a1")
    cid = client.get(f"{V}/{shop_a['id']}/inbox/conversations", headers=owner_a).json()[0]["id"]
    # B can't use A's inbox, nor reach A's conversation through B's own shop.
    assert client.get(f"{V}/{shop_a['id']}/inbox/conversations", headers=owner_b).status_code == 403
    assert (
        client.get(f"{V}/{shop_b['id']}/inbox/conversations/{cid}", headers=owner_b).status_code
        == 404
    )
    r = client.post(
        f"{V}/{shop_b['id']}/inbox/conversations/{cid}/messages",
        json={"text": "hi"},
        headers=owner_b,
    )
    assert r.status_code == 404
    assert client.get(f"{V}/{shop_b['id']}/inbox/conversations", headers=owner_b).json() == []


def test_echo_and_unknown_number(client: TestClient) -> None:
    owner, shop, account = _setup(client)
    pid = _phone_id(account["id"])
    echo = sample_payload(
        SimulateIn(message_id="wamid.echo", phone_number_id=pid, text="Sent from my phone")
    )
    change = echo["entry"][0]["changes"][0]
    msg = change["value"].pop("messages")[0]
    msg["to"], msg["from"] = msg["from"], "15550000000"
    change["field"], change["value"]["message_echoes"] = "smb_message_echoes", [msg]
    _hook(client, echo)
    _hook(
        client,
        sample_payload(SimulateIn(message_id="wamid.nobody", phone_number_id="not-connected")),
    )
    _drain()
    c = client.get(f"{V}/{shop['id']}/inbox/conversations", headers=owner).json()[0]
    assert (
        c["unread_count"] == 0 and c["window"] == "template_only"
    )  # an echo doesn't open the window
    with get_sessionmaker()() as db:
        m = db.scalars(select(Message).where(Message.provider_message_id == "wamid.echo")).one()
        assert m.direction == "out" and m.source == "business_app"
        ev = db.scalars(
            select(WebhookEvent).where(WebhookEvent.event_key == "wa:msg:wamid.nobody")
        ).one()
        assert ev.status == WebhookStatus.IGNORED


def test_assign_close_and_reopen(client: TestClient) -> None:
    owner, shop, account = _setup(client)
    _receive(client, account, "wamid.c1")
    base = f"{V}/{shop['id']}/inbox"
    cid = client.get(f"{base}/conversations", headers=owner).json()[0]["id"]
    me = client.get("/api/v1/me", headers=owner).json()["id"]
    r = client.patch(
        f"{base}/conversations/{cid}", json={"assigned_to": me, "status": "closed"}, headers=owner
    )
    assert r.json()["assigned_to"] == me and r.json()["status"] == "closed"
    stranger = client.get("/api/v1/me", headers=_user(client)).json()["id"]
    assert (
        client.patch(
            f"{base}/conversations/{cid}", json={"assigned_to": stranger}, headers=owner
        ).status_code
        == 422
    )
    assert client.get(f"{base}/conversations", headers=owner).json() == []  # default: open only
    mine = client.get(f"{base}/conversations?status=closed&mine=true", headers=owner).json()
    assert [c["id"] for c in mine] == [cid]
    r = client.patch(f"{base}/conversations/{cid}", json={"unassign": True}, headers=owner)
    assert r.json()["assigned_to"] is None
    r = client.patch(f"{base}/conversations/{cid}", json={"assign_to_me": True}, headers=owner)
    assert r.json()["assigned_to"] == me
    _receive(client, account, "wamid.c2", text="Hello again")
    assert client.get(f"{base}/conversations", headers=owner).json()[0]["status"] == "open"


def test_disconnect(client: TestClient) -> None:
    owner, shop, account = _setup(client)
    _receive(client, account, "wamid.d1")
    base = f"{V}/{shop['id']}/inbox"
    cid = client.get(f"{base}/conversations", headers=owner).json()[0]["id"]
    assert client.delete(f"{base}/accounts/{account['id']}", headers=owner).status_code == 204
    with get_sessionmaker()() as db:
        row = db.get(ChannelAccount, uuid.UUID(account["id"]))
        assert row is not None and row.token_encrypted is None and row.status == "disconnected"
        actions = db.scalars(select(ConsentEvent.action).order_by(ConsentEvent.created_at)).all()
        assert list(actions) == ["granted", "withdrawn"]
    r = client.post(f"{base}/conversations/{cid}/messages", json={"text": "hi"}, headers=owner)
    assert r.status_code == 502 and r.json()["detail"]["code"] == "send_failed"
    assert len(client.get(f"{base}/conversations/{cid}", headers=owner).json()["messages"]) == 1


def test_try_endpoint_mock_only(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    owner, shop, _ = _setup(client)
    url = f"{V}/{shop['id']}/inbox/try"
    r = client.post(
        url, json={"text": "Do you deliver to Ashburn?", "name": "Priya"}, headers=owner
    )
    assert r.status_code == 200, r.text
    assert r.json()["contact"]["name"] == "Priya" and r.json()["unread_count"] == 1
    monkeypatch.setattr(get_settings(), "meta_mode", "live")
    assert client.post(url, json={}, headers=owner).status_code == 404
