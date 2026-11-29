"""Sending through Meta. `MockMetaClient` (META_MODE=mock) records sends and never calls Meta."""

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx2

log = logging.getLogger(__name__)


class MetaError(RuntimeError):
    pass


class MetaClient(Protocol):
    def send_whatsapp_text(
        self, *, phone_number_id: str, token: str, to: str, text: str
    ) -> str: ...

    def send_whatsapp_template(
        self,
        *,
        phone_number_id: str,
        token: str,
        to: str,
        template: str,
        language: str,
        components: list[dict[str, Any]] | None = None,
    ) -> str: ...

    def get_media(self, *, media_id: str, token: str) -> tuple[bytes, str]: ...

    # Embedded Signup / onboarding
    def exchange_code(self, *, code: str) -> str: ...

    def subscribe_app(self, *, waba_id: str, token: str) -> None: ...

    def register_number(self, *, phone_number_id: str, token: str, pin: str) -> None: ...

    def phone_details(self, *, phone_number_id: str, token: str) -> dict[str, str]: ...

    def list_templates(self, *, waba_id: str, token: str) -> list[dict[str, Any]]: ...


MOCK_TEMPLATES: list[dict[str, Any]] = [
    {
        "name": "hello_world",
        "language": "en_US",
        "category": "UTILITY",
        "status": "APPROVED",
        "components": [{"type": "BODY", "text": "Hello! Thanks for contacting us."}],
    },
    {
        "name": "follow_up",
        "language": "en_US",
        "category": "UTILITY",
        "status": "APPROVED",
        "components": [
            {"type": "BODY", "text": "Hi {{1}}, following up on your question about {{2}}."}
        ],
    },
    {
        "name": "follow_up",
        "language": "te",
        "category": "UTILITY",
        "status": "APPROVED",
        "components": [
            {"type": "BODY", "text": "నమస్తే {{1}}, {{2}} గురించి మీ ప్రశ్నపై మళ్లీ సంప్రదిస్తున్నాం."}
        ],
    },
]


@dataclass
class MockMetaClient:
    """Mock integration mode: nothing leaves the server; returns fake message ids."""

    sent: list[dict[str, Any]] = field(default_factory=list)
    media: dict[str, tuple[bytes, str]] = field(default_factory=dict)

    def _record(self, **kw: Any) -> str:
        mid = f"mock.wamid.{uuid.uuid4().hex}"
        self.sent.append({"id": mid, **kw})
        log.info("meta.mock.send kind=%s to=%s", kw.get("kind"), str(kw.get("to"))[-4:])
        return mid

    def send_whatsapp_text(self, *, phone_number_id: str, token: str, to: str, text: str) -> str:
        return self._record(kind="text", phone_number_id=phone_number_id, to=to, text=text)

    def send_whatsapp_template(
        self,
        *,
        phone_number_id: str,
        token: str,
        to: str,
        template: str,
        language: str,
        components: list[dict[str, Any]] | None = None,
    ) -> str:
        return self._record(
            kind="template",
            phone_number_id=phone_number_id,
            to=to,
            template=template,
            language=language,
            components=components or [],
        )

    def get_media(self, *, media_id: str, token: str) -> tuple[bytes, str]:
        return self.media.get(media_id, (b"", "application/octet-stream"))

    def exchange_code(self, *, code: str) -> str:
        if not code:
            raise MetaError("Missing code")
        return f"mock-token-{code[-6:]}"

    def subscribe_app(self, *, waba_id: str, token: str) -> None:
        self.sent.append({"kind": "subscribe", "waba_id": waba_id})

    def register_number(self, *, phone_number_id: str, token: str, pin: str) -> None:
        self.sent.append({"kind": "register", "phone_number_id": phone_number_id})

    def phone_details(self, *, phone_number_id: str, token: str) -> dict[str, str]:
        return {"display_phone_number": "+1 555-010-0000", "verified_name": "Mock Shop"}

    def list_templates(self, *, waba_id: str, token: str) -> list[dict[str, Any]]:
        return MOCK_TEMPLATES


