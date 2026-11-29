"""Resend client: request shape, and failures are logged, never raised."""

from typing import Any

import httpx2

from app.core.config import Settings
from app.services.mailer import RESEND_API, ResendMailer


class _Client:
    def __init__(self, status: int = 200, error: Exception | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self._status, self._error = status, error

    def post(self, url: str, **kw: Any) -> httpx2.Response:
        self.calls.append({"url": url, **kw})
        if self._error:
            raise self._error
        return httpx2.Response(self._status, text="{}", request=httpx2.Request("POST", url))


def _mailer(client: _Client) -> ResendMailer:
    settings = Settings(resend_api_key="re_test", email_from="AskMitra <m@askmitra.ai>")
    return ResendMailer(settings, client=client)  # type: ignore[arg-type]


def test_sends_to_resend() -> None:
    client = _Client()
    _mailer(client).send(to=["a@b.test"], subject="Hi", text="Body", reply_to="c@d.test")
    call = client.calls[0]
    assert call["url"] == RESEND_API
    assert call["headers"] == {"Authorization": "Bearer re_test"}
    assert call["json"] == {
        "from": "AskMitra <m@askmitra.ai>",
        "to": ["a@b.test"],
        "subject": "Hi",
        "text": "Body",
        "reply_to": "c@d.test",
    }


def test_no_reply_to_when_missing() -> None:
    client = _Client()
    _mailer(client).send(to=["a@b.test"], subject="Hi", text="Body")
    assert "reply_to" not in client.calls[0]["json"]


def test_errors_do_not_raise() -> None:
    _mailer(_Client(status=422)).send(to=["a@b.test"], subject="Hi", text="Body")
    _mailer(_Client(error=httpx2.ConnectError("down"))).send(
        to=["a@b.test"], subject="Hi", text="Body"
    )


def test_email_configured_flag() -> None:
    assert not Settings(resend_api_key="").email_configured
    assert Settings(resend_api_key="re_x").email_configured
