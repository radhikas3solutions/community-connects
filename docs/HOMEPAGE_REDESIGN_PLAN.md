# Homepage redesign and multilingual marketplace: assessment and plan

Brief received 2026-12-04 ("AskMitra.ai – Homepage Redesign and Multilingual Marketplace
Enhancement"). This document compares the brief with the current code and splits the work into phases,
each needing the owner's approval before it starts (see `CLAUDE.md`).

## 1. What already exists

| Brief asks for | What AskMitra has today | Gap |
|---|---|---|
| Homepage with AI search, location, CTAs | Hero, four action cards (Donate / Rent / Sell / Buy), "Near you" shops and listings, category grids, Ask Mitra widget (Claude tool search over directory + marketplace), ZIP / IP area | New layout, tagline, section order, location selector in the hero, real impact stats |
| Navigation | Header: logo, search, messages, notifications, EN/TE toggle, my shop, account; row: Classifieds / Marketplace / Directory | New desktop nav (8 items + Create Listing), mobile bottom bar (5 items) |
| Give Back | `listing_type = free` ("Donate"); no donation centres or charities | Donation centres / charities in the directory, accepted items, verification process, drives / requests |
| Sharing is Caring | `free` and `buy` ("wanted") listings | Lend / borrow intent, availability dates, pickup, return tracking |
| RentVogue / Rent & Borrow | `listing_type = rent` with a price only; Phase 1a category details (size, colour, material) | Rental price unit, refundable deposit (recorded, not held), availability calendar, measurements, rental requests, return policy, private condition photos |
| Sell New | Shops (`vendors`) with products, variants (SKU, stock), storefronts, inquiries / orders, Business Hub | Mostly there; needs a "new products" landing page and featured small businesses |
| Buy & Discover | Separate searches: classifieds (`/listings`) and shop items (`/marketplace`) | One search over both with new / pre-owned, distance, price, condition filters (this is Phase 1g, on hold) |
| Local Services | Directory (businesses + individuals), menus, map, `languages` spoken | Already there; extend categories for multicultural communities |
| 12 languages, RTL | English + Telugu only. In-house dictionary (`src/i18n/dictionaries.ts`, ~2,100 lines). Content in fixed columns (`title_en` / `title_te`, `name_en` / `name_te`) on listings, categories, businesses, shops, products; `Language` enum `en` / `te` in the database | Language system for 12, RTL, first-visit prompt, a translations table for user content and category names |
| Language preference | Cookie for guests; `profiles.preferred_language` (en/te) | Extend the enum (migration), selector in header + account |
| AI image-to-listing | Classifieds (sell / free / rent / wanted) and shop items (Phase 1d), with condition, category, details, price range, EN + TE | Extend to new intents; translate to the viewer's language on demand |
| Multilingual semantic search | English full-text + Telugu trigram | Embeddings (pgvector) and a cross-language search |
| Trust and safety | Moderation queue for listings, shops, directory; bans; `is_verified` on businesses and shops; street addresses hidden by default | Report-listing button + queue, prohibited items policy page, verification dates and process for charities |

Constraints that still apply: no escrow and no live payments (deposits are arranged between people and
only recorded), money in integer cents, RLS on every table, explicit ownership checks, every user-facing
string translated, additive reversible migrations, data-moving migrations tested on staging with a backup.

## 2. Decisions needed from the owner

1. **Language library.** The brief asks for an i18n library. Options: (a) adopt `next-intl` (the common
   Next.js App Router library; new dependency), or (b) keep the in-house dictionaries, split per language
   and loaded on demand. Recommendation: **(a) next-intl**, because 12 languages need plural rules, dates,
   numbers and RTL, which (b) would re-create by hand.
2. **Translations of the interface.** About 2,000 strings × 10 new languages. Recommendation: draft them
   with Claude, mark each language "machine-translated, needs review", and get native speakers to review
   before promoting a language beyond "beta". Telugu stays as is.
3. **Photography.** The brief asks for editorial lifestyle photos. There are none in the repo, and I
   won't generate fake ones. Options: the owner supplies photos, or licensed stock (for example Unsplash
   licence) chosen and credited. Until then, the design uses real listing photos and plain cards.
