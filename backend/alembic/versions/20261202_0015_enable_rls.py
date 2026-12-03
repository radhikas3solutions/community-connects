"""Row Level Security on every application table (deny by default)

The API connects as the tables' owner, and owners bypass RLS, so the API is unaffected. Supabase's
public roles (`anon`, `authenticated`) reach tables through the Data API; with RLS on and no
policies they can read and write nothing, even if a GRANT is ever added by mistake.

PostGIS's `spatial_ref_sys` belongs to the platform, not to us, and is left alone.
`tests/test_rls.py` fails if a future table is created without RLS.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-02
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Every table in `public` that this database user owns, except PostGIS's reference table.
_LOOP = """
DO $$
DECLARE t record;
BEGIN
  FOR t IN
    SELECT tablename FROM pg_tables
    WHERE schemaname = 'public'
      AND tableowner = current_user
      AND tablename <> 'spatial_ref_sys'
  LOOP
    EXECUTE format('ALTER TABLE public.%I {action} ROW LEVEL SECURITY', t.tablename);
  END LOOP;
END $$;
"""


def upgrade() -> None:
    op.execute(_LOOP.replace("{action}", "ENABLE"))


def downgrade() -> None:
    op.execute(_LOOP.replace("{action}", "DISABLE"))
