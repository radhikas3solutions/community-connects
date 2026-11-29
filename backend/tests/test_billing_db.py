"""Vendor plans: Stripe checkout and webhooks, plan limits, grace period, boosts, stats."""

import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.api.deps import get_billing, get_storage
from app.core.config import Settings, get_settings
from app.db.session import get_sessionmaker
from app.models import VendorSubscription
from app.models.enums import UserRole
from app.services.billing import FakeBilling, sign_webhook
from app.services.storage import InMemoryStorage
from tests.test_vendors_db import V, _approve, _create_shop, _product, _user

pytestmark = pytest.mark.db

P = "/api/v1/products"
WEBHOOK = "/api/v1/billing/webhook"
SECRET = "whsec_test_secret"
PRICES = {
    "stripe_price_starter_month": "price_starter_m",
    "stripe_price_starter_year": "price_starter_y",
    "stripe_price_pro_month": "price_pro_m",
    "stripe_price_pro_year": "price_pro_y",
    "stripe_price_boost": "price_boost",
}


@pytest.fixture
def billing() -> FakeBilling:
    return FakeBilling()


@pytest.fixture
def client(db_client: TestClient, billing: FakeBilling) -> Iterator[TestClient]:
    settings = Settings(
        **{
            **get_settings().model_dump(),
            **PRICES,
            "stripe_secret_key": "sk_test_x",
            "stripe_webhook_secret": SECRET,
            "site_url": "https://askmitra.test",
        }
    )
    overrides = db_client.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_storage] = InMemoryStorage
    overrides[get_settings] = lambda: settings
    overrides[get_billing] = lambda: billing
    yield db_client
    overrides.clear()


def _active_shop(client: TestClient) -> tuple[dict, dict, dict]:
    owner, staff = _user(client), _user(client, UserRole.ADMIN)
    shop = _create_shop(client, owner)
    _approve(client, staff, shop["id"])
    return owner, staff, shop


_event_seq = 0


def _send(client: TestClient, event_type: str, obj: dict, event_id: str | None = None):
    global _event_seq
    _event_seq += 1
    body = json.dumps(
        {
            "id": event_id or f"evt_{_event_seq}_{uuid.uuid4().hex[:6]}",
            "type": event_type,
            "data": {"object": obj},
        }
    ).encode()
    return client.post(
        WEBHOOK,
        content=body,
        headers={
            "Stripe-Signature": sign_webhook(body, SECRET),
            "Content-Type": "application/json",
        },
    )


def _subscription(customer: str, price: str, status: str = "active", **extra) -> dict:
    period_end = int((datetime.now(UTC) + timedelta(days=30)).timestamp())
    return {
        "id": extra.pop("id", "sub_1"),
        "customer": customer,
        "status": status,
        "cancel_at_period_end": False,
        "items": {"data": [{"price": {"id": price}, "current_period_end": period_end}]},
        **extra,
    }


def _subscribe(client: TestClient, owner: dict, shop: dict, price: str = "price_pro_m") -> str:
    r = client.post(f"{V}/{shop['id']}/billing/checkout", json={"plan": "pro"}, headers=owner)
    assert r.status_code == 200, r.text
    customer = _sub_row(shop["id"]).stripe_customer_id
    assert customer
    assert _send(
        client, "customer.subscription.created", _subscription(customer, price)
    ).json() == {"status": "ok"}
    return customer


def _sub_row(vendor_id: str) -> VendorSubscription:
    with get_sessionmaker()() as db:
        row = db.query(VendorSubscription).filter_by(vendor_id=uuid.UUID(vendor_id)).one()
        db.expunge(row)
        return row


