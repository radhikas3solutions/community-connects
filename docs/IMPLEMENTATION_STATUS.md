# Implementation status

| Date | Item | Status |
|---|---|---|
| 2026-12-02 | Phase 0 audit (brief v1), then extended for brief v2 (Business Hub): `GAP_ANALYSIS`, `COMPETITIVE_ANALYSIS`, `BUSINESS_HUB_PRD`, `API_SPECIFICATION`, `UI_SCREEN_INVENTORY`, `AI_ARCHITECTURE`, `CHANNEL_INTEGRATION_FRAMEWORK`, roadmap Phases 0–7 | Done, awaiting review |
| 2026-12-02 | Before Phase 0, shipped to production on `main`: Etsy-style restyle, search bar + Donate/Rent/Sell/Buy homepage, `rent` listing type (0013), Event Decor categories (0012), Instagram-only shops, Ask Mitra cross-category fallback, restaurants only when asked, near-you ZIP fallback, newest-15 homepage, Clothing & Sarees subcategories (0014) | Live |
| 2026-12-02 | **Sprint 0** on branch `sprint-0-1-messaging`: migration 0015 (RLS on every table) + `tests/test_rls.py`; production deploy job in the `production` GitHub environment; `fly.staging.toml` + "Deploy API (staging)" workflow; `docs/STAGING_SETUP.md` | Done in code; owner steps pending (staging Supabase, Fly staging app, Vercel preview env, environment reviewers) |
| 2026-12-02 | **Sprint 1** on the same branch: chats with posters and shops, notifications (merged, one email per burst), shop team permissions + invitations, reserved listings (migration 0016); `/messages`, `/notifications`, `/vendor/team`, message boxes, header badges; EN + TE | Done; 221 backend tests, 40 browser tests, lint and types pass. Not merged, not deployed |
| 2026-12-03 | Sprint 0 + 1 merged (PR #8) and deployed; signed-in messaging verified by the owner on askmitra.ai | Live |
| 2026-12-03 | **Phase 1a** (branch `phase-1-business-hub`): category details: `category_attributes` (migration 0017, 48 fields EN/TE), cleaned values on listings and products, AI fills visible details, edit form + listing page | Done, not merged |
| 2026-12-03 | **Phase 1b**: listing quality score (`GET /listings/{id}/quality`, edit-page panel) | Done, not merged |
| 2026-12-03 | **Phase 1c**: product variants (migration 0018): options by category fields, SKU unique per shop, price/cost/stock per option, generate combinations, editor on the shop item page, options on the public item page; product detail fields in the item form | Done, not merged |
| 2026-12-03 | **Phase 1d**: AI Listing Studio for shops (`POST /ai/draft-product`, no migration): photos + note → draft shop item with EN/TE text, details and photos; prices only when the owner states them; suggested sizes/colours prefilled in the options editor for review; PRODUCTS permission, rate limit `draft_product` | Done, not merged |
| 2026-12-03 | **Phase 1e**: Business Hub overview (`GET /vendors/{id}/hub`, no migration): real catalogue/message/storefront counts, rule-based tips in priority order linking to the record, sales/rental income/profit shown as "not tracked yet", sections limited by staff permissions; shop switcher (cookie preference, API still checks membership); `/hub` → `/vendor` | Done, not merged |
| 2026-12-03 | **Phase 1f**: storefront upgrades (migration 0019): opening hours + note (editor in shop settings, weekly table with today on the shop page), follow/unfollow shops (`PUT/DELETE /vendors/{id}/follow`, `GET /vendors/following`) with merged in-app alerts when a followed shop publishes an item (no email), items grouped by kind (products, services, menu…), QR code (`GET /vendors/{slug}/qr.svg`, new dependency `segno`), `/business/{slug}` → shop page | Done, not merged |
| — | Phase 1g: unified catalogue | Not started |
| — | Phases 2–7 | Not started |

## Sprint 0 + 1: changed files

Backend: migrations `0015_enable_rls`, `0016_chats_notifications_team`; models `chat.py`,
`notification.py`, `vendor.py` (permissions, invitations), `enums.py`; routes `chats.py`,
`notifications.py`, `team.py`, `vendors.py`, `billing.py`, `inbox.py`, `listings.py`; service
`notify.py`; tests `test_rls.py`, `test_chats_db.py`, `test_team_db.py`, `test_inbox_db.py`.
Frontend: `components/MessageBox.tsx`, `components/Header.tsx`, `app/messages/*`,
`app/notifications/*`, `app/vendor/team/*`, `app/listings/[id]/*`, `app/marketplace/[slug]/page.tsx`,
`VendorNav.tsx`, `lib/api.ts`, `lib/types.ts`, `i18n/dictionaries.ts`, `e2e/foundation.spec.ts`.
CI/infra: `.github/workflows/deploy-api.yml`, `.github/workflows/deploy-api-staging.yml`,
`backend/fly.staging.toml`.

## Known limitations

- Signed-in screens (messages, team) were verified by API tests, not in a browser: local sign-in
  doesn't work until `.env` points at a working (staging) Supabase project.
- Messages refresh every 15 s while open (no live push yet).
- No photos in chats; no block/report button yet (Phase 1 moderation).
- Shop chats and the older one-shot inquiries both exist; inquiries remain for order and catering
  requests.

## Rollback for Sprint 0 + 1

Migrations 0015–0016 are additive. Roll back the API image (`ROLLBACK_PLAN.md`); if the schema
itself must go, `alembic downgrade 0014` (reserved listings revert to active; chats,
notifications and invitations are dropped).

Update this table at the end of every sprint.
