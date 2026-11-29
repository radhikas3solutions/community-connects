"""Phase 1 with PostGIS: Meta webhooks (verify, signature, dedupe), jobs, retention, consent."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app.api.routes.webhooks import SimulateIn, sample_payload
from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.models import Job, WebhookEvent
from app.models.enums import ConsentAction, JobStatus, UserRole, WebhookStatus
from app.services import consent, jobs, retention
from app.services.meta.signature import sign
from tests.conftest import TEST_META_APP_SECRET, TEST_META_VERIFY_TOKEN, auth_header, make_token

pytestmark = pytest.mark.db

HOOK = "/api/v1/webhooks/meta"


def _post(client: TestClient, body: dict, secret: str = TEST_META_APP_SECRET):
    raw = json.dumps(body).encode()
    return client.post(
        HOOK,
        content=raw,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": sign(raw, secret)},
    )


def _count(model) -> int:
    with get_sessionmaker()() as db:
        return db.scalar(select(func.count()).select_from(model)) or 0


def test_verify_handshake(db_client: TestClient) -> None:
    q = {
        "hub.mode": "subscribe",
        "hub.verify_token": TEST_META_VERIFY_TOKEN,
        "hub.challenge": "12345",
    }
    r = db_client.get(HOOK, params=q)
    assert r.status_code == 200 and r.text == "12345"
    assert db_client.get(HOOK, params={**q, "hub.verify_token": "wrong"}).status_code == 403


def test_bad_or_missing_signature_is_rejected_and_not_stored(db_client: TestClient) -> None:
    body = sample_payload(SimulateIn())
    assert _post(db_client, body, secret="not-the-secret").status_code == 401
    assert db_client.post(HOOK, json=body).status_code == 401
    assert _count(WebhookEvent) == 0


def test_duplicate_delivery_is_processed_once(db_client: TestClient) -> None:
    body = sample_payload(SimulateIn(message_id="wamid.dup"))
    assert _post(db_client, body).json() == {"new": 1, "duplicate": 0}
    assert _post(db_client, body).json() == {"new": 0, "duplicate": 1}
    assert _count(WebhookEvent) == 1 and _count(Job) == 1
    with get_sessionmaker()() as db:
        assert jobs.run_once(db, "test") == 1
        ev = db.scalars(select(WebhookEvent)).one()
        assert ev.status == WebhookStatus.IGNORED and ev.processed_at is not None
        assert db.scalars(select(Job)).one().status == JobStatus.DONE


def test_batched_body_stores_each_event(db_client: TestClient) -> None:
    a = sample_payload(SimulateIn(message_id="wamid.1"))
    b = sample_payload(SimulateIn(kind="status", message_id="wamid.1"))
    a["entry"][0]["changes"] += b["entry"][0]["changes"]
    assert _post(db_client, a).json() == {"new": 2, "duplicate": 0}


def test_webhooks_off_without_secret(
    db_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "meta_app_secret", "")
    assert _post(db_client, sample_payload(SimulateIn())).status_code == 503


def test_simulate_is_staff_only_and_mock_only(
    db_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import uuid

    user_id, staff_id = uuid.uuid4(), uuid.uuid4()
    user, staff = auth_header(make_token(user_id)), auth_header(make_token(staff_id))
    assert db_client.get("/api/v1/me", headers=staff).status_code == 200
    from app.models import Profile

    with get_sessionmaker()() as db:
        db.execute(update(Profile).where(Profile.id == staff_id).values(role=UserRole.MODERATOR))
        db.commit()
    url = "/api/v1/dev/meta/simulate"
    assert db_client.post(url, json={"kind": "image"}, headers=user).status_code == 403
    assert db_client.post(url, json={"kind": "image"}, headers=staff).json() == {
        "new": 1,
        "duplicate": 0,
    }
    monkeypatch.setattr(get_settings(), "meta_mode", "live")
    assert db_client.post(url, json={"kind": "image"}, headers=staff).status_code == 404


def test_job_retry_backoff_and_dead_letter(db_client: TestClient) -> None:
    calls = []

    @jobs.handler("test.flaky")
    def flaky(db, payload):  # noqa: ANN001
        calls.append(payload)
        raise RuntimeError("boom")

    with get_sessionmaker()() as db:
        jobs.enqueue(db, "test.flaky", {"n": 1}, max_attempts=2)
        db.commit()
        assert jobs.run_once(db, "w") == 1
        job = db.scalars(select(Job)).one()
        assert (
            job.status == JobStatus.QUEUED
            and job.attempts == 1
            and "boom" in (job.last_error or "")
        )
        assert job.run_at > datetime.now(UTC)  # backed off
        assert jobs.run_once(db, "w") == 0  # not ready yet
        db.execute(update(Job).values(run_at=datetime.now(UTC) - timedelta(seconds=1)))
        db.commit()
        assert jobs.run_once(db, "w") == 1
        db.expire_all()
        job = db.scalars(select(Job)).one()
        assert job.status == JobStatus.DEAD and job.attempts == 2
    assert len(calls) == 2
    jobs.HANDLERS.pop("test.flaky")


def test_dedupe_key_and_unknown_kind(db_client: TestClient) -> None:
    with get_sessionmaker()() as db:
        assert jobs.enqueue(db, "nope", dedupe_key="k1") is not None
        assert jobs.enqueue(db, "nope", dedupe_key="k1") is None
        db.commit()
        jobs.run_once(db, "w")
        job = db.scalars(select(Job)).one()
        assert job.status == JobStatus.QUEUED and "No handler" in (job.last_error or "")


def test_retention_clears_old_payloads_and_jobs(db_client: TestClient) -> None:
    _post(db_client, sample_payload(SimulateIn(message_id="wamid.old")))
    _post(db_client, sample_payload(SimulateIn(message_id="wamid.new")))
    long_ago = datetime.now(UTC) - timedelta(days=40)
    with get_sessionmaker()() as db:
        db.execute(
            update(WebhookEvent)
            .where(WebhookEvent.event_key == "wa:msg:wamid.old")
            .values(received_at=long_ago)
        )
        db.execute(update(Job).values(status=JobStatus.DONE, finished_at=long_ago))
        db.commit()
        counts = retention.purge(db, get_settings())
        assert counts == {
            "webhook_payloads_cleared": 1,
            "done_jobs_deleted": 2,
            "dead_jobs_deleted": 0,
        }
        payloads = dict(db.execute(select(WebhookEvent.event_key, WebhookEvent.payload)).all())
        assert payloads["wa:msg:wamid.old"] is None and payloads["wa:msg:wamid.new"] is not None
    # The cleared row still dedupes a late retry.
    assert (
        _post(db_client, sample_payload(SimulateIn(message_id="wamid.old"))).json()["duplicate"]
        == 1
    )


def test_consent_log_latest_wins(db_client: TestClient) -> None:
    subject = consent.phone_subject("+1 (703) 555-0142")
    assert "703" not in subject and len(subject) == 64
    with get_sessionmaker()() as db:
        kw = {"subject_type": "phone", "subject_id": subject, "scope": "referral_bot"}
        assert not consent.current(db, **kw)
        consent.record(db, **kw, action=ConsentAction.GRANTED, method="whatsapp_reply")
        db.commit()
        assert consent.current(db, **kw)
        consent.record(db, **kw, action=ConsentAction.WITHDRAWN, method="whatsapp_reply")
        db.commit()
        assert not consent.current(db, **kw)
