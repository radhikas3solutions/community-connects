# Supabase security assessment (Phase 0)

## How the system is secured today (verified)

- **The API is the only way to read or write data.** The backend connects to Postgres as the
  schema owner, so Postgres-level policies do not apply to it. Every authorisation decision is
  made in FastAPI code: owner checks (`_get_owned`), role guards (`require_roles`, `require_staff`),
  shop membership checks, and participant checks on inquiries and inbox conversations.
- **Tokens are verified properly.** `core/security.py` verifies Supabase access tokens against
  the project JWKS (asymmetric) or the HS secret, checking signature, expiry and audience.
- **Privileged keys stay on the server.** The Supabase service-role key, Anthropic, Stripe, Meta and
  encryption keys are backend settings (Fly secrets). The frontend only reads
  `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` (a publishable key),
  `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_SITE_URL` and the server-only `API_INTERNAL_URL`.
- **Storage is private.** One private bucket; only the API writes; browsers get signed URLs with a
  TTL. Photos are re-encoded (EXIF stripped).
- **Sensitive integration data is encrypted.** WhatsApp access tokens and PINs are encrypted at rest
  (`encryption_keys`, `core/crypto.py`).
- **Webhooks are verified.** Meta webhooks are signature-checked; Stripe webhooks are
  signature-checked and de-duplicated (`stripe_events`).
- **Privacy defaults.** Listing points are rounded to ~1 km. Individuals' contact details in the
  directory are shown to signed-in members only.

## Live check (2026-12-02, read-only)

A request to the production Supabase Data API with the site's public key (headers only, no data
returned) got `permission denied for table …` for `categories`, `profiles`, `listings`,
`channel_accounts` and `messages`. **No table is readable through the Data API today**, because
the public roles hold no grants on the Alembic-created tables. The `authenticated` role was not
tested (that needs a user token); it is expected to behave the same.

## Findings

| # | Severity | Finding | Recommendation |
|---|---|---|---|
| S1 | High (latent) | **No Row Level Security on any table.** No migration enables RLS or creates policies. Safety currently relies only on the public roles having no grants. A single `GRANT`, a dashboard change or a future Supabase default would expose everything, including `profiles` and `messages` | One migration: `ALTER TABLE … ENABLE ROW LEVEL SECURITY` on every table, with no policies (deny-all for `anon` and `authenticated`). The API is the owner and keeps working. Add a CI test that fails if any public table lacks RLS |
| S2 | Medium | No staging environment; migrations and data changes are first run against production | Create a staging Supabase project (or branch) and a Fly staging app before Phase 1 schema work |
| S3 | Medium | `main` auto-deploys the API after CI (`deploy-api.yml`), and Alembic `release_command` migrates production automatically | Require approval: GitHub Environment `production` with required reviewers on the deploy job |
| S4 | Low | Local `.env` points at a Supabase project that no longer resolves; local sign-in and uploads cannot work, which pushes testing towards production | Point local `.env` at the staging project |
| S5 | Low | No general per-IP API rate limit (AI endpoints are rate-limited per user) | Add a lightweight limiter on write endpoints (or Fly/Cloudflare rules) before opening messaging |
| S6 | Info | Backend uses the owner role, so new tables are only as safe as the endpoint code | Every new endpoint gets a cross-user isolation test (see `TEST_PLAN.md`) |
| S7 | Info | Private documents to come (rental condition reports, nonprofit verification) must not share the listing-photo prefix logic | Separate bucket (`private-docs`) or path prefixes with participant-checked signed URLs |

## Access boundaries for new features (to enforce in the API, mirrored in RLS if a table is ever exposed)

- Users: own profile, own listings, own drafts, own favourites/saved searches.
- Public: active listings, approved directory entries, active shops/products, approved campaigns.
- Shop members: their shop, products, inquiries, inbox.
- Rental participants: their bookings, condition reports and disputes.
- Donation participants: their requests and handovers (recipient identity hidden from the public).
- Conversation participants: their messages only.
- Staff/admin: explicit role checks per endpoint, logged in an audit trail (proposed `audit_logs`).
