# Implementation roadmap

Follows the brief's phases (§38) with two prerequisite sprints in front. Effort: working days for
one developer with AI assistance, including tests. Every phase: own branch, staging validation,
explicit approval before production (brief §40).

## Dependencies

```mermaid
flowchart TD
  P0[Phase 0: assessment ✅] --> S0[Sprint 0: staging, deploy approval, RLS]
  S0 --> S1[Sprint 1: messaging, notifications, team permissions]
  S1 --> P1[Phase 1: Business Hub foundation + unified catalogue]
  P1 --> P2[Phase 2: inventory, orders, expenses]
  P1 --> P3[Phase 3: rentals, donations, charity]
  P2 --> P3
  S1 --> P4[Phase 4: CRM, inbox, marketing, assistant]
  P2 --> P4
  P2 --> P5[Phase 5: Shopify, WooCommerce, channels]
  P1 --> P6[Phase 6: plans, entitlements, payments test mode]
  P5 --> P7[Phase 7: production readiness]
  P6 --> P7
  P4 --> P7
```

Key dependencies:
- **Unified catalogue decision** (Phase 1) gates variants, inventory, rentals, channels and quality
  scoring.
- **Messaging** (Sprint 1) gates offers, rentals, donations, CRM and the inbox.
- **Inventory ledger** (Phase 2) gates rentals' unit allocation and channel sync.
- **External approvals**: Stripe Connect + legal (payments, deposits, payouts), Meta app review
  (Instagram), Shopify Partner app, marketplace developer programs, ID-verification provider.

## Phases

| Phase | Scope | Effort |
|---|---|---|
| **0. Assessment** ✅ | This document set | Done |
| **Sprint 0** (P0) | Staging Supabase + Fly `askmitra-api-staging` + Vercel preview env; GitHub Environment approval for production deploys; RLS on all tables + CI guard; local `.env` fixed | 3–4 |
| **Sprint 1** (P0) | Conversations + messages for listings and shops; notifications (in-app + email); team members with per-area permissions and invitations; reserve/sold/given actions | 8–10 |
| **1. Business Hub foundation** | Hub layout (`/hub`, `/vendor` redirects), business selector; Overview with real metrics + rule-based recommendations; unified catalogue (products master + offers, staged migration of listings); category attributes + admin categories + brief's category tree; AI Listing Studio for products (photo, text, barcode/ISBN, CSV); quality score + AI improve; variants; storefront enhancements (hours, services, QR, follow, `/business/{slug}` alias) | 25–30 |
| **2. Inventory & orders** | Inventory ledger, balances, reservations, locations, low-stock alerts; orders (manual + AskMitra), statuses, invoices, refund/payout records; expenses; profitability; CSV/Excel exports | 20–25 |
| **3. Rentals, donations, charity** | Rental settings, availability, quotes, bookings with exclusion constraint + buffers, serialized units, lifecycle, condition reports, extensions, overdue, disputes, owner tools (auto-decline, pickup windows, add-ons, discounts, calendar, statements), lend/borrow; donations (requests, recipient choice, handover, history, wish lists, gratitude, business excess stock); charity (organisations + verification, campaigns, items, progress, volunteers, updates); community circles | 35–40 |
| **4. CRM & AI marketing** | Customers, lead pipeline, follow-ups, quotes; unified inbox (AskMitra + WhatsApp) with AI summary/reply; AI Marketing Studio; AI Business Assistant (tools only, confirmations); consumer search filters; community posts | 20–25 |
| **5. External integrations** | Channel framework; Shopify and WooCommerce (import, publish, inventory sync, orders, reconciliation); Instagram messaging; eBay/Etsy only after developer approval | 25–35 |
| **6. Monetisation** | `subscription_plans` + `plan_entitlements` replacing hard-coded plans; brief's tiers; server-side entitlements; Stripe Connect **test mode**; fee records; featured listings; billing dashboard (production billing off until approved) | 12–15 |
| **7. Production readiness** | Security assessment, RLS validation, load tests (search, booking and inventory concurrency), accessibility audit (WCAG 2.2 AA), backup/restore drill, migration and rollback drills, runbooks | 8–10 |

Total ≈ 155–195 working days. Phases 3–5 can partly overlap with two developers.

## Recommended first development sprint

**Sprint 0 + Sprint 1 (about 2.5 weeks).** Safety first (staging, approval gate, RLS), then
messaging, notifications and team permissions. These are prerequisites for nearly every module
in the brief, and they fix today's biggest user-facing gap: buyers cannot contact posters.

## Backlog (P0 → P3)

- **P0:** staging + approval gate · RLS · messaging · notifications · team permissions · unified
  catalogue decision and migration plan.
- **P1:** Hub layout and Overview · AI Listing Studio · quality score · category attributes ·
  variants · storefront · inventory ledger · orders · expenses/profit · rentals · donations ·
  consumer search filters.
- **P2:** charity · CRM · unified inbox · Marketing Studio · Business Assistant · Shopify +
  WooCommerce · Instagram · pricing engine · community · configurable plans · admin dashboard.
- **P3:** other marketplaces · payments/payouts (after approval) · Hindi · advanced analytics.

## Decisions needed before Sprint 0

1. Create a staging Supabase project and Fly staging app (small monthly cost)?
2. Require approval for production deploys (ends "push to `main` = live")?
3. Unified catalogue: Option A (products master for everyone, recommended) or Option B?
4. Messaging: in-app only, or may posters also show a WhatsApp number?
5. Navigation: add the brief's 8 consumer menu items only as each section launches?
6. Brand colours: adopt navy/cream/orange from the brief (with a darker orange for text and buttons)?