def _plan(client: TestClient, headers: dict, shop: dict) -> dict:
    r = client.get(f"{V}/{shop['id']}/subscription", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def _override(client: TestClient, admin: dict, shop: dict, plan: str | None) -> None:
    r = client.put(f"{V}/{shop['id']}/plan", json={"plan": plan}, headers=admin)
    assert r.status_code == 200, r.text


def test_plans_and_billing_off_without_keys(db_client: TestClient) -> None:
    plans = db_client.get("/api/v1/billing/plans").json()
    assert [p["plan"] for p in plans["plans"]] == ["free", "starter", "pro"]
    assert plans["plans"][0]["max_items"] == 10 and plans["plans"][2]["max_items"] is None
    assert plans["billing_enabled"] is False
    owner, _, shop = _active_shop(db_client)
    r = db_client.post(f"{V}/{shop['id']}/billing/checkout", json={"plan": "pro"}, headers=owner)
    assert r.status_code == 503
    assert db_client.post(WEBHOOK, content=b"{}").status_code == 503
    assert _plan(db_client, owner, shop)["plan"] == "free"


def test_checkout_webhook_and_portal(client: TestClient, billing: FakeBilling) -> None:
    owner, admin, shop = _active_shop(client)
    stranger = _user(client)

    assert (
        client.post(
            f"{V}/{shop['id']}/billing/checkout", json={"plan": "pro"}, headers=stranger
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"{V}/{shop['id']}/billing/checkout", json={"plan": "free"}, headers=owner
        ).status_code
        == 422
    )

    r = client.post(
        f"{V}/{shop['id']}/billing/checkout",
        json={"plan": "starter", "interval": "year"},
        headers=owner,
    )
    assert r.status_code == 200 and r.json()["url"].startswith("https://checkout.stripe.test/")
    kind, args = billing.calls[-1]
    assert kind == "subscription_checkout" and args["price_id"] == "price_starter_y"
    assert args["success_url"].startswith("https://askmitra.test/vendor/plan?shop=")
    # Abandoned checkout, then again: the Stripe customer is reused.
    client.post(f"{V}/{shop['id']}/billing/checkout", json={"plan": "pro"}, headers=owner)
    assert billing.customers == 1
    customer = _sub_row(shop["id"]).stripe_customer_id

    # Unsigned or wrongly signed webhooks are refused.
    assert client.post(WEBHOOK, content=b'{"id":"x","type":"y"}').status_code == 400
    bad = client.post(
        WEBHOOK, content=b'{"id":"x","type":"y"}', headers={"Stripe-Signature": "t=1,v1=abc"}
    )
    assert bad.status_code == 400

    created = _subscription(customer, "price_starter_y")
    assert _send(client, "customer.subscription.created", created, "evt_same").json() == {
        "status": "ok"
    }
    assert _send(client, "customer.subscription.created", created, "evt_same").json() == {
        "status": "duplicate"
    }
    plan = _plan(client, owner, shop)
    assert plan["plan"] == "starter" and plan["interval"] == "year" and plan["status"] == "active"
    assert plan["max_items"] == 100 and plan["has_billing_account"]
    assert client.get(f"{V}/lakshmi-silks").json()["plan"] == "starter"

    # One subscription per shop: plan changes go through the portal.
    r = client.post(f"{V}/{shop['id']}/billing/checkout", json={"plan": "pro"}, headers=owner)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "has_subscription"
    r = client.post(f"{V}/{shop['id']}/billing/portal", headers=owner)
    assert r.json()["url"] == "https://billing.stripe.test/portal"

    # Upgrade in the portal, then cancel at period end, then the subscription ends.
    _send(client, "customer.subscription.updated", _subscription(customer, "price_pro_m"))
    assert _plan(client, owner, shop)["plan"] == "pro"
    _send(
        client,
        "customer.subscription.updated",
        _subscription(customer, "price_pro_m", cancel_at_period_end=True),
    )
    plan = _plan(client, owner, shop)
    assert plan["plan"] == "pro" and plan["cancel_at_period_end"]
    _send(
        client, "customer.subscription.deleted", _subscription(customer, "price_pro_m", "canceled")
    )
    plan = _plan(client, owner, shop)
    assert plan["plan"] == "free" and plan["paid_plan"] is None
    # A new checkout is allowed again after cancelling.
    r = client.post(f"{V}/{shop['id']}/billing/checkout", json={"plan": "pro"}, headers=owner)
    assert r.status_code == 200


def test_free_plan_item_limit_and_downgrade(client: TestClient) -> None:
    owner, admin, shop = _active_shop(client)
    items = [
        _product(client, owner, shop["id"], title_en=f"Saree {i}", position=i) for i in range(10)
    ]
    r = client.post(
        f"{V}/{shop['id']}/products",
        json={"title_en": "One too many", "status": "active"},
        headers=owner,
    )
    assert r.status_code == 402 and r.json()["detail"]["code"] == "plan_limit"
    draft = _product(client, owner, shop["id"], title_en="Draft", status="draft")  # drafts are fine
    r = client.patch(f"{P}/{draft['id']}", json={"status": "active"}, headers=owner)
    assert r.status_code == 402

    # Starter: room for more.
    customer = _subscribe(client, owner, shop, "price_starter_m")
    assert (
        client.patch(f"{P}/{draft['id']}", json={"status": "active"}, headers=owner).status_code
        == 200
    )
    extra = _product(client, owner, shop["id"], title_en="Saree 11", position=99)
    assert client.get(P, params={"vendor": "lakshmi-silks"}).json()["total"] == 12

    # Subscription ends: the last items in the shop's order are hidden, not deleted.
    _send(
        client,
        "customer.subscription.deleted",
        _subscription(customer, "price_starter_m", "canceled"),
    )
    plan = _plan(client, owner, shop)
    assert plan["plan"] == "free" and plan["live_items"] == 10 and plan["hidden_by_plan"] == 2
    public = client.get(P, params={"vendor": "lakshmi-silks", "limit": 50}).json()
    assert public["total"] == 10
    assert client.get(f"{P}/{extra['id']}").status_code == 404
    mine = client.get(f"{P}/{extra['id']}", headers=owner).json()
    assert mine["plan_hidden"] is True
    assert client.get(f"{V}/lakshmi-silks").json()["product_count"] == 10
    # The vendor can still edit a hidden item.
    r = client.patch(f"{P}/{extra['id']}", json={"title_en": "Saree 11 (new)"}, headers=owner)
    assert r.status_code == 200 and r.json()["plan_hidden"] is True
    # Hiding a live item makes room: the edited hidden item comes back on its next edit.
    client.patch(f"{P}/{items[0]['id']}", json={"status": "hidden"}, headers=owner)
    r = client.patch(f"{P}/{extra['id']}", json={"price_cents": 100}, headers=owner)
    assert r.json()["plan_hidden"] is False

    # An admin can give a plan without payment; clearing it applies the limit again.
    _override(client, admin, shop, "pro")
    assert _plan(client, owner, shop)["hidden_by_plan"] == 0
    assert client.get(P, params={"vendor": "lakshmi-silks", "limit": 50}).json()["total"] == 11
    moderator = _user(client, UserRole.MODERATOR)
    r = client.put(f"{V}/{shop['id']}/plan", json={"plan": "pro"}, headers=moderator)
    assert r.status_code == 403


def test_failed_payment_grace_period(client: TestClient) -> None:
    owner, _, shop = _active_shop(client)
    customer = _subscribe(client, owner, shop)
    _send(
        client, "customer.subscription.updated", _subscription(customer, "price_pro_m", "past_due")
    )
    plan = _plan(client, owner, shop)
    assert plan["plan"] == "pro" and plan["status"] == "past_due" and plan["grace_until"]

    with get_sessionmaker()() as db:
        db.execute(
            update(VendorSubscription)
            .where(VendorSubscription.stripe_customer_id == customer)
            .values(past_due_since=datetime.now(UTC) - timedelta(days=8))
        )
        db.commit()
    assert _plan(client, owner, shop)["plan"] == "free"
    # Paying fixes it.
    _send(client, "customer.subscription.updated", _subscription(customer, "price_pro_m"))
    assert _plan(client, owner, shop)["plan"] == "pro"
    assert _sub_row(shop["id"]).past_due_since is None


def test_featured_slot_and_paid_boost(client: TestClient, billing: FakeBilling) -> None:
    owner, admin, shop = _active_shop(client)
    plain = _product(client, owner, shop["id"], title_en="Cotton saree")
    star = _product(client, owner, shop["id"], title_en="Kanchipuram silk")
    draft = _product(client, owner, shop["id"], title_en="Draft", status="draft")

    r = client.post(f"{P}/{star['id']}/feature", headers=owner)
    assert r.status_code == 402  # Free plan: no featured slots
    _override(client, admin, shop, "pro")
    assert client.post(f"{P}/{draft['id']}/feature", headers=owner).status_code == 409
    r = client.post(f"{P}/{star['id']}/feature", headers=owner)
    assert r.status_code == 201 and r.json()["active"] and r.json()["source"] == "plan"
    assert client.post(f"{P}/{plain['id']}/feature", headers=owner).status_code == 429
    assert _plan(client, owner, shop)["featured_left"] == 0

    # Boosted items come first in browsing and are marked featured.
    items = client.get(P).json()["items"]
    assert items[0]["id"] == star["id"] and items[0]["is_featured"]
    assert not items[1]["is_featured"]
    featured = client.get(P, params={"featured": "true"}).json()
    assert [i["id"] for i in featured["items"]] == [star["id"]]

    # A paid boost: Stripe Checkout, then the webhook records it once.
    r = client.post(f"{P}/{plain['id']}/boost", headers=owner)
    assert r.status_code == 200 and "/pay/" in r.json()["url"]
    kind, args = billing.calls[-1]
    assert kind == "payment_checkout" and args["metadata"]["product_id"] == plain["id"]
    session = {
        "id": "cs_test_1",
        "mode": "payment",
        "payment_status": "paid",
        "amount_total": 1000,
        "metadata": args["metadata"],
    }
    _send(client, "checkout.session.completed", session)
    _send(client, "checkout.session.completed", session)  # a second event for the same session
    boosts = client.get(f"{V}/{shop['id']}/boosts", headers=owner).json()
    paid = [b for b in boosts if b["source"] == "paid"]
    assert len(paid) == 1 and paid[0]["product_id"] == plain["id"] and paid[0]["active"]
    assert client.get(P, params={"featured": "true"}).json()["total"] == 2

    # Only the owner buys boosts; strangers can't touch the shop at all.
    stranger = _user(client)
    assert client.post(f"{P}/{plain['id']}/boost", headers=stranger).status_code == 403


def test_stats_by_plan(client: TestClient) -> None:
    owner, admin, shop = _active_shop(client)
    item = _product(client, owner, shop["id"])
    shopper = _user(client)

    for _ in range(3):
        client.get(f"{V}/lakshmi-silks", params={"track": "true"})
    client.get(f"{V}/lakshmi-silks", params={"track": "true"}, headers=owner)  # not counted
    client.get(f"{V}/lakshmi-silks")  # no track: metadata fetches etc.
    client.get(f"{P}/{item['id']}", params={"track": "true"}, headers=shopper)
    client.get(f"{P}/{item['id']}", params={"track": "true"}, headers=owner)  # not counted
    client.post(
        f"{V}/{shop['id']}/inquiries",
        json={"kind": "question", "message": "Do you ship?", "product_id": item["id"]},
        headers=shopper,
    )

    r = client.get(f"{V}/{shop['id']}/stats", headers=owner)
    assert r.status_code == 402 and r.json()["detail"]["code"] == "plan_required"

    _override(client, admin, shop, "starter")
    stats = client.get(f"{V}/{shop['id']}/stats", headers=owner).json()
    assert stats["level"] == "basic"
    assert (stats["storefront_views"], stats["item_views"], stats["inquiries"]) == (3, 1, 1)
    assert stats["daily"] is None

    _override(client, admin, shop, "pro")
    stats = client.get(f"{V}/{shop['id']}/stats", params={"days": 7}, headers=owner).json()
    assert stats["level"] == "full" and len(stats["daily"]) == 7
    assert stats["daily"][-1]["storefront_views"] == 3
    assert stats["top_items"][0] == {
        "product_id": item["id"],
        "title_en": item["title_en"],
        "title_te": None,
        "views": 1,
        "inquiries": 1,
    }
