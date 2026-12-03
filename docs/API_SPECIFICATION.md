# API specification

Base: `https://api.askmitra.ai`. All routes below are under `/api/v1` except `/health*`.
Auth: Supabase access token as `Authorization: Bearer`. Verified from `backend/app/api/routes`.

## Existing endpoints (verified)

| Area | Endpoints | Auth |
|---|---|---|
| Health | `GET /health`, `GET /health/ready` | Public |
| Profile | `GET /me`, `PATCH /me` | Signed in |
| Categories | `GET /categories?kind=` | Public (cached 300 s) |
| Classifieds | `GET /listings` (q, type, category incl. subcategories, lat/lng/radius, zip, bbox, sort), `GET /listings/mine`, `GET /listings/{id}`, `POST /listings`, `PATCH /listings/{id}`, `DELETE /listings/{id}`, `POST /listings/{id}/images`, `DELETE /listings/{id}/images/{image_id}` | Reads public; writes owner |
| AI listing | `POST /ai/draft-listing` (photos → bilingual draft) | Signed in, rate-limited |
| Ask Mitra | `POST /assistant/ask` | Signed in, rate-limited |
| Directory assistant | `POST /assistant/directory-intake` | Signed in, rate-limited |
| Directory | `GET /businesses`, `GET /businesses/mine`, `GET /businesses/review-queue`, `GET /businesses/{id}`, `POST /businesses`, `PATCH /businesses/{id}`, `POST /businesses/{id}/review`, `DELETE /businesses/{id}`, `PUT /businesses/{id}/menu`, `POST /businesses/{id}/menu/read-photos` | Reads public (contact hidden for individuals unless signed in); writes submitter/staff |
| Imports (admin) | `GET/POST /admin/import/npi`, `GET/POST /admin/import/osm` | Staff |
| Admin users | `GET /admin/users`, `PATCH /admin/users/{id}` | Admin |
| Shops | `GET /vendors`, `GET /vendors/mine`, `GET /vendors/review-queue`, `GET /vendors/{slug}`, `POST /vendors`, `PATCH /vendors/{id}`, `POST /vendors/{id}/review`, `POST /vendors/{id}/logo`, `POST /vendors/{id}/banner`, `GET /vendors/{id}/products`, `GET /vendors/{id}/inquiries` | Reads public; writes members/staff |
| Products | `GET /products`, `GET /products/{id}`, `POST` (via vendor), `PATCH /products/{id}`, `DELETE /products/{id}`, `POST /products/{id}/moderate`, `DELETE /products/{id}/images/{image_id}` | Reads public; writes members/staff |
| Inquiries | `GET /inquiries/mine`, `PATCH /inquiries/{id}` | Participants |
| Billing | `GET /billing/plans`, `GET /vendors/{id}/subscription`, `POST /vendors/{id}/billing/checkout`, `POST /vendors/{id}/billing/portal`, `PUT /vendors/{id}/plan`, `GET /vendors/{id}/boosts`, `POST /products/{id}/boost`, `POST /products/{id}/feature`, `GET /vendors/{id}/stats`, `POST /billing/webhook` (Stripe signature) | Members; webhook signed |
| Social inbox | `GET /vendors/{id}/inbox/status`, `POST …/whatsapp/connect`, `DELETE …/accounts/{id}`, `GET …/conversations`, `GET …/conversations/{id}`, `POST …/conversations/{id}/read`, `PATCH …/conversations/{id}`, `POST …/try`, `GET …/templates`, `POST …/templates/sync` | Shop members |
| Webhooks | `GET/POST /webhooks/meta` (verify token + signature), `POST /dev/meta/simulate` (staff, mock mode only) | Signed / staff |
| Map | `GET /map/pins` | Public |

## Conventions (existing, to keep)

- Versioned under `/api/v1`; FastAPI + Pydantic validation; OpenAPI at `/openapi.json`.
- Errors: `HTTPException` with `detail` as a string or `{"code", "message"}` (AI and billing
  routes already use codes). Proposal: standardise every new route on `{"code", "message",
  "fields"?}`.
- Pagination: `Page[T]` = `{items, total, limit, offset}` (`schemas/common.py`). Keep it.
- Rate limits: per-user AI limits exist (`check_ai_rate_limit`). Proposal: per-IP/per-user limits
  on writes (messages, offers, bookings).
- Authorisation: explicit checks in every route (owner, shop member, participant, staff).

## Brief's proposed endpoints, reconciled with existing routes

