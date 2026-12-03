# Test plan

## Existing automated tests (verified)

| Suite | Runs where | Scope |
|---|---|---|
| Backend `pytest` (211 tests, 28 files) | CI job `api` against PostGIS 16; locally `docker compose exec api pytest -q` | Auth, listings, AI drafts (fake drafter), directory, imports, shops, billing (fake Stripe), inbox and webhooks (mock Meta), near-me, Ask Mitra (fake agent), schemas |
| Migrations | CI: `alembic downgrade base && alembic upgrade head` | Every migration reversible |
| Lint | `ruff check`, `ruff format --check`; `eslint`, `tsc --noEmit` | Style and types |
| Browser `playwright` (19 tests × desktop + mobile) | CI job `web`, production build, API offline | Pages render, navigation, sign-in gates, 404s, language toggle |

Note: Playwright against the local **dev** server from another container fails because Next.js
blocks cross-origin dev resources; run e2e like CI (production build) or add
`allowedDevOrigins` for local runs.

## Required additions per phase

| Area | Tests |
|---|---|
| Security (Sprint 1) | CI check that every `public` table has RLS enabled; cross-user isolation for every new endpoint (user A cannot read/write user B's conversations, offers, bookings, requests) |
| Messaging (Sprint 1) | Start conversation once per (listing, buyer); poster and buyer only; owner cannot message themself; notifications created; email sent via fake mailer; rate limit |
| Classifieds (Phase 1) | New/used filters, offers accept/counter/decline, reservation blocks other offers, renew/expiry job, favourites, saved searches |
| Multi-option listings | Sale confirmation disables donation/rental options in one transaction; concurrent confirmations (two sessions) → exactly one succeeds |
| Rentals (Phase 2) | Price calculation per period; overlapping confirmed bookings rejected by the exclusion constraint under concurrency; extensions; overdue job; condition report files private to participants |
| Donations (Phase 3) | One active reservation; recipient hidden publicly; no fees |
| Charity (Phase 3) | Badge only after staff verification; organisation documents private; external links only |
| Business (Phase 4) | Claims approval; members vs non-members; staff permissions |
| AI | Drafts and search with fakes (no network); prompt-level tests that tools only return real ids |
| Frontend | Each new page in EN and TE; mobile 375 px; sign-in redirects keep query strings |
| Payments (Phase 5) | Webhook signature, idempotency, test mode only |

## Environments

- Unit/integration: local Docker and CI (ephemeral PostGIS).
- Pre-release: staging Supabase + Fly staging + Vercel preview (to be created).
- Never run tests or data fixes against production.
