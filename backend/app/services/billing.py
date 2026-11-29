"""Stripe Billing for vendor plans and boosts.

AskMitra never handles card details: vendors pay on Stripe Checkout and manage cards, plan
changes and cancelling in the Stripe Customer Portal. Stripe tells us what happened through
signed webhooks (app/api/routes/billing.py).
"""

import hashlib
import hmac
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx2

from app.core.config import Settings

log = logging.getLogger(__name__)

STRIPE_API = "https://api.stripe.com/v1"
SIGNATURE_TOLERANCE_SECONDS = 300


class BillingError(Exception):
    """Stripe refused a request or couldn't be reached."""


class SignatureError(Exception):
    """A webhook that wasn't signed by Stripe with our secret (or is too old)."""


class BillingProvider(Protocol):
    def create_customer(self, *, email: str | None, name: str, vendor_id: str) -> str: ...

    def subscription_checkout(
        self,
        *,
        customer_id: str,
        price_id: str,
        vendor_id: str,
        success_url: str,
        cancel_url: str,
    ) -> str: ...

    def payment_checkout(
        self,
        *,
        customer_id: str,
        price_id: str,
        metadata: dict[str, str],
        success_url: str,
        cancel_url: str,
    ) -> str: ...

    def portal(self, *, customer_id: str, return_url: str) -> str: ...


def _form(data: dict[str, Any], prefix: str = "") -> list[tuple[str, str]]:
    """Stripe's form encoding: nested dicts and lists become key[sub][0]=value."""
    out: list[tuple[str, str]] = []
    for key, value in data.items():
        name = f"{prefix}[{key}]" if prefix else key
        if value is None:
            continue
        if isinstance(value, dict):
            out += _form(value, name)
        elif isinstance(value, list):
            for i, item in enumerate(value):
                if isinstance(item, dict):
                    out += _form(item, f"{name}[{i}]")
                else:
                    out.append((f"{name}[{i}]", str(item)))
        elif isinstance(value, bool):
            out.append((name, "true" if value else "false"))
        else:
            out.append((name, str(value)))
    return out


class StripeBilling:
    def __init__(self, settings: Settings, client: httpx2.Client | None = None) -> None:
        self._key = settings.stripe_secret_key
        self._client = client or httpx2.Client(timeout=30)

    def _post(self, path: str, data: dict[str, Any]) -> dict[str, Any]:
        try:
            r = self._client.post(
                f"{STRIPE_API}{path}",
                data=_form(data),
                headers={"Authorization": f"Bearer {self._key}"},
            )
        except httpx2.HTTPError as exc:
            raise BillingError("Couldn't reach Stripe") from exc
        body = r.json() if r.content else {}
        if r.status_code >= 400:
            message = (body.get("error") or {}).get("message") or f"Stripe error {r.status_code}"
            log.warning("stripe.error path=%s status=%s message=%s", path, r.status_code, message)
            raise BillingError(message)
        return body

    def create_customer(self, *, email: str | None, name: str, vendor_id: str) -> str:
        body = self._post(
            "/customers", {"email": email, "name": name, "metadata": {"vendor_id": vendor_id}}
        )
        return str(body["id"])

    def subscription_checkout(
        self,
        *,
        customer_id: str,
        price_id: str,
        vendor_id: str,
        success_url: str,
        cancel_url: str,
    ) -> str:
        body = self._post(
            "/checkout/sessions",
            {
                "mode": "subscription",
                "customer": customer_id,
                "client_reference_id": vendor_id,
                "line_items": [{"price": price_id, "quantity": 1}],
                "subscription_data": {"metadata": {"vendor_id": vendor_id}},
                "metadata": {"kind": "subscription", "vendor_id": vendor_id},
                "allow_promotion_codes": True,
                "success_url": success_url,
                "cancel_url": cancel_url,
            },
        )
        return str(body["url"])

    def payment_checkout(
        self,
        *,
        customer_id: str,
        price_id: str,
        metadata: dict[str, str],
        success_url: str,
        cancel_url: str,
    ) -> str:
        body = self._post(
            "/checkout/sessions",
            {
                "mode": "payment",
                "customer": customer_id,
                "line_items": [{"price": price_id, "quantity": 1}],
                "metadata": metadata,
                "success_url": success_url,
                "cancel_url": cancel_url,
            },
        )
        return str(body["url"])

    def portal(self, *, customer_id: str, return_url: str) -> str:
        body = self._post(
            "/billing_portal/sessions", {"customer": customer_id, "return_url": return_url}
        )
        return str(body["url"])


def verify_webhook(
    payload: bytes, header: str | None, secret: str, *, now: float | None = None
) -> dict[str, Any]:
    """Check the Stripe-Signature header and return the event.

    Stripe signs "{timestamp}.{body}" with HMAC-SHA256 using the endpoint's signing secret.
    """
    if not header or not secret:
        raise SignatureError("Missing signature")
    parts: dict[str, list[str]] = {}
    for item in header.split(","):
        key, _, value = item.strip().partition("=")
        parts.setdefault(key, []).append(value)
    try:
        timestamp = int(parts["t"][0])
    except (KeyError, ValueError) as exc:
        raise SignatureError("Bad signature header") from exc
    expected = hmac.new(
        secret.encode(), f"{timestamp}.".encode() + payload, hashlib.sha256
    ).hexdigest()
    if not any(hmac.compare_digest(expected, sig) for sig in parts.get("v1", [])):
        raise SignatureError("Signature doesn't match")
    if abs((now or time.time()) - timestamp) > SIGNATURE_TOLERANCE_SECONDS:
        raise SignatureError("Signature is too old")
    try:
        event = json.loads(payload)
    except ValueError as exc:
        raise SignatureError("Body isn't JSON") from exc
    if not isinstance(event, dict) or "id" not in event or "type" not in event:
        raise SignatureError("Not a Stripe event")
    return event


def sign_webhook(payload: bytes, secret: str, timestamp: int | None = None) -> str:
    """A Stripe-Signature header for a payload (tests, and local webhook replays)."""
    ts = timestamp if timestamp is not None else int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


@dataclass
class FakeBilling:
    """Test double: records what would have been sent to Stripe."""

    calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    customers: int = 0

    def create_customer(self, *, email: str | None, name: str, vendor_id: str) -> str:
        self.customers += 1
        self.calls.append(("customer", {"email": email, "name": name, "vendor_id": vendor_id}))
        return f"cus_test_{self.customers}"

    def subscription_checkout(self, **kwargs: Any) -> str:
        self.calls.append(("subscription_checkout", kwargs))
        return f"https://checkout.stripe.test/sub/{len(self.calls)}"

    def payment_checkout(self, **kwargs: Any) -> str:
        self.calls.append(("payment_checkout", kwargs))
        return f"https://checkout.stripe.test/pay/{len(self.calls)}"

    def portal(self, **kwargs: Any) -> str:
        self.calls.append(("portal", kwargs))
        return "https://billing.stripe.test/portal"