| Brief endpoint | Existing route it relates to | Proposal |
|---|---|---|
| `POST /ai/listings/generate` | `POST /ai/draft-listing` (photos → draft listing) | Keep the old path; add `generate` for products and text/barcode inputs, sharing the service |
| `POST /ai/listings/optimize` | — | New: returns field suggestions, never overwrites |
| `GET /listings/{id}/quality-score` | — | New; also embed `quality` in listing/product responses |
| `POST /products/bulk-import` | — | New; async job, returns a job id; `GET /jobs/{id}` for progress |
| `GET /businesses/{id}/dashboard` | `GET /vendors/{id}/stats` | Brief's "business" = today's **vendor** (shop). Add `GET /vendors/{id}/dashboard`; alias `/businesses/{id}/dashboard` only if `businesses` and `vendors` are merged (not proposed). Note `GET /businesses/*` is the **directory** today |
| `GET /inventory`, `POST /inventory/adjustments` | — | New, scoped `/vendors/{id}/inventory…` |
| `POST /channels/connect`, `POST /channels/{id}/sync`, `POST /channels/{id}/publish`, `GET /channels/{id}/sync-history` | `POST /vendors/{id}/inbox/whatsapp/connect` (messaging only) | New, scoped to a vendor; same encrypted-token pattern as the inbox |
| `POST /rentals/quote`, `POST /rentals/bookings` | — | New |
| `POST /donations` | `POST /listings` with `listing_type=free` | Keep free listings; add `POST /listings/{id}/donation-requests` and handover endpoints |
| `POST /charity/campaigns` | — | New |
| `GET /crm/leads` | `GET /vendors/{id}/inquiries` | New `…/vendors/{id}/leads`; inquiries feed leads |
| `POST /marketing/generate` | — | New |
| `GET /analytics/profitability` | `GET /vendors/{id}/stats` | New, vendor-scoped |
| `POST /ai/business-assistant` | `POST /assistant/ask` (consumer) | New, vendor-scoped tools |

## Proposed endpoint groups (not built)

| Group | Endpoints (all under `/api/v1`) |
|---|---|
| Messaging (P0) | `POST /listings/{id}/conversations`, `POST /vendors/{id}/conversations`, `GET /conversations/mine`, `GET /conversations/{id}`, `POST /conversations/{id}/messages`, `POST /conversations/{id}/read` |
| Notifications (P0) | `GET /notifications`, `POST /notifications/read` |
| Team (P0) | `GET/POST /vendors/{id}/members`, `PATCH/DELETE /vendors/{id}/members/{member_id}`, `POST /invitations/{token}/accept` |
| Catalogue (P0–P1) | `GET/POST /vendors/{id}/products`, `GET/PATCH /products/{id}`, `GET/POST /products/{id}/variants`, `GET/POST /products/{id}/offers`, `GET /categories/{slug}/attributes`, `POST /products/bulk-import` |
| Inventory (P1) | `GET /vendors/{id}/inventory`, `POST /vendors/{id}/inventory/adjustments`, `GET /vendors/{id}/inventory/movements`, `GET/POST /vendors/{id}/locations` |
| Orders (P1) | `GET/POST /vendors/{id}/orders`, `GET/PATCH /orders/{id}`, `POST /orders/{id}/refunds` (records), `GET /orders/{id}/invoice` |
| Finance (P1) | `GET/POST /vendors/{id}/expenses`, `GET /vendors/{id}/analytics/profitability`, `GET /vendors/{id}/exports/{report}.csv|.xlsx` |
| Rentals (P1) | `POST /rentals/quote`, `GET /products/{id}/availability`, `POST /rentals/bookings`, `PATCH /bookings/{id}` (approve, reject, confirm, check-out, return, extend, complete), `POST /bookings/{id}/condition-reports`, `POST /bookings/{id}/disputes` |
| Donations (P1) | `POST /listings/{id}/donation-requests`, `PATCH /donation-requests/{id}`, `POST /donation-requests/{id}/handover`, `GET/POST /wish-lists` |
| Charity (P2) | `GET/POST /charity/organizations`, `POST /charity/organizations/{id}/verification`, `GET/POST /charity/campaigns`, `POST /charity/campaigns/{id}/updates`, `POST /charity/campaigns/{id}/pledges` |
| CRM (P2) | `GET/POST /vendors/{id}/customers`, `GET/POST /vendors/{id}/leads`, `PATCH /leads/{id}`, `POST /leads/{id}/notes`, `GET/POST /vendors/{id}/follow-ups`, `POST /vendors/{id}/quotes` |
| Marketing (P2) | `POST /vendors/{id}/marketing/generate`, `GET/POST /vendors/{id}/marketing/campaigns` |
| AI (P1–P2) | `POST /ai/listings/generate`, `POST /ai/listings/optimize`, `GET /products/{id}/quality-score`, `POST /vendors/{id}/pricing/suggest`, `POST /vendors/{id}/assistant` |
| Channels (P2) | `GET /channels` (providers + capabilities), `POST /vendors/{id}/channels/connect`, `POST /channels/{id}/sync`, `POST /channels/{id}/publish`, `GET /channels/{id}/sync-history`, `POST /webhooks/channels/{provider}` |
| Community (P2) | `GET/POST /community/posts`, `POST /community/posts/{id}/comments`, `POST /community/posts/{id}/reactions`, `GET/POST /circles`, `POST /reports` |
| Plans (P2) | `GET /billing/plans` (exists; read from tables), admin `PUT /admin/plans/{id}`, entitlement checks server-side |
| Admin (P2) | `GET /admin/metrics`, `GET/POST /admin/verifications`, `POST /admin/users/{id}/suspend`, `GET /admin/audit-log`, `PUT /admin/feature-flags/{key}`, `PUT /admin/categories/{id}` |

Compatibility rule: existing paths and response fields stay; additions are optional fields or new
paths. Breaking changes need a new version prefix.
