"""Meta webhook security: GET verification and the X-Hub-Signature-256 HMAC on every POST."""

import hashlib
import hmac


class SignatureError(ValueError):
    pass


def sign(body: bytes, app_secret: str) -> str:
    """The header value Meta sends: "sha256=" + hex HMAC-SHA256 of the raw body."""
    return "sha256=" + hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()


def verify_signature(body: bytes, header: str | None, app_secret: str) -> None:
    if not app_secret:
        raise SignatureError("App secret not configured")
    if not header or not header.startswith("sha256="):
        raise SignatureError("Missing signature")
    if not hmac.compare_digest(sign(body, app_secret), header.strip()):
        raise SignatureError("Bad signature")


def verify_subscription(mode: str | None, token: str | None, expected: str) -> bool:
    """GET ?hub.mode=subscribe&hub.verify_token=…: true when Meta is confirming our endpoint."""
    return bool(expected) and mode == "subscribe" and hmac.compare_digest(token or "", expected)
