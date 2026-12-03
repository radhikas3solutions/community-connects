# Product requirements

**AskMitra.ai** by S3 Solutions LLC: *Buy. Sell. Rent. Give. Connect.* A hyperlocal community
marketplace for Northern Virginia, with an emphasis on Indian and Telugu families.

This document turns the enhancement brief into requirements, marked by status. ✅ built,
🟡 partly built, ⬜ not built. Detailed gaps: `GAP_ANALYSIS.md`.

## Goals

1. One account and one posting flow for selling (new or used), renting, donating, requesting,
   offering services and promoting businesses, causes and events.
2. Every listing leads to a conversation: nobody hits a dead end.
3. AI does the typing (photo → listing, natural-language search), people confirm.
4. Trust: real, consented businesses; verified charities; no invented data; private by default.

## Product direction: one app instead of five

AskMitra combines what people use several apps for today, in one account and one posting flow,
for one community. We borrow the *jobs* these apps do, not their branding or designs.

| What people use today | The job it does | AskMitra today | What AskMitra adds |
|---|---|---|---|
| **OfferUp** (local buy & sell) | Snap, price, sell nearby; chat; offers; seller trust | ✅ AI photo-to-listing, near-you search, Buy/Sell | Messaging (P0), offers/counteroffers, reserved → sold, ratings after a deal, verified-member badge, promoted listings (boosts exist for shops) |
| **Buy Nothing** (buynothingproject.org, gift economy, 14M+ members) | Three post types: **Gives**, **Asks** and **Gratitude**. Neighbours gift goods *and services* freely; local groups plus private communities; browse nearby or further; shipping optional; shows impact (items shared, waste kept out of landfill) | ✅ Donate (free listings), Wanted posts (= Asks) | Requests on a give, giver picks the recipient, pickup + handover; **Gratitude** posts (thank a neighbour, linked to the give); gift **services** too (a ride, tutoring help, cooking for a new mum); "Lend / borrow" (a free rental); **community circles**: apartment complex, temple, school, Telugu association, with members-only posts; neighbourhood feed; impact counter on the homepage and profile; no fees ever |
| **AI small-business management** | Storefront, catalogue, inquiries, WhatsApp/Instagram, captions, replies, insights | ✅ Shops, products, menus, inquiries, plans/boosts, WhatsApp inbox (flagged) | Business dashboard: AI captions and replies, inquiry summaries, lead follow-ups, bookings for services/rentals, QR codes, simple analytics |
| **Listora** (listora.ai, e-commerce operations for multi-marketplace sellers) | AI listings from photos and product facts with category detection and per-marketplace attributes; live listing quality score with AI rewrites; listings in 95 languages; catalogue import/transfer between stores; real-time inventory sync; bulk edit, delist/relist; repricer and per-SKU profit | ✅ Photo → bilingual listing with category, subcategory, price range; shop catalogues | For shops: listing quality score + "Fix with AI"; category attributes filled by AI (Phase 1); Hindi as a third listing language; import a catalogue from CSV or a Shopify/WooCommerce store; stock sync with that store so an item isn't sold twice; bulk edit and relist; simple profit view. Out of scope: Amazon/eBay repricing |
| **Ohtii** (ohtii.com, peer-to-peer rentals) | Rent anything from neighbours; owners earn from idle items. Booking requests with dates; 24-hour auto-decline; booking deposit credited to the total; incidentals hold at pickup; condition photos at pickup and return; damage claims; government-ID verification (Stripe Identity); in-app messaging; renter ratings; multi-unit inventory; pickup availability, delivery/setup add-ons, after-hours drop-off; multi-day discounts, coupons; unified bookings calendar; monthly statements; "Buy mode" for items for sale; referral credit from the shop link | 🟡 `rent` listing type with one price | Phase 2 rentals as specified below, plus: auto-decline after 24 h, multi-unit inventory, pickup windows, delivery/setup add-ons, multi-day discounts, owner + renter calendar, rental ratings. Money features (deposit, incidentals hold, payouts, fee) only after the Stripe Connect and legal review; until then AskMitra records agreed amounts and the deposit is settled between the parties |

What ties them together and none of them does alone: Telugu + English, the Indian community
categories (sarees, pooja items, event decor, mandaps), and local businesses and neighbours in the
same search.

## Requirements

