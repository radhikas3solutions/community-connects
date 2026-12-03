# UI screen inventory

## Current frontend (verified)

Next.js 16 App Router, React 19 server components, Tailwind CSS 4 with tokens in
`src/app/globals.css`. **No third-party component library.** Shared components:
`ui/Button` (`Button`, `ButtonLink`, `buttonClass`), `ui/Container`, `Header`, `Footer`,
`ListingCard`, `ProductCard`, `BusinessCard`, `CategoryGrid`, `ScrollRow`, `LanguageToggle`,
`PlaceSearch`, `PhoneInput`, `ShareListing`, `AskWidget`, `RegisterServiceWorker`.
Data fetching: server components call the API through `src/lib/api.ts` with `revalidate`; client
components use `browserApi` with the Supabase session token. i18n: `src/i18n/dictionaries.ts`
(typed EN/TE).

Design tokens today: white canvas, cream `#F8F5F0` fills, ink `#222222`, orange `#C4511A`, muted
`#6A635C`, Playfair Display headings, Inter body, Noto Sans Telugu. The brief proposes orange
`#D97743`, navy `#17233C`, cream `#FFF8F2`, gray `#6B7280`: a token change in one file, but
`#D97743` on white is ~3.2:1, too low for button text at WCAG AA (needs ≥ 4.5:1). Use it for
large text, icons and fills; keep a darker orange for text and buttons.

## Existing screens (verified)

Public: `/`, `/listings`, `/listings/[id]`, `/marketplace`, `/marketplace/[slug]`,
`/marketplace/[slug]/[productId]`, `/directory`, `/directory/[id]`, `/ask`, `/map` (unlinked),
`/app`, `/login`. Signed-in: `/sell`, `/listings/[id]/edit`, `/account`, `/directory/new`,
`/directory/assistant`, `/directory/[id]/edit`, `/vendor` (+ `join`, `storefront`, `products`,
`products/new`, `products/[id]`, `inquiries`, `social`, `plan`). Staff: `/admin/users`,
`/admin/vendors`, `/admin/directory`, `/admin/directory/import`.

## Proposed screens

### Consumer Hub

| Screen | Route | Phase | Notes |
|---|---|---|---|
| Messages | `/messages`, `/messages/[id]` | Sprint 1 | Conversation list, thread, unread |
| Notifications | header bell + `/notifications` | Sprint 1 | |
| Listing detail (enhanced) | `/listings/[id]` | Sprint 1 | Message button replaces "coming soon"; offers; reserve/sold |
| Navigation | header + mobile bottom bar | 1 | Brief: Home, Shop, Resale, Rent, Donate, Charity, Directory, Community. Add each item when its section has content |
| Shop (new products) | `/shop` | 1 | Products from shops |
| Rent | `/rent`, product availability calendar | 3 | Date picker, quote, booking status |
| Donate | `/donate`, requests on listings, wish lists | 3 | |
| Charity | `/charity`, `/charity/[campaign]`, `/charity/org/[slug]` | 3 | Progress, updates, volunteer sign-up |
| Community | `/community`, circles | 4 | Posts, comments, reactions |
| Storefront | `/marketplace/[slug]` + alias `/business/[slug]` | 1 | Hours, services, rentals, offers, reviews, follow, QR |
| Account dashboard | `/account` tabs | 1–3 | My listings, bookings, donations, saved, messages, reviews |

### Business Hub (`/hub/*`; `/vendor/*` redirects)

| Screen | Phase | Key components |
|---|---|---|
| Hub layout: sidebar, business selector, search, create, notifications, assistant, profile | 1 | New layout; responsive drawer on mobile |
| Overview | 1 | Metric tiles (real data or "not tracked yet"), date-range filter, recommendations list linking to records |
| AI Listing Studio | 1 | Upload/drop zone, per-field review with uncertainty, quality score panel |
| Products (table + grid, bulk edit) | 1 | Data table component (new, accessible), variant editor |
| Inventory | 2 | Balances, movements ledger, adjustments, locations, low stock |
| Orders | 2 | List, detail, status changes, invoice |
| Expenses & Analytics | 2 | Expense form, profitability, charts (SVG, design-system colours), CSV/Excel export |
| Rentals | 3 | Calendar (units × days), bookings list, condition reports |
| Customers (CRM) | 4 | Customer list, profile, pipeline board |
| Inbox | 4 | Unified conversations, AI summary/reply, assignment |
| Marketing | 4 | Theme picker, drafts, preview, tracked links |
| Sales Channels | 5 | Connections, capability matrix, sync history, errors |
| Storefront settings | 1 | Existing `/vendor/storefront` moved |
| Subscription | 6 | Existing `/vendor/plan` moved; plans from tables |
| Settings (team, permissions) | 1 | Members, invitations, permissions |

### Admin

Metrics, verification queues (business, nonprofit), moderation cases and appeals, suspensions,
categories and attributes, plans and fees, feature flags, audit log, AI usage and cost (from
`ai_usage`), channel failures.

## Standards

- Reuse existing components; add new shared ones (DataTable, Tabs, Dialog, DateRangePicker,
  Calendar, Chart) in `src/components/ui` without a new UI library.
- WCAG 2.2 AA: labels on every input, keyboard reachable menus and dialogs, focus visible, 4.5:1
  text contrast, loading and empty states, `lang` on Telugu text.
- Every string in English and Telugu. Phone (375 px), tablet (768) and desktop (1280) layouts.

## Files to create and modify (first sprints)

- Sprint 0: `.github/workflows/deploy-api.yml` (environment gate), new Alembic migration
  (`ENABLE ROW LEVEL SECURITY`), `backend/tests/test_rls.py`, `.env.example`, `CLAUDE.md`.
- Sprint 1: backend `app/models/conversation.py` (or extend `models/inbox.py`),
  `app/models/notification.py`, `app/api/routes/conversations.py`, `app/api/routes/notifications.py`,
  `app/api/routes/vendors.py` (members/permissions), `app/main.py`, migration, tests; frontend
  `src/app/messages/*`, `src/app/listings/[id]/page.tsx`, `src/components/Header.tsx`,
  `src/lib/api.ts`, `src/lib/types.ts`, `src/i18n/dictionaries.ts`, e2e tests.
