# Gap analysis (Phase 0)

Audit at commit `a5fadd5` (2026-12-02). Read-only: no application code, migrations or deploys.

**Labels.** *Verified* = read in the repository or observed on the live system. *Assumption* =
inferred, not checked. *Proposed* = not built. Priorities (brief §40): **P0** critical foundation,
**P1** high-value business functionality, **P2** growth and integrations, **P3** advanced.
Complexity: S ≤ 2 days, M 3–5, L 6–10, XL 10+ (one developer with AI assistance).

## 1. Existing features (verified)

| Feature | Status | Evidence |
|---|---|---|
| Classifieds: sell / wanted / free / rent, photos, search, categories + subcategories, near-you | Fully implemented | `routes/listings.py`, `models/listing.py` |
| AI photo-to-listing (EN + TE, category, condition, price range, prohibited-item check) | Fully implemented | `routes/ai.py`, `services/ai_listing.py` |
| Buyer ↔ poster contact on classifieds | **Not implemented** | Listing page: "Messaging sellers is coming soon" |
| Shops: storefront, products/menus/catering/services, inquiries, review queue, logo/banner | Fully implemented | `routes/vendors.py`, `/vendor/*`; URL `/marketplace/{slug}` |
| Shop plans (Free 10 items, Starter 100, Pro unlimited), boosts, featured, stats (views, inquiries) | Implemented; plans **hard-coded** in `core/plans.py` | `routes/billing.py` |
| Business directory: submissions, review, verified badge, OSM/NPI imports, menus, AI intake | Fully implemented | `routes/businesses.py`, `routes/imports.py`, `routes/assistant.py` |
| Ask Mitra (directory + classifieds, place search, bilingual) | Fully implemented | `routes/ask.py`, `services/ai_search.py` |
| WhatsApp Business inbox for shops | Implemented behind flags (mock mode, shop allowlist) | `routes/inbox.py`, `services/meta/` |
| English / Telugu UI and content | Fully implemented | `i18n/dictionaries.ts`, `*_en` / `*_te` columns |
| PWA ("Get the app") | Fully implemented | `/app`, manifest, service worker |
| Orders, payments for goods, payouts | Not implemented | `sale_mode=checkout` reserved "for a later phase" |
| Inventory ledger, variants, SKU/barcode/cost | Not implemented | `products.stock_qty` only |
| Rentals beyond a listing type | Not implemented | `rent` type, single price |
| Charity, community posts, CRM, marketing studio, expenses, channels, reviews, follows, notifications | Not implemented | No models or routes |

## 2. Feature gap analysis

