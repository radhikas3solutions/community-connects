# Database schema

Postgres on Supabase with PostGIS. Alembic owns the schema (`backend/alembic/versions`,
`0001`–`0014`); the API connects as the owner role. Primary keys: UUID (`uuid4`) for user content,
integer for `categories`. Money is stored as integer minor units (`*_cents`) plus an ISO
`currency`. Enumerations are `VARCHAR` + `CHECK` constraints (`str_enum`), evolved by migrations.

## Existing tables (verified)

| Area | Tables |
|---|---|
| People | `profiles` (id = Supabase auth user id, role, ZIP, PostGIS point, languages), `consent_events` |
| Classifieds | `listings` (type sell/buy/free/rent, status, prices, ~1 km point, `search_vector`), `listing_images` |
| Taxonomy | `categories` (kind marketplace/business/community/shop, `parent_id`) |
| Directory | `businesses` (entry kind business/individual, review status, source osm/npi, point), `menu_items` |
| Marketplace | `vendors`, `vendor_members` (owner/staff), `products`, `product_images`, `inquiries` |
| Billing | `vendor_subscriptions`, `boosts`, `stripe_events`, `vendor_views`, `product_views` |
| Social inbox | `channel_accounts` (encrypted tokens), `contacts`, `conversations`, `messages`, `message_templates` |
| Platform | `jobs` (queue), `webhook_events`, `ai_usage` (tokens, cost, outcome) |

### Entity relationships (verified)

```mermaid
erDiagram
  profiles ||--o{ listings : owns
  listings ||--o{ listing_images : has
  categories ||--o{ listings : classifies
  categories ||--o{ categories : "parent of"
  profiles ||--o{ businesses : submits
  categories ||--o{ businesses : classifies
  businesses ||--o{ menu_items : has
  businesses ||--o| vendors : "storefront for"
  categories ||--o{ vendors : classifies
  vendors ||--o{ vendor_members : has
  profiles ||--o{ vendor_members : "is"
  vendors ||--o{ products : sells
  categories ||--o{ products : classifies
  products ||--o{ product_images : has
  vendors ||--o{ inquiries : receives
  products ||--o{ inquiries : about
  profiles ||--o{ inquiries : sends
  vendors ||--o{ vendor_subscriptions : pays
  vendors ||--o{ boosts : buys
  products ||--o{ boosts : promoted
  profiles ||--o{ channel_accounts : connects
  channel_accounts ||--o{ contacts : knows
  channel_accounts ||--o{ conversations : holds
  contacts ||--o{ conversations : in
  conversations ||--o{ messages : contains
  channel_accounts ||--o{ message_templates : approved
  profiles ||--o{ ai_usage : uses
  profiles ||--o{ consent_events : records
```

Note: `channel_accounts`/`conversations` attach to a shop (`vendor_id`) as well as profiles.

## Proposed additions (not built)

Principles: extend `listings` rather than duplicate it per module; one migration per feature;
every table gets owner/participant columns the API can authorise on; RLS enabled on all tables
(see `SUPABASE_SECURITY.md`).

| Table | Purpose | Key constraints |
|---|---|---|
| `listing_conversations`, `listing_messages` *(or reuse `conversations` with a `listing_id`)* | Buyer ↔ poster messaging (P0) | Unique (listing, buyer); participants only |
| `notifications` | In-app notification centre | Index (profile_id, read_at) |
| `listing_options` | Several intentions per item: sell new/used, rent, donate | Unique (listing_id, kind); status per option |
| `category_attributes`, `listing_attributes` | Size, brand, ISBN, model… per category | Attribute keys validated against definitions |
| `offers` | Make an offer / counteroffer | Amount in cents; one open offer per buyer per listing |
| `favorites`, `saved_searches` | Saved items and alerts | Unique (profile, listing) |
| `rental_settings` | Rates by hour/day/week/month, deposit, fees, min/max period, policies | Cents; one row per rental option |
| `rental_bookings` | Requests and confirmed bookings | `period tstzrange`; `EXCLUDE USING gist (listing_id WITH =, period WITH &&) WHERE (status IN ('confirmed','checked_out'))` (needs `btree_gist`) |
| `rental_condition_reports` | Before/after photos and notes | Private storage paths only; participants + admin |
| `rental_disputes` | Disputes after return | One open dispute per booking |
| `donation_requests` | Ask for / reserve a donated item, pickup, handover | One active reservation per listing option (partial unique index) |
| `nonprofit_organizations` | Charity organisations and verification | Verification status set by staff only |
| `charity_campaigns`, `campaign_items`, `campaign_updates`, `volunteer_opportunities` | Drives and campaigns | External fundraising URL only, no funds held |
| `business_claims` | Claim an existing directory entry | One pending claim per business per profile |
| `community_posts`, `community_comments`, `reports` | Q&A, recommendations, events, abuse reports | Moderation status |
| `reviews` | After a completed rental or order | One review per party per transaction |
| `referrals` | Invite codes, refer a business | Unique code |
| `moderation_cases` | AI/human moderation queue | Polymorphic subject (type, id) |
| `feature_flags` | Runtime switches (payments, rentals, charity) | Key unique |
| `order_requests`, `product_variants` | New-product orders without payment first | Stock decrement in one transaction with `SELECT … FOR UPDATE` |

