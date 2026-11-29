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


class HttpMetaClient:
    def __init__(self, graph_version: str, client: httpx2.Client | None = None) -> None:
        self._base = f"https://graph.facebook.com/{graph_version}"
        self._client = client or httpx2.Client(timeout=20)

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