| Feature | Existing implementation | Competitor benchmark | Proposed enhancement | Priority | Complexity | Dependencies |
|---|---|---|---|---|---|---|
| Staging + deploy approval | Production + local only; `main` auto-deploys API; migrations run on deploy | — | Staging Supabase + Fly app + Vercel preview env; GitHub Environment approval on deploys | **P0** | M | Owner approval, small hosting cost |
| Row Level Security | None on any table; public key currently has no grants (live check: permission denied) | — | Enable RLS on all tables (deny-all for `anon`/`authenticated`), CI guard | **P0** | S | Staging |
| Messaging (consumer ↔ poster/shop) | None for classifieds; shop inquiries are one-shot | OfferUp, Facebook Marketplace (in-app chat) | Conversations + messages on listings and shops, unread state, email via Resend | **P0** | M | Notifications |
| Notifications | Some emails | OfferUp, Nextdoor | `notifications` table, bell UI, email digests via `jobs` | **P0** | M | — |
| Unified catalogue (product + offers) | Two catalogues: `listings` (people) and `products` (shops); one intention each | Listora, Shopify, Sellbrite | `products` as master for everyone (personal shop behind the scenes) + `product_offers` (sale new/used, rental, donation, channel); staged migration of `listings` with URL redirects | **P0** | XL | Decision (see BUSINESS_HUB_PRD) |
| Roles & permissions | `profiles.role` (user/business/moderator/admin); `vendor_members` owner/staff | Thryv, Shopify staff accounts | Per-area permissions on `vendor_members`; email invitations; one account, many roles | **P0** | M | — |
| Business dashboard | `/vendor` home with views + inquiries | Listora, Shopify admin | Business Hub layout (sidebar, business selector); real metrics only, "not tracked yet" where no data | P1 | L | Orders, bookings, expenses for money metrics |
| AI Listing Studio | Photo → listing for classifieds only | Listora, Vendoo | Same AI for shop products; multi-photo, text, barcode/ISBN, CSV/Excel, uncertainty, SEO + caption fields | P1 | L | Unified catalogue, category attributes |
| Listing quality score | None | Listora (score + AI fix) | Deterministic 0–100 score (brief weights), components, "Improve with AI" suggestions | P1 | M | Category attributes |
| Category attributes + admin categories | Categories seeded by migration; one subcategory level | Listora, eBay item specifics | `category_attributes`, admin UI, brief's category tree, prohibited-items policy | P1 | M | — |
| Product variants | None | Shopify, Listora | `product_variants` with SKU, barcode, cost, price, rental rate, qty; bulk create | P1 | L | Unified catalogue |
| Storefront enhancements | Storefront at `/marketplace/{slug}` with logo, banner, products, contact | Shopify, Yelp | Hours, services, rentals tab, offers, follow, QR code, `/business/{slug}` alias (keep old URLs) | P1 | M | Reviews (later), follows |
| Inventory ledger | `stock_qty` | Listora, LitCommerce, Booqable | Append-only `inventory_movements`, balances, reservations, locations, serialized units, low-stock alerts, no negatives | P1 | L | Variants |
| Order management | Order-request inquiries only | Shopify, Sellbrite | Orders + items (manual, AskMitra, channel sources), statuses, invoices, refunds/payout *records* | P1 | L | Inventory, messaging |
| Expenses & profit | None | Listora Profit Hub | `business_expenses`, cost of goods from variants, labelled estimates, CSV/Excel export | P1 | M | Orders |
| Rentals | `rent` type, one price | Ohtii, Booqable, Rent the Runway | Rates, calendar, bookings with exclusion constraint + buffers, lifecycle, condition reports, extensions, disputes, unit allocation | P1 | XL | Unified catalogue, inventory units, messaging, private storage |
| Donations | Free listings | Buy Nothing | Requests, recipient choice, reservation, pickup, handover, history, wish lists, gratitude, business excess stock | P1 | M | Messaging, inventory |
| Charity campaigns | None | GoFundMe, Buy Nothing | Organisations + verification, campaigns, items, progress, volunteers, updates; external fundraising links | P2 | L | Private document storage, moderation |
| CRM + lead pipeline | None (inquiries have status) | Thryv | `customers`, `leads` with pipeline stages, notes, tags, assignment, follow-ups, quotes | P2 | L | Messaging, orders |
| Unified inbox | WhatsApp inbox (flagged) + inquiries | Thryv | One inbox for AskMitra messages, WhatsApp, Instagram, forms; AI summary and suggested reply | P2 | L | Messaging, CRM, Meta approvals |
| AI Marketing Studio | None | Listora (copy), social schedulers | Captions/posts/flyers/emails for festivals (Diwali, Sankranti, Ugadi…), EN + TE, approval before sending, tracked links | P2 | M | Catalogue |
| AI Business Assistant | None | — | Tool-based assistant over the business's own data (no SQL), confirmations for actions | P2 | L | Orders, inventory, expenses |
| Consumer AI search | Ask Mitra: directory + classifieds | — | Filters for price, condition, rental dates, verification, language; products, rentals, campaigns | P1 | M | Catalogue, rentals, charity |
| Multichannel (Shopify, WooCommerce first) | None | Listora, LitCommerce, Vendoo | Channel framework (connections, mappings, listings, sync jobs/events/errors), reconciliation | P2 | XL | Inventory ledger, orders, provider apps |
| eBay / Etsy / Amazon / Walmart / TikTok | None | Listora | Same framework once developer access is granted | P3 | XL each | Provider approval per marketplace |
| Instagram messaging | Webhook parsing only | Thryv | Connect flow + inbox | P2 | M | Meta app review |
| Smart pricing | AI price range on classifieds drafts | Listora repricer | Cost-based calculator, history-based suggestions, repricing off by default with limits | P2 | M | Orders, expenses |
| Community engagement | None | Nextdoor, Buy Nothing | Posts, comments, reactions, saves, circles, moderation; AI extraction from shared messages with review | P2 | L | Moderation |
| Subscription plans configurable | Hard-coded Free/Starter/Pro; Stripe | Shopify plans | `subscription_plans` + `plan_entitlements` tables, server-side checks, brief's tiers; billing off until approved | P2 | M | Payments decision |
| Payments for goods/rentals, payouts, commissions | None | Ohtii, Shopify | Stripe Connect in test mode, fees and payouts records, idempotent webhooks | P3 | XL | **Payment provider + legal approval** |
| Admin & moderation | Users, directory, shops, imports, review queues | — | Metrics, verification queues, suspensions, fee/plan/category config, audit log, appeals | P2 | L | Most modules |
| Hindi | None | — | UI dictionary first; content needs translations storage | P3 | M / L | — |

## 3. Missing information

- Supabase plan, backup schedule and point-in-time recovery window.
- Whether Vercel preview deployments exist and which env vars they use.
- Whether a staging Supabase project or branch already exists.
- Stripe account type and eligibility for Connect; whether a nonprofit-fundraising partner is wanted.
- Meta app review status for WhatsApp/Instagram; Shopify/WooCommerce partner app accounts.
- Brand assets: the brief's navy `#17233C` and orange `#D97743` differ from the current theme (`#222222`, `#C4511A`).

## 4. Requires legal or payment-provider approval

Payments for goods and rentals, deposits and holds, seller payouts and commissions (Stripe
Connect), charity fundraising (no direct collection), identity verification provider, tax
statements on donations (none for person-to-person gifts), marketing messages (WhatsApp templates,
email consent), and each external marketplace's developer terms.
