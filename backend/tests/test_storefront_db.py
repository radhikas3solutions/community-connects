"""Storefront upgrades: opening hours, following shops (with new-item alerts), the QR code."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.schemas.vendor import clean_hours
from tests.test_variants_db import _shop_with_item, _user

pytestmark = pytest.mark.db

V = "/api/v1/vendors"
P = "/api/v1/products"


def test_clean_hours() -> None:
    week = {"sun": [], "mon": [["09:00", "13:00"], ["14:00", "24:00"]], "tue": [("10:00", "18:30")]}
    assert clean_hours(week) == {
        "mon": [["09:00", "13:00"], ["14:00", "24:00"]],
        "tue": [["10:00", "18:30"]],
    }
    assert clean_hours({}) is None and clean_hours({"sun": []}) is None
    for bad in (
        {"funday": [["09:00", "10:00"]]},
        {"mon": [["9am", "5pm"]]},
        {"mon": [["18:00", "09:00"]]},
        {"mon": [["09:00", "13:00"], ["12:00", "15:00"]]},
        {"mon": [["01:00", "02:00"]] * 4},
        {"mon": [["24:00", "24:00"]]},
    ):
        with pytest.raises(ValueError):
            clean_hours(bad)


def test_owner_sets_hours_and_shoppers_see_them(db_client: TestClient) -> None:
    client = db_client
    owner, shop, _ = _shop_with_item(client)
    hours = {"sat": [["10:00", "16:00"]], "mon": [["09:00", "17:00"]]}
    r = client.patch(
        f"{V}/{shop['id']}",
        json={"hours": hours, "hours_note": "  Sundays by appointment "},
        headers=owner,
    )
    assert r.status_code == 200, r.text
    public = client.get(f"{V}/{shop['slug']}").json()
    assert public["hours"] == {"mon": [["09:00", "17:00"]], "sat": [["10:00", "16:00"]]}
    assert public["hours_note"] == "Sundays by appointment"

    bad = client.patch(
        f"{V}/{shop['id']}", json={"hours": {"mon": [["17:00", "09:00"]]}}, headers=owner
    )
    assert bad.status_code == 422

    # Only the shop's own people can change hours.
    _, stranger = _user(client)
    r = client.patch(f"{V}/{shop['id']}", json={"hours": None}, headers=stranger)
    assert r.status_code == 403
    assert (
        client.patch(f"{V}/{shop['id']}", json={"hours": None}, headers=owner).json()["hours"]
        is None
    )


def test_follow_unfollow_and_new_item_alerts(db_client: TestClient) -> None:
    client = db_client
    owner, shop, _ = _shop_with_item(client)
    _, fan = _user(client)
    _, other = _user(client)

    assert client.put(f"{V}/{shop['id']}/follow").status_code == 401
    r = client.put(f"{V}/{shop['id']}/follow", headers=fan)
    assert r.json() == {"following": True, "follower_count": 1}
    assert client.put(f"{V}/{shop['id']}/follow", headers=fan).json()["follower_count"] == 1
    assert client.get(f"{V}/{shop['slug']}", headers=fan).json()["following"] is True
    assert client.get(f"{V}/{shop['slug']}", headers=other).json()["following"] is False
    assert client.get(f"{V}/{shop['slug']}").json()["following"] is None
    assert [s["id"] for s in client.get(f"{V}/following", headers=fan).json()] == [shop["id"]]
    assert client.get(f"{V}/following", headers=other).json() == []

    # A new live item and a draft published later alert the follower, merged into one row.
    client.post(
        f"{V}/{shop['id']}/products",
        json={"title_en": "Banarasi dupatta", "price_cents": 2500, "status": "active"},
        headers=owner,
    )
    draft = client.post(
        f"{V}/{shop['id']}/products", json={"title_en": "Kalamkari bag"}, headers=owner
    ).json()
    client.patch(f"{P}/{draft['id']}", json={"status": "active"}, headers=owner)

    alerts = client.get("/api/v1/notifications", headers=fan).json()
    rows = alerts if isinstance(alerts, list) else alerts["items"]
    shop_rows = [n for n in rows if n["kind"] == "shop_new_item"]
    assert len(shop_rows) == 1 and shop_rows[0]["count"] == 2
    assert "Kalamkari bag" in shop_rows[0]["title"]
    assert shop_rows[0]["link"] == f"/marketplace/{shop['slug']}/{draft['id']}"
    other_alerts = client.get("/api/v1/notifications", headers=other).json()
    other_rows = other_alerts if isinstance(other_alerts, list) else other_alerts["items"]
    assert not [n for n in other_rows if n["kind"] == "shop_new_item"]

    r = client.delete(f"{V}/{shop['id']}/follow", headers=fan)
    assert r.json() == {"following": False, "follower_count": 0}
    assert client.put(f"{V}/{uuid.uuid4()}/follow", headers=fan).status_code == 404


def test_qr_code(db_client: TestClient) -> None:
    _, shop, _ = _shop_with_item(db_client)
    r = db_client.get(f"{V}/{shop['slug']}/qr.svg")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/svg+xml")
    assert r.text.lstrip().startswith("<svg")
    assert db_client.get(f"{V}/no-such-shop/qr.svg").status_code == 404
