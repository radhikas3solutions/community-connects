"""Row Level Security: every application table has it on, and other roles see nothing.

The API connects as the tables' owner (which bypasses RLS). These tests guard Supabase's public
roles: if a table is ever granted to them by mistake, RLS with no policies still denies access.
"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.session import get_engine
from tests.conftest import auth_header, make_token

pytestmark = pytest.mark.db

PLATFORM_TABLES = {"spatial_ref_sys"}  # PostGIS's, not ours


def test_every_table_has_rls(migrated_db: None) -> None:
    with get_engine().connect() as conn:
        rows = conn.execute(
            text(
                "SELECT c.relname, c.relrowsecurity FROM pg_class c "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')"
            )
        ).all()
    tables = {name: rls for name, rls in rows if name not in PLATFORM_TABLES}
    assert "profiles" in tables  # the query sees our tables
    missing = sorted(name for name, rls in tables.items() if not rls)
    assert missing == [], f"Enable ROW LEVEL SECURITY in a migration for: {missing}"


def test_a_role_granted_access_by_mistake_still_sees_nothing(db_client: TestClient) -> None:
    headers = auth_header(make_token(uuid.uuid4()))
    assert db_client.get("/api/v1/me", headers=headers).status_code == 200  # creates a profile

    role = f"rls_probe_{uuid.uuid4().hex[:8]}"
    with get_engine().begin() as conn:
        owner_count = conn.execute(text("SELECT count(*) FROM profiles")).scalar_one()
        conn.execute(text(f"CREATE ROLE {role} NOLOGIN"))
        try:
            conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {role}"))
            conn.execute(text(f"GRANT SELECT ON profiles TO {role}"))  # the mistake
            conn.execute(text(f"SET LOCAL ROLE {role}"))
            probe_count = conn.execute(text("SELECT count(*) FROM profiles")).scalar_one()
            conn.execute(text("RESET ROLE"))
        finally:
            conn.execute(text(f"DROP OWNED BY {role}"))
            conn.execute(text(f"DROP ROLE {role}"))
    assert owner_count >= 1
    assert probe_count == 0