class HttpMetaClient:
    def __init__(
        self,
        graph_version: str,
        app_id: str = "",
        app_secret: str = "",
        client: httpx2.Client | None = None,
    ) -> None:
        self._base = f"https://graph.facebook.com/{graph_version}"
        self._app_id, self._app_secret = app_id, app_secret
        self._client = client or httpx2.Client(timeout=20)

    def _get(
        self, path: str, token: str | None, params: dict[str, str] | None = None
    ) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        try:
            r = self._client.get(f"{self._base}{path}", params=params, headers=headers)
        except httpx2.HTTPError as exc:
            raise MetaError("Couldn't reach Meta") from exc
        data = r.json() if r.content else {}
        if r.status_code >= 400:
            message = (data.get("error") or {}).get("message") or f"Meta error {r.status_code}"
            log.warning("meta.error path=%s status=%s message=%s", path, r.status_code, message)
            raise MetaError(message)
        return data

    def exchange_code(self, *, code: str) -> str:
        """Embedded Signup: swap the code from FB.login for a business integration token."""
        data = self._get(
            "/oauth/access_token",
            None,
            {"client_id": self._app_id, "client_secret": self._app_secret, "code": code},
        )
        return str(data["access_token"])

    def subscribe_app(self, *, waba_id: str, token: str) -> None:
        self._post(f"/{waba_id}/subscribed_apps", token, {})

    def register_number(self, *, phone_number_id: str, token: str, pin: str) -> None:
        self._post(
            f"/{phone_number_id}/register", token, {"messaging_product": "whatsapp", "pin": pin}
        )

    def phone_details(self, *, phone_number_id: str, token: str) -> dict[str, str]:
        data = self._get(
            f"/{phone_number_id}", token, {"fields": "display_phone_number,verified_name"}
        )
        return {
            k: str(v) for k, v in data.items() if k in ("display_phone_number", "verified_name")
        }

    def list_templates(self, *, waba_id: str, token: str) -> list[dict[str, Any]]:
        data = self._get(
            f"/{waba_id}/message_templates",
            token,
            {"fields": "name,language,category,status,components", "limit": "200"},
        )
        return list(data.get("data") or [])

    def _post(self, path: str, token: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            r = self._client.post(
                f"{self._base}{path}", json=body, headers={"Authorization": f"Bearer {token}"}
            )
        except httpx2.HTTPError as exc:
            raise MetaError("Couldn't reach Meta") from exc
        data = r.json() if r.content else {}
        if r.status_code >= 400:
            message = (data.get("error") or {}).get("message") or f"Meta error {r.status_code}"
            log.warning("meta.error path=%s status=%s message=%s", path, r.status_code, message)
            raise MetaError(message)
        return data

    def _send(self, phone_number_id: str, token: str, body: dict[str, Any]) -> str:
        data = self._post(
            f"/{phone_number_id}/messages", token, {"messaging_product": "whatsapp", **body}
        )
        return str(data["messages"][0]["id"])

    def send_whatsapp_text(self, *, phone_number_id: str, token: str, to: str, text: str) -> str:
        return self._send(
            phone_number_id, token, {"to": to, "type": "text", "text": {"body": text}}
        )

    def send_whatsapp_template(
        self,
        *,
        phone_number_id: str,
        token: str,
        to: str,
        template: str,
        language: str,
        components: list[dict[str, Any]] | None = None,
    ) -> str:
        tpl: dict[str, Any] = {"name": template, "language": {"code": language}}
        if components:
            tpl["components"] = components
        return self._send(phone_number_id, token, {"to": to, "type": "template", "template": tpl})

    def get_media(self, *, media_id: str, token: str) -> tuple[bytes, str]:
        headers = {"Authorization": f"Bearer {token}"}
        try:
            meta = self._client.get(f"{self._base}/{media_id}", headers=headers).json()
            r = self._client.get(meta["url"], headers=headers)  # the URL expires in minutes
        except (httpx2.HTTPError, KeyError) as exc:
            raise MetaError("Couldn't download media") from exc
        return r.content, meta.get("mime_type") or r.headers.get(
            "content-type", "application/octet-stream"
        )
