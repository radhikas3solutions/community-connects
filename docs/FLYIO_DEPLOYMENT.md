# Fly.io deployment (backend)

Verified from `backend/fly.toml`, `backend/Dockerfile`, `.github/workflows/deploy-api.yml` and
`fly releases -a askmitra-api`.

## Today

| Item | Value |
|---|---|
| App | `askmitra-api`, primary region `iad` (Ashburn, next to Supabase us-east-1) |
| Processes | `app` (uvicorn, public HTTP, health check `GET /health` every 15 s) and `worker` (`python -m app.worker`, no port) |
| Machines | 512 MB shared CPU; `min_machines_running = 1`, auto stop/start |
| Migrations | `release_command = "alembic upgrade head"` runs once per deploy, before new machines start |
| Image | `python:3.12-slim`, non-root `appuser`, production deps only (`INSTALL_DEV=false`) |
| Secrets | `fly secrets set` (DATABASE_URL, SUPABASE_*, ANTHROPIC_API_KEY, CORS_ORIGINS, Stripe, Meta, encryption keys). Never in `fly.toml` or Git |
| Trigger | `deploy-api.yml`: after CI succeeds on `main`, `flyctl deploy --remote-only` with `FLY_API_TOKEN` |
| History | Releases are tagged with the Git SHA (image label `GH_SHA`) |

## Database connection

`DATABASE_URL` uses the direct Postgres connection (`db.<ref>.supabase.co:5432`, `sslmode=require`)
per `docs/DEPLOY.md`. With two processes and small machines this is fine; when machines scale out,
switch to the Supavisor session pooler (port 5432 on the pooler host) and keep SQLAlchemy's pool
small (`pool_size` ≈ 5) to stay under the connection limit. **Unverified:** the actual secret value.

## Proposed changes

1. **Approval gate**: put the deploy job in a GitHub Environment `production` with required
   reviewers, so nothing reaches production without an explicit approval.
2. **Staging app**: `askmitra-api-staging` (same image, `ENVIRONMENT=staging`, staging Supabase,
   `META_MODE=mock`, Stripe test keys), deployed automatically from feature branches or `main`.
3. **Migration safety**: keep migrations additive (expand → migrate → contract). Destructive steps
   only in a later release after the code no longer uses the old column.
4. **Worker reliability**: jobs already persist in Postgres. Add a Fly health check for the worker
   (heartbeat row or `/health` sidecar) once reminders and notifications depend on it.

## Rollback

See `ROLLBACK_PLAN.md`. Short version: `fly releases -a askmitra-api` → `fly deploy --image
<previous image>`; migrations are additive so the previous image keeps working.
