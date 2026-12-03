# Business Hub PRD (and Consumer Hub)

Source: "AI Community Marketplace & Business Hub Enhancement" brief (2026-12-02, sections 1–40).
✅ built · 🟡 partly · ⬜ not built. Benchmarks: `COMPETITIVE_ANALYSIS.md`. Gaps with priority and
complexity: `GAP_ANALYSIS.md`.

## Product shape

One account, one database, one messaging and notification system, one AI layer, two experiences:

- **Consumer Hub** (public site): shop new, buy used, sell, rent, lend, donate, request, charity,
  directory, services, events, community, Ask Mitra.
- **Business Hub** (authenticated area, grows out of today's `/vendor`): sidebar Overview, AI
  Listing Studio, Products, Inventory, Sales Channels, Orders, Rentals, Customers, Inbox, Marketing,
  Expenses, Analytics, Storefront, Subscription, Settings. Header: business selector, search,
  create listing, notifications, AI Business Assistant, profile.

Not a separate application: same Next.js app (`/hub/*` routes, `/vendor/*` redirected), same API.

## What exists to build on (verified)

| Area | Today |
|---|---|
| Business shell | `/vendor`: storefront, products, inquiries, social inbox, plan & billing |
| Tenancy | `vendors` + `vendor_members` (owner, staff); up to 3 shops per account; checks in `routes/vendors.py` |
| Platform roles | `profiles.role`: user, business, moderator, admin (one per account) |
| Catalogue | `products` (product, ad, menu item, catering package, service; price, compare-at, unit, stock qty, min order, sale mode); separate from people's `listings` |
| Inquiries | `inquiries` (question, order request, catering request) with status |
| Directory link | `vendors.business_id` → `businesses` (one business, optional storefront) |
| Plans | Free (10 items), Starter (100), Pro (unlimited, staff, stats) **hard-coded** in `core/plans.py`; Stripe subscriptions, boosts, featured |
| Analytics | Daily shop and item views, inquiry counts |
| AI | Listing drafts (classifieds), menu reading, directory intake, Ask Mitra |

## Requirements by brief section

| § | Requirement | Status | Notes |
|---|---|---|---|
| 5 | Many roles per account; business employees with per-area permissions | 🟡 | Add permissions to `vendor_members`, invitations |
| 6 | Dashboard metrics and charts from real data; AI recommendations linking to records | 🟡 | Views + inquiries only; money metrics need orders/bookings/expenses |
| 7 | AI Listing Studio (photo, text, barcode/ISBN, CSV/Excel, imports, screenshots); image tools | 🟡 | Photo → listing exists for classifieds |
| 8 | Quality score 0–100 with components and AI improvement | ⬜ | |
| 9 | Unified catalogue: product master + offers | ⬜ | **Decision below** |
| 10 | Category tree from the brief, admin-configurable, prohibited items | 🟡 | One subcategory level; seeded by migration |
| 11 | Variants with SKU, barcode, cost, prices, qty | ⬜ | |
| 12 | Inventory ledger, reservations, locations, serialized units | ⬜ | |
| 13–14 | Multichannel framework, sync, reconciliation | ⬜ | `CHANNEL_INTEGRATION_FRAMEWORK.md` |
| 15 | Pricing engine (cost-based, history-based, repricing off by default) | 🟡 | AI price range in classifieds drafts |
| 16 | Rentals (rates, lifecycle, buffers, units, deposits via provider) | 🟡 | `rent` type only |
| 17 | Donations (requests, recipient, reservation, pickup, handover, wish lists, business excess stock); no commissions; no automatic tax receipts | 🟡 | Free listings only |
| 18 | Charity campaigns with verification; external fundraising links only | ⬜ | |
| 19 | Storefront: hours, services, rentals, offers, reviews, follow, QR, `/business/{slug}` | 🟡 | Storefront at `/marketplace/{slug}`; keep it and add an alias |
| 20 | CRM: customers, lead pipeline (new → contacted → qualified → quote → negotiation → converted / closed / lost), follow-ups, quotes, segments | ⬜ | |
| 21 | Unified inbox (AskMitra, WhatsApp, Instagram, forms, email) with AI summary/reply | 🟡 | WhatsApp inbox behind flags |
| 22 | AI Marketing Studio (festival themes, EN + TE, approval, tracked links) | ⬜ | |
| 23 | Orders (sources, statuses, items, discounts, tax, shipping, invoices, refund and payout records) | ⬜ | |
| 24 | Financial reporting (costs, fees, expenses, COGS, margins, utilisation, exports); GMV ≠ platform revenue | ⬜ | |
| 25 | AI Business Assistant (tools only, no SQL, confirmations) | ⬜ | `AI_ARCHITECTURE.md` |
| 26 | Consumer AI search with structured filters | 🟡 | Ask Mitra |
| 27 | Community engagement, shared-message extraction | ⬜ | |
| 28 | Plans: Community free, Homepreneur $19.99, Business Pro $39.99, Business Plus $79.99; configurable entitlements; server-side enforcement; billing off until approved | 🟡 | Replace hard-coded plans with `subscription_plans` + `plan_entitlements`; migrate existing Free/Starter/Pro subscribers |
| 35 | Payments, commissions, payouts via approved provider, test mode | ⬜ | Legal + provider approval |
| 36 | Admin dashboard, verification, suspension, configuration, audit, appeals | 🟡 | Users, directory, shops, imports |

## Decision needed: one catalogue

Today a person's item is a `listing` and a shop's item is a `product`. The brief requires one
product record with separate offers (sale, rental, donation, channels) and shared inventory.

- **Option A (recommended):** `products` becomes the master for everyone; each account gets a
  personal seller profile behind the scenes; offers in `product_offers`; `listings` migrated in
  stages (expand → dual-write → switch reads → retire) with `/listings/{id}` kept as redirects.
- **Option B:** keep both tables and add offers to each. Faster start, but inventory, rentals,
  quality scoring, channels and search are then built twice.

Option A costs 10–15 days up front and saves more than that later.

## Metrics honesty

Dashboard tiles show "not tracked yet" until their source data exists (orders for sales, bookings
for rental revenue, expenses for profit). No synthetic or sample numbers in production.
