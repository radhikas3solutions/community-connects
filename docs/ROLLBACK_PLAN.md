# Rollback plan

## Backend (Fly.io)

1. Find the last good release: `fly releases -a askmitra-api --image` (images carry the Git SHA).
2. Roll back: `fly deploy -a askmitra-api --image registry.fly.io/askmitra-api:<previous tag>`.
   The `release_command` runs `alembic upgrade head`, which is a no-op for an older image.
3. Verify: `curl https://api.askmitra.ai/health` and `/health/ready`.

Migrations are written to be **additive** (new tables/columns, constraints that existing data
already satisfies), so an older image keeps working against a newer schema. Do not run
`alembic downgrade` against production unless a migration itself is broken; if needed, take a
backup first and downgrade exactly one revision.

## Database (Supabase)

- Before any migration that changes or moves data (like `0014`, which moved saree listings), take a
  backup or confirm the latest daily backup / point-in-time recovery window in the Supabase
  dashboard (**unverified**: plan and PITR availability).
- Data-moving migrations must have a working `downgrade()` (tested in CI) and be idempotent.
- Restore drill (Phase 6): restore the latest backup into the staging project and run the test suite.

## Frontend (Vercel)

- In the Vercel dashboard, promote the previous production deployment ("Instant Rollback").
- The PWA service worker may serve cached pages; bump its cache version if a bad page was cached.

## Feature flags

New risky features (payments, rentals, charity, inbox) ship behind settings or a `feature_flags`
table so they can be switched off without a deploy.