Consistency rule for multi-option items: confirming a sale or donation, or a rental overlapping
"now", runs in one transaction that locks the listing row (`SELECT … FOR UPDATE`) and sets the other
options' status, so two people can never complete incompatible options.

Reused, not duplicated: `businesses` + `vendors` (one business, one optional storefront);
`ai_usage` (as `ai_usage_logs`); `webhook_events` + `jobs` (background processing);
`consent_events` (marketing consent); `conversations`/`messages` (shape for listing chat).

## Brief v2 entities (§29) mapped to the schema

| Brief entity | Existing (verified) | Proposal |
|---|---|---|
| users, profiles | `auth.users` (Supabase) + `profiles` | Keep; add `profile_roles` only if many roles per account are needed beyond shop membership |
| businesses, business_members | `businesses` (directory) + `vendors` (storefront) + `vendor_members` | Keep both: a directory entry may have a storefront (`vendors.business_id`). Add `permissions` to `vendor_members`, `vendor_invitations` |
| categories, category_attributes | `categories` (`parent_id`) | Add `category_attributes` |
| products, product_variants, listings, listing_options, listing_media, listing_quality_scores | `products`, `product_images`, `listings`, `listing_images` | Option A: `products` master + `product_variants` + `product_offers` (replaces "listing_options"); media stays per product; quality score computed, cached in a column |
| inventory_locations, inventory_units, inventory_balances, inventory_movements, inventory_reservations, suppliers | `products.stock_qty` | All new; `inventory_movements` append-only (no UPDATE/DELETE grants), balances maintained in the same transaction with `CHECK (on_hand >= 0)` |
| sales_channels … channel_sync_errors | `webhook_events`, `jobs` | New channel tables; reuse events and jobs (`CHANNEL_INTEGRATION_FRAMEWORK.md`) |
| customers, orders, order_items, offers, payments, refunds, payouts, transaction_fees | `inquiries` (order requests) | New; payments/payouts only as records until Stripe Connect is approved |
| rental_* | — | New; `rental_bookings.period tstzrange` + `EXCLUDE USING gist (unit_id WITH =, buffered_period WITH &&)` |
| donation_*, nonprofit_*, charity_*, volunteer_opportunities | — | New |
| leads, customer_notes, conversations, messages, conversation_assignments, external_account_connections, webhook_events, follow_up_tasks | `conversations`, `messages`, `contacts`, `channel_accounts`, `webhook_events` (WhatsApp inbox) | Extend the inbox tables for AskMitra-internal conversations (listing/shop) instead of a second chat system; add `leads`, `customer_notes`, `follow_up_tasks`, assignment column |
| marketing_campaigns, marketing_assets, campaign_attribution | — | New |
| business_expenses, financial_transactions, business_reports | `boosts`, `vendor_subscriptions`, `stripe_events` (platform billing) | New business-side tables, separate from platform billing |
| subscription_plans, subscriptions, plan_entitlements | `vendor_subscriptions`; plans hard-coded in `core/plans.py` | New `subscription_plans` + `plan_entitlements`; `vendor_subscriptions` stays |
| ai_usage_logs, ai_recommendations | `ai_usage` | Keep `ai_usage`; add `ai_recommendations` |
| moderation_cases, audit_logs, notifications, feature_flags | — (review statuses live on each record) | New |