| Area | Requirement | Status |
|---|---|---|
| Posting | Photo → bilingual draft with category, condition, price suggestion; owner reviews before publishing | ✅ |
| Posting | Intentions: sell used, rent out, donate, request (wanted) | ✅ (one per listing) |
| Posting | Sell new, offer a service, recommend a business, promote a charity or event | ⬜ |
| Posting | Several intentions on one item (sale + rental + donation) kept consistent | ⬜ |
| Posting | Category-specific attributes (size, ISBN, model, dimensions…) | ⬜ |
| Contact | Message the poster from any listing; notifications | ⬜ **P0** |
| Classifieds | New/used, original price, offers and counteroffers, reservation, sold, favourites, saved searches, expiry and renewal | 🟡 (status + price only) |
| Rentals | Rates per hour/day/week/month, deposit and fees, calendar, booking requests and approval, agreements, condition photos, returns, overdue, disputes, reviews; no double booking | 🟡 (`rent` type only) |
| Rentals (owner tools) | Requests auto-decline after 24 h; multi-unit inventory (e.g. 50 chairs); pickup windows; delivery / setup add-ons with their own price; multi-day discounts and coupon codes; one calendar for an owner's and a renter's bookings; monthly statement | ⬜ |
| Trust (rentals) | Identity verification before renting out or renting (provider to be chosen, e.g. Stripe Identity); deposits and incidentals holds only through an approved payment provider | ⬜ (needs business/legal decision) |
| Donations | Request, reserve, schedule pickup, confirm handover, history; no commission; recipient privacy; not presented as tax-deductible | 🟡 (free listings only) |
| Lend / borrow | Free short-term loans between neighbours (Buy Nothing "share"), reusing the rental calendar with a zero price | ⬜ |
| Gift economy | Gratitude posts linked to a give; gifting services as well as items; impact counter (items given, estimated weight kept out of landfill) | ⬜ |
| Community circles | Joinable groups (apartment complex, temple, school, association) with members-only gives/asks; invite links; moderators from the group | ⬜ |
| Trust | Ratings after a completed sale, rental or handover; verified-member badge (phone/email); report and block | ⬜ |
| Charity | Campaigns by organisations, verification badge, requested items and progress, volunteers, updates, external fundraising links only | ⬜ |
| Shops | Storefronts, products, menus, catering, inquiries, plans and boosts | ✅ |
| Shops | Variants, order requests, order status, reviews, deeper analytics; payments in test mode behind a flag | ⬜ |
| Shops (seller tools) | Listing quality score with AI rewrite; bulk edit / relist; catalogue import from CSV, Shopify or WooCommerce; stock sync with an existing online store | ⬜ |
| Directory | Submissions with review, verified badge, imports, menus, assistant intake | ✅ |
| Directory | Claim a listing, owner dashboard, offers, QR codes, leads | ⬜ |
| Community | Questions, recommendations linked to real records, events, comments, reports | ⬜ |
| Ask Mitra | Search directory and classifieds in English/Telugu, around a named place | ✅ |
| Ask Mitra | Shop products, rentals by date, price limits, campaigns | ⬜ |
| WhatsApp / Instagram | Official WhatsApp Business inbox for shops | 🟡 (built, flagged off by default) |
| WhatsApp / Instagram | Paste/share a business message or link → AI extracts a draft entry for review | ⬜ |
| Languages | English, Telugu | ✅ |
| Languages | Hindi | ⬜ (UI first; see gap analysis) |
| Navigation | Desktop: Home, Shop, Classifieds, Rentals, Donate, Charity, Directory, Community. Mobile: Home, Explore, Post, Messages, Profile | 🟡 (Classifieds, Marketplace, Directory today) |
| Home | Quick actions: Buy new, Buy used, Sell, Rent, Donate, Find services, Support a cause | 🟡 (Donate, Rent, Sell, Buy today) |
| Monetisation | Business subscriptions, featured listings | ✅ (Stripe, behind keys) |
| Monetisation | Commissions, sponsored profiles, ads; donations always free | ⬜ |
| Marketing | Invite a friend, refer a business, codes, QR, ambassadors, consent | ⬜ |
| Moderation | AI flags (spam, duplicates, prohibited, suspicious fundraising, PII) + human queues | 🟡 (prohibited-item check, review queues) |

## Non-goals and constraints

- No AWS migration, no new frontend or backend framework, no database change away from Supabase.
- No scraping of private WhatsApp groups or personal Instagram messages.
- No collection of charitable funds, no escrow, no raw card storage; payments only via an approved
  provider in test mode until business and legal review.
- No fake reviews or invented business records.

## Navigation note

The brief's eight-item desktop menu conflicts with the recent request to keep the menu to
Classifieds, Marketplace and Directory. Proposal: keep the slim menu and add Rentals, Donate,
Charity and Community as new sections appear, so empty sections are never linked. To be decided.
