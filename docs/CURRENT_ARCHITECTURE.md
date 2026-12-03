# Current architecture (Phase 0, verified)

Audit date: 2026-12-02, at commit `a5fadd5` on `main`. Everything here was read from the
repository, the Fly.io CLI, the public GitHub Actions API or the live site. Anything not verified
is marked **unverified**.

## Stack

| Layer | Technology (verified) | Where |
|---|---|---|
| Frontend | Next.js 16.4.6 (App Router, React Server Components), React 19.3, TypeScript, Tailwind CSS 4. No third-party component library: own `components/ui` (Button, Container) | `frontend/` on Vercel |
| Backend | FastAPI 0.163, Pydantic 2, SQLAlchemy 2.1, Alembic, GeoAlchemy2 (PostGIS), psycopg 3, httpx2 | `backend/` on Fly.io app `askmitra-api`, region `iad` |
| Database | Supabase Postgres with PostGIS. Schema owned by Alembic (15 migrations, `0001`–`0014`) | Supabase project (production ref starts `upyt…`) |
| Auth | Supabase Auth (email + password, magic link, Google). Browser holds the session (`@supabase/ssr`); the API verifies the access token via the project's JWKS (or HS secret) with audience check | `backend/app/core/security.py`, `frontend/src/lib/supabase/` |
| Files | Supabase Storage, one **private** bucket. Only the API writes (service-role key, server-side). Browsers get short-lived signed URLs | `backend/app/services/storage.py` |
| AI | Anthropic Claude (`anthropic` SDK): photo → bilingual listing, Ask Mitra search agent, directory intake assistant, menu reading | `backend/app/services/ai_*.py` |
| Maps / geo | Nominatim geocoder (ZIP/town centres, address checks), PostGIS distance search | `services/geocode.py`, `services/near_me.py` |
| Imports | OpenStreetMap (restaurants), NPI Registry (doctors, dentists) | `services/osm.py`, `services/npi.py` |
| Messaging | Meta WhatsApp Business Cloud API (Embedded Signup, webhooks, encrypted tokens), `META_MODE=mock` by default; per-shop allowlist `INBOX_ENABLED_SHOPS` | `services/meta/`, `routes/inbox.py`, `routes/webhooks.py` |
| Payments | Stripe via plain HTTPS (no SDK): vendor plan subscriptions, boosts, featured items, webhook. Enabled only when Stripe keys are set | `services/billing.py`, `routes/billing.py` |
| Email | Resend | `services/mailer.py` |
| Jobs | Postgres `jobs` table + `worker` Fly process (`python -m app.worker`): webhook processing, retention, geocode backfill | `services/jobs.py`, `fly.toml [processes]` |
| CI/CD | GitHub Actions: `ci.yml` (api: ruff, pytest on PostGIS, migrations down/up; web: lint, typecheck, Playwright). `deploy-api.yml` runs `flyctl deploy` **automatically after CI passes on `main`**. Vercel deploys the frontend from Git (**unverified**: no `vercel.json`; per `docs/DEPLOY.md`) | `.github/workflows/` |

## Diagram

```mermaid
flowchart LR
  U[Browser / installed PWA] -->|HTML, RSC| V[Vercel: Next.js 16 frontend]
  U -->|Supabase Auth session| SA[(Supabase Auth)]
  U -->|signed photo URLs| SS[(Supabase Storage\nprivate bucket)]
  V -->|server fetch, Bearer token| F[Fly.io askmitra-api\nFastAPI app process]
  U -->|client fetch, Bearer token| F
  F -->|SQLAlchemy / psycopg\nowner role| DB[(Supabase Postgres\n+ PostGIS)]
  F -->|JWKS verify| SA
  F -->|service-role key| SS
  F --> AN[Anthropic Claude]
  F --> NOM[Nominatim geocoder]
  F --> ST[Stripe]
  F --> RS[Resend email]
  META[Meta WhatsApp Cloud API] -->|signed webhooks| F
  F -->|enqueue| DB
  W[Fly.io worker process] -->|claim jobs| DB
  W --> META
  GH[GitHub Actions] -->|CI then flyctl deploy\nrelease_command: alembic upgrade head| F
```

## Request and data flow

- Pages are server components. They call the API with `SERVER_API_URL` (`API_INTERNAL_URL`) and
  cache public reads (`revalidate`, e.g. categories 300 s).
- Client components call the API from the browser with the user's Supabase access token.
- The API connects to Postgres as the schema owner, so it is the single enforcement point for
  authorisation (see `SUPABASE_SECURITY.md`).
- Photos: the API resizes and strips EXIF (Pillow), stores in the private bucket, returns signed URLs.
- Listing pickup points are rounded to ~1 km; member points are ZIP/town centres.

## Modules (as built)

| Module | Backend | Frontend routes |
|---|---|---|
| Accounts / profile | `routes/me.py`, `models/profile.py` | `/login`, `/account`, `/auth/*` |
| Classifieds (listings) | `routes/listings.py`, `routes/ai.py` | `/listings`, `/listings/[id]`, `/listings/[id]/edit`, `/sell` |
| Marketplace (shops) | `routes/vendors.py`, `routes/billing.py` | `/marketplace…`, `/vendor/*` |
| Directory | `routes/businesses.py`, `routes/assistant.py`, `routes/imports.py` | `/directory…`, `/admin/directory…` |
| Ask Mitra | `routes/ask.py`, `services/ai_search.py` | `/ask`, floating `AskWidget` |
| Social inbox | `routes/inbox.py`, `routes/webhooks.py` | `/vendor/social` |
| Map | `routes/map.py` | `/map` (not linked from navigation) |
| Admin | `routes/admin_users.py`, review queues | `/admin/*` |
| PWA | — | `/app`, `manifest.webmanifest`, `offline.html`, service worker |

## Environments

| Environment | Frontend | API | Database |
|---|---|---|---|
| Production | askmitra.ai (Vercel) | api.askmitra.ai (Fly `askmitra-api`, `iad`) | Supabase production project |
| Local | `docker compose` web (Next dev) | `docker compose` api (uvicorn --reload) | `docker compose` db (PostGIS) |
| Staging / preview | **None verified.** Vercel preview deployments may exist (unverified); there is no staging API or staging database | — | — |

Finding: the Supabase project named in the local `.env` no longer resolves in DNS (paused or
deleted), so local Supabase Auth/Storage do not work; the live site uses a different project.
