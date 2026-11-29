"""Phase 1, no database: encryption, Meta signatures, event splitting, messaging windows."""

from datetime import UTC, datetime, timedelta

import pytest

from app.api.routes.webhooks import SimulateIn, sample_payload
from app.core import crypto
from app.core.config import get_settings
from app.services.meta import window
from app.services.meta.events import split_events
from app.services.meta.signature import SignatureError, sign, verify_signature, verify_subscription

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


# ---------------------------------------------------------------- encryption


def test_encrypt_round_trip_and_ciphertext_hides_value() -> None:
    token = crypto.encrypt("EAAG-secret-token")
    assert "EAAG" not in token
    assert crypto.decrypt(token) == "EAAG-secret-token"


def test_key_rotation(monkeypatch: pytest.MonkeyPatch) -> None:
    old = crypto.encrypt("value")
    new_key = crypto.generate_key()
    monkeypatch.setattr(
        get_settings(), "encryption_keys", f"{new_key},{get_settings().encryption_keys}"
    )
    assert crypto.decrypt(old) == "value"  # old key still decrypts
    rotated = crypto.rotate(old)
    monkeypatch.setattr(get_settings(), "encryption_keys", new_key)  # old key removed
    assert crypto.decrypt(rotated) == "value"
    with pytest.raises(crypto.CryptoError):
        crypto.decrypt(old)


def test_missing_keys_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "encryption_keys", "")
    with pytest.raises(crypto.CryptoError):
        crypto.encrypt("x")


# ---------------------------------------------------------------- signatures


def test_signature_good_bad_missing() -> None:
    body = b'{"object":"whatsapp_business_account"}'
    verify_signature(body, sign(body, "s3cret"), "s3cret")
    with pytest.raises(SignatureError):
        verify_signature(body, sign(body, "other"), "s3cret")
    with pytest.raises(SignatureError):
        verify_signature(body + b" ", sign(body, "s3cret"), "s3cret")
    with pytest.raises(SignatureError):
        verify_signature(body, None, "s3cret")
    with pytest.raises(SignatureError):
        verify_signature(body, sign(body, ""), "")  # no secret configured: never accept


def test_subscription_check() -> None:
    assert verify_subscription("subscribe", "tok", "tok")
    assert not verify_subscription("subscribe", "nope", "tok")
    assert not verify_subscription("unsubscribe", "tok", "tok")
    assert not verify_subscription("subscribe", "", "")


# ---------------------------------------------------------------- event splitting


def test_split_whatsapp_message_and_status_keys() -> None:
    msg = split_events(sample_payload(SimulateIn(kind="text", message_id="wamid.A")))
    assert [(e.channel, e.kind, e.key) for e in msg] == [("whatsapp", "message", "wa:msg:wamid.A")]
    assert msg[0].account_id == "mock-phone-number-id"
    st = split_events(sample_payload(SimulateIn(kind="status", message_id="wamid.A")))
    assert st[0].key == "wa:status:wamid.A:delivered"


def test_split_instagram_and_unknown() -> None:
    ig = split_events(sample_payload(SimulateIn(kind="instagram_text", message_id="mid.1")))
    assert [(e.channel, e.kind, e.key) for e in ig] == [("instagram", "message", "ig:msg:mid.1")]
    other = split_events({"object": "page", "entry": [{"id": "1"}]})
    assert other[0].kind == "other" and other[0].key.startswith("other:")


def test_split_is_stable_for_retries() -> None:
    body = sample_payload(SimulateIn(kind="contact", message_id="wamid.B"))
    assert split_events(body) == split_events(body)


# ---------------------------------------------------------------- messaging windows


def test_whatsapp_window() -> None:
    recent, old = NOW - timedelta(hours=23), NOW - timedelta(hours=25)
    assert window.allowed("whatsapp", recent, NOW) == window.Allowed.FREE_FORM
    assert window.allowed("whatsapp", old, NOW) == window.Allowed.TEMPLATE_ONLY
    assert window.allowed("whatsapp", None, NOW) == window.Allowed.TEMPLATE_ONLY
    window.check("whatsapp", recent, NOW)
    window.check("whatsapp", old, NOW, is_template=True)
    with pytest.raises(window.WindowClosed) as exc:
        window.check("whatsapp", old, NOW)
    assert exc.value.allowed == window.Allowed.TEMPLATE_ONLY


def test_instagram_window_and_human_agent() -> None:
    day2 = NOW - timedelta(days=2)
    assert window.allowed("instagram", None, NOW) == window.Allowed.CLOSED
    assert window.allowed("instagram", NOW - timedelta(hours=1), NOW) == window.Allowed.FREE_FORM
    assert window.allowed("instagram", day2, NOW) == window.Allowed.CLOSED
    assert (
        window.allowed("instagram", day2, NOW, human_agent_enabled=True)
        == window.Allowed.HUMAN_AGENT
    )
    window.check("instagram", day2, NOW, human_agent_tag=True, human_agent_enabled=True)
    with pytest.raises(window.WindowClosed):
        window.check("instagram", day2, NOW, human_agent_enabled=True)  # no tag
    with pytest.raises(window.WindowClosed):
        window.check(
            "instagram",
            NOW - timedelta(days=8),
            NOW,
            human_agent_tag=True,
            human_agent_enabled=True,
        )
    with pytest.raises(window.WindowClosed):
        window.check("instagram", day2, NOW, is_template=True)  # Instagram has no templates
