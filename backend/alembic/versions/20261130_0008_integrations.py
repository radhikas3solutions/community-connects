"""Integration plumbing: webhook_events (idempotency), jobs (background queue), consent_events

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _check(name: str, column: str, values: list[str]) -> sa.CheckConstraint:
    return sa.CheckConstraint(
        f"{column} IN ({', '.join(repr(v) for v in values)})", name=op.f(name)
    )


def _now(name: str, **kw: object) -> sa.Column:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, **kw
    )  # type: ignore[arg-type]


def upgrade() -> None:
    op.create_table(
        "webhook_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("event_key", sa.String(255), nullable=False),
        sa.Column("channel", sa.String(32)),
        sa.Column("kind", sa.String(32)),
        sa.Column("account_id", sa.String(64)),
        sa.Column("payload", postgresql.JSONB),
        sa.Column("status", sa.String(32), server_default="received", nullable=False),
        sa.Column("error", sa.Text),
        _now("received_at"),
        sa.Column("processed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("provider", "event_key", name="uq_webhook_events_provider_key"),
        _check(
            "ck_webhook_events_webhook_status",
            "status",
            ["received", "processed", "ignored", "failed"],
        ),
    )
    op.create_index("ix_webhook_events_received_at", "webhook_events", ["received_at"])

    op.create_table(
        "jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("kind", sa.String(64), nullable=False),
        sa.Column("payload", postgresql.JSONB, server_default="{}", nullable=False),
        sa.Column("status", sa.String(32), server_default="queued", nullable=False),
        _now("run_at"),
        sa.Column("attempts", sa.Integer, server_default="0", nullable=False),
        sa.Column("max_attempts", sa.Integer, server_default="5", nullable=False),
        sa.Column("last_error", sa.Text),
        sa.Column("locked_by", sa.String(64)),
        sa.Column("locked_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("dedupe_key", sa.String(255)),
        _now("created_at"),
        _now("updated_at"),
        sa.UniqueConstraint("dedupe_key", name="uq_jobs_dedupe_key"),
        _check("ck_jobs_job_status", "status", ["queued", "running", "done", "dead"]),
    )
    op.create_index("ix_jobs_ready", "jobs", ["status", "run_at"])

    op.create_table(
        "consent_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("subject_type", sa.String(32), nullable=False),
        sa.Column("subject_id", sa.String(128), nullable=False),
        sa.Column("scope", sa.String(64), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("actor_profile_id", postgresql.UUID(as_uuid=True)),
        sa.Column("method", sa.String(64), nullable=False),
        sa.Column("evidence", postgresql.JSONB),
        _now("created_at"),
        sa.ForeignKeyConstraint(
            ["actor_profile_id"],
            ["profiles.id"],
            ondelete="SET NULL",
            name="fk_consent_events_actor_profile_id_profiles",
        ),
        _check("ck_consent_events_consent_action", "action", ["granted", "withdrawn"]),
    )
    op.create_index("ix_consent_events_subject", "consent_events", ["subject_type", "subject_id"])


def downgrade() -> None:
    op.drop_table("consent_events")
    op.drop_table("jobs")
    op.drop_table("webhook_events")
