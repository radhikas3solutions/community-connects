# AskMitra: working agreement for Claude

Brief: "AI Community Marketplace & Business Hub Enhancement" (2026-12-02). Phase 0 (assessment) is
done; **do not implement Phase 1 or later without the owner's approval of that phase.** Plan and
status: `docs/IMPLEMENTATION_ROADMAP.md`, `docs/IMPLEMENTATION_STATUS.md`.

AskMitra.ai (S3 Solutions LLC). *Buy. Sell. Rent. Give. Connect.* Hyperlocal community
marketplace for Northern Virginia with Indian and Telugu focus. Start with `docs/CURRENT_ARCHITECTURE.md`.

## Architecture constraints (approved)

- Frontend: Next.js 16 App Router in `frontend/`, deployed by Vercel. Read
  `frontend/AGENTS.md` and `node_modules/next/dist/docs/` before using Next APIs.
- Backend: FastAPI + SQLAlchemy 2 + Alembic in `backend/`, deployed to Fly.io (`askmitra-api`, `iad`).
- Database, auth, files: Supabase (Postgres + PostGIS, Auth, private Storage with signed URLs).
- AI: Anthropic Claude via `backend/app/services/ai_*.py`.
- Do not migrate to AWS, replace Supabase, or add a new frontend/backend framework or UI library
  without explicit approval.

## Security requirements

- The API connects as the database owner, so RLS does not protect it: check ownership, shop
  membership/permissions, participants and staff roles explicitly in every endpoint.
- Keep RLS enabled on every table (deny-all for `anon`/`authenticated` unless a policy is
  deliberately added); CI must fail if a table lacks RLS.
- Business data is tenant-scoped by `vendor_id`; AI tools take the business id from the session,
  never from model output. No arbitrary SQL from AI.
- Private files (rental condition reports, verification documents, business records) never share
  a bucket or path with public listing photos; serve them with short-lived signed URLs after an
  authorisation check.
- Money: integer cents + currency; GMV is not platform revenue. No raw card data, no escrow, no
  direct charity fundraising, no live payments without explicit approval.

## Database migration rules

- Alembic only; one migration per change; additive first (expand → migrate → contract).
- Every migration has a working `downgrade()`; CI runs `downgrade base` → `upgrade head`.
- Data-moving migrations: idempotent, batch-safe, tested on staging with a backup first.
- Use constraints for invariants (exclusion constraints for rental overlaps, `CHECK` for
  non-negative stock, partial unique indexes for single active reservations).

## Coding standards

- Extend existing tables and modules; never duplicate a listing/business table per feature.
- Schema changes only through Alembic migrations: additive, reversible (`downgrade()`), tested by
  CI's down/up run. Money in integer cents. Enums as `str_enum`.
- The API connects as the database owner: every endpoint must check ownership/role explicitly, and
  every new endpoint needs a cross-user isolation test.
- Every user-facing string in English **and** Telugu (`frontend/src/i18n/dictionaries.ts`).
- Reuse `components/ui`, `ListingCard`, `CategoryGrid`, `ScrollRow`; style with the tokens in `globals.css`.
- Backend style: `ruff check` and `ruff format` (line length 100). Frontend: `eslint`, `tsc`.
- AI output is always reviewed by the user before publishing; never invent businesses, prices,
  ratings or contact details.

## Testing requirements

- Backend: `docker compose exec api pytest -q` (all must pass) and ruff.
- Frontend: `docker compose exec web npm run lint` and `npm run typecheck`.
- Browser tests: run like CI (production build). Locally, the Next dev server blocks
  cross-origin dev resources, so a containerised Playwright run against `next dev` fails.
- Check UI changes in the preview at phone (375 px) and desktop widths.

## Deployment restrictions

- Pushing to `main` currently deploys the API automatically after CI (and Vercel deploys the
  frontend). Until an approval gate exists, push to `main` **only when the owner explicitly asks**.
- Enhancement-brief work (Phase 1 onward): use a feature branch, test on staging/preview, and get
  explicit approval before production.
- Never run migrations, data fixes or tests against production data.
- Never put secrets in Git, `CLAUDE.md`, `fly.toml` or `NEXT_PUBLIC_*` variables. Backend secrets
  are Fly secrets; never print their values.