4. **Embeddings provider for multilingual search.** Anthropic has no embeddings API. Options: Voyage AI
   (Anthropic's recommended partner; new account + Fly secret) or a self-hosted multilingual model.
   Recommendation: Voyage `voyage-multilingual` with pgvector on Supabase.
5. **Donation centres and charities: where data comes from.** No data exists. Options: owner / staff
   enter them, organisations submit them (like the directory today), or import a public register.
   Every entry starts **unverified**; "verified" only after a staff check, with the date shown.
6. **Staging.** Phases from H3 on add tables, and H6 moves data. `askmitra-api-staging` exists but is
   empty; it needs a Supabase project (or branch), secrets and a deploy. Recommendation: set it up
   before H3.
7. **Positioning.** The brief's tagline "Connect Locally. Share More. Live Better." replaces
   "Community Connect" as the headline; the home section stays "Community Connect · {town}" unless you
   say otherwise. RentVogue keeps sarees and lehengas next to evening gowns and Indo-Western wear,
   so it is not presented as a single-community feature.

**Decided 2026-12-04:** start H1; H2 uses **next-intl** with Claude-drafted translations marked beta
until native review; homepage uses **real listing and shop photos** until proper photography exists.
Decisions 4–7 are still open.

## 3. Phases

Each phase is its own feature branch and pull request, tested (backend tests, lint, typecheck, phone
and desktop checks) and approved before merging. Nothing deploys without approval.

| Phase | Scope | Database | Size |
|---|---|---|---|
| **H1 Homepage and navigation** (built, branch `homepage-redesign`) | New hero (headline, description, Ask search, location chip, Explore Marketplace, Create a Listing), section order from the brief built from existing data (free → Give Back, wanted + free → Share, rent with clothing categories → RentVogue, other rent → Rent & Borrow, shops → Sell New, listings + shop items → Buy & Discover, newest, directory, How it works, real counts for impact); new desktop nav with Create Listing; mobile bottom bar (Home, Explore, Create, Messages, Profile); landing pages that pre-filter existing searches. Language control becomes a dropdown (still EN / TE). Ivory background and type refresh using the existing tokens. | None | M |
| **H2 Languages** | next-intl, 12 languages (10 machine-drafted, marked beta), first-visit prompt (skippable, never auto-switches from browser or location), guest preference in a cookie, members in `profiles.preferred_language`, RTL for Arabic, translated category names, Ask Mitra replies in the user's language | Extend `Language` enum; `category_translations` | L |
| **H3 Listing intents and safety** | Listing intents: donate, share / lend, borrow request, rent, sell new, sell used, wanted. Availability dates, pickup notes, lend-return tracking. Report-listing button, reports queue for moderators, prohibited items policy page | New intent column (backfilled from `listing_type`), `listing_reports`, loan fields | M |
| **H4 Give Back** | Donation centres and charities in the directory: accepted items, hours, contact, verification status with date and who verified, search by item and distance; donation drives and requests | `businesses.kind` gains `donation_center` / `charity`; `accepted_items`; verification fields | M |
| **H5 RentVogue and Rent & Borrow** | Rental price per day / event, refundable deposit (recorded only), sizes and measurements, availability calendar with no double booking (exclusion constraint), rental requests, return policy, private condition photos (signed URLs) | `rental_terms`, `rental_bookings` | L |
| **H6 Sell New and Buy & Discover** | Unified search over classifieds and shop items with new / pre-owned, local seller, small business, category, price, distance, condition; featured small businesses | Phase 1g unified catalogue (data move: staging + backup first) | L |
| **H7 AI** | Image-to-listing for every intent, on-demand translation of user content into the viewer's language (original always kept, translations cached), multilingual semantic search | `content_translations`, pgvector embeddings | L |

Recommended order: H1 (visible, no database risk) → H2 → H3 → H4 → H5 → H7 → H6 (H6 needs staging
and the 1g data move).

## 4. Deliverables per phase

Code assessment (this document), route and component changes, Alembic migrations with `downgrade()`,
translation files, tests (including cross-user isolation tests for every new endpoint), accessibility
checks (keyboard, labels, contrast, RTL), and deployment notes: Vercel deploys the frontend from `main`,
Fly deploys the API after CI and manual approval, migrations run in Fly's `release_command`.
