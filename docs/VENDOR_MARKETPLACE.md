# Vendor Marketplace: Plan

Status: **Phase 1 live** (storefronts, vendor dashboard, contact selling). **Phase 2 built** (plans,
Stripe billing, boosts, stats); billing stays off until the Stripe setup below is done. Phases 3-4
not started.

Phase 1 as built:
- API: `backend/app/api/routes/vendors.py`, models in `backend/app/models/vendor.py`, migration `0006`
  (adds the `shop` category kind and 11 shop categories).
- Pages (renamed from `/shop` on 2026-11-29; old links redirect): `/marketplace` (browse), `/marketplace/<slug>` (storefront), `/marketplace/<slug>/<item>`, `/vendor` (dashboard: items,
  messages, shop details), `/vendor/join`, `/admin/vendors` (review queue).
- Moderation: new shops wait for a moderator. Items from an approved shop go live at once; moderators can
  take an item down (with a note the vendor sees). Suspending a shop hides it and locks editing.
- Limits: 3 shops per account, 1,000 items per shop, 20 buyer messages per hour. Plan limits come with
  subscriptions (phase 2). `sale_mode` only accepts `contact` until checkout (phase 4).

Phase 2 as built:
- API: `backend/app/api/routes/billing.py`, plan limits in `backend/app/core/plans.py`, Stripe client in
  `backend/app/services/billing.py`, migration `0007`.
- Pages: `/vendor/plan` (plans, Stripe Checkout, Manage billing), boost / feature buttons on
  `/vendor/products`, stats on `/vendor`, "Featured" on `/marketplace`, and "Give a shop a plan" for admins on
  `/admin/vendors`.
- Limits count **live** items (active or sold out). Drafts and hidden items don't count. After a
  downgrade, the items at the end of the shop's own order are hidden (`plan_hidden`), never deleted.
- A failed renewal keeps the plan for `BILLING_GRACE_DAYS` (7) while Stripe retries.
- Buyer messages (questions, order and catering requests) stay on every plan: buyers never hit a
  paywall. This differs from the table in section 3, where forms were a Starter feature.
- Staff accounts are listed as a Pro feature but there is no screen to invite staff yet.

### Turning billing on (Stripe)

1. In Stripe (test mode first), create products: Starter and Pro, each with a monthly and a yearly
   recurring price, and "Boost" with a one-off price.
2. Developers → Webhooks: add `https://askmitra-api.fly.dev/api/v1/billing/webhook` with the events
   `checkout.session.completed`, `checkout.session.async_payment_succeeded` and
   `customer.subscription.*`. Copy its signing secret.
3. Settings → Billing → Customer portal: allow card updates, cancelling, invoices, and switching
   between the Starter and Pro prices.
4. Settings → Subscriptions and emails → failed payments: retry for about a week, then **cancel** the
   subscription (the shop then drops to Free).
5. Set the Fly secrets: `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `STRIPE_PRICE_STARTER_MONTH`,
   `STRIPE_PRICE_STARTER_YEAR`, `STRIPE_PRICE_PRO_MONTH`, `STRIPE_PRICE_PRO_YEAR`,
   `STRIPE_PRICE_BOOST` and `SITE_URL=https://askmitra.ai`. If the prices differ from $19 / $190 /
   $49 / $490 / $10, also set `PRICE_*_CENTS` so the plans page shows the same amounts.

Until steps 1-5 are done, the plans page says paid plans open soon and every shop is on Free.

### Emailing shops about new messages (Resend)

When a customer sends a message, the shop's email and every member's account email get a copy, with
a link to the inbox. Replying to the email writes to the customer. Until it's set up, messages only
appear in **My shop → Messages**.

1. Sign up at resend.com, add the domain `askmitra.ai` and add the DNS records it shows (SPF, DKIM).
2. Create an API key with "Sending access" only.
3. `fly secrets set RESEND_API_KEY=re_... -a askmitra-api`. Optional: `EMAIL_FROM` (default
   `AskMitra <messages@askmitra.ai>`; it must be on the verified domain).

Small businesses (clothing, jewelry, home decor, books, restaurants, caterers and more) get a
storefront on AskMitra. Each vendor runs it from a dashboard (their own CMS): products, ads, menus
and catering packages, orders, inquiries and social media posts. Vendors pay a monthly
subscription. Buyers can **contact the vendor** or **buy in the app**, depending on what the
vendor turns on.

This builds on what exists: `categories`, `businesses` (+ `menu_items`), listings with photos,
Supabase Storage, the moderation queue and the Claude services. It takes over the roadmap's
"claim your business", Phase 5 sharing and Phase 7 Stripe items for vendors.

## 1. Who does what

| Role | Can |
|------|-----|
| Shopper | Browse by category, search, message or WhatsApp a vendor, send an order or catering inquiry, buy with checkout (if the vendor enabled it), track orders |
| Vendor (owner or staff) | Edit the storefront; manage products, ads, menus and packages; answer inquiries; handle orders; make social posts; manage their plan and payouts |
| Moderator / admin | Approve vendors and their first items, take down listings, handle disputes and refunds, set plans and the commission rate |

## 2. Two ways to sell (the vendor chooses, per item)

1. **Contact the vendor**, on every plan. The buyer gets Call / WhatsApp / Message buttons, or for
   caterers an inquiry form (date, guest count, menu, budget). No money goes through AskMitra.
2. **In-app checkout**, on the Pro plan. Cart, then Stripe Checkout, then the order. It uses
   **Stripe Connect (Express)**:
   - Each vendor onboards with Stripe, which does the identity and bank checks.
     AskMitra never sees bank details.
   - Charges are destination charges. AskMitra keeps an `application_fee` (the commission) and
     Stripe pays out the rest to the vendor.
   - Fulfilment options: shipping (flat rate per vendor), local pickup, or local delivery
     (restaurants and caterers: a pickup time slot or event date).
   - Refunds come from the vendor dashboard or an admin and go through Stripe. Disputes go to
     the admin queue.

## 3. Subscriptions (Stripe Billing)

Prices are placeholders for you to set.

| Plan | Price | Includes |
|------|-------|----------|
| Free | $0 | Storefront, up to 10 items, contact-only, AskMitra badge "Basic" |
| Starter | ~$19/mo | 100 items, catering/inquiry forms, AI listing + post writer, 8 social posts/mo, basic stats |
| Pro | ~$49/mo | Unlimited items, **in-app checkout** (+ commission, e.g. 5%), auto-post to the vendor's Facebook/Instagram, 1 featured slot/mo, full stats, staff accounts |
| Add-ons | one-off | "Boost this ad" (top of category for 7 days), featured on AskMitra's own social pages |

- Stripe Checkout starts a subscription, and the Stripe Customer Portal handles card changes and
  cancelling.
- Webhooks (`customer.subscription.*`, `invoice.*`) update `vendor_subscriptions`. Plan limits
  are checked in the API, never only in the UI.
- Failed payment: 7 days' grace, then the vendor drops to Free. Items over the limit are hidden,
  not deleted.
- Annual billing: 2 months free.

## 4. Social media posts

1. **AI post writer** (Starter and Pro). From a product, menu item or offer, Claude writes a
   caption in English or Telugu with hashtags. AskMitra renders a branded square image
   (`next/og`) with the photo, price and a short storefront link. The vendor edits it, then
   downloads it or shares it to WhatsApp, Facebook and Instagram.
2. **Auto-post** (Pro). The vendor connects their Facebook Page and Instagram Business account
   (Meta Graph API, OAuth). Posts go out now or at a scheduled time. A post calendar sits in
   the dashboard.
   - **Needs Meta app review.** Business verification plus the `pages_manage_posts` and
     `instagram_content_publish` permissions. Allow a few weeks, so it comes last.
3. **AskMitra features.** Featured or boosted vendors are posted on AskMitra's own Facebook,
   Instagram and WhatsApp channel by staff, from the same post builder.

## 5. Data model (new tables)

- `vendors`: links to `businesses.id`, plus `slug`, logo, banner, about (EN/TE), policies
  (returns, shipping, cancellation), `checkout_enabled`, `stripe_account_id`,
  `payouts_enabled`, `status` (pending/active/suspended)
- `vendor_members`: `vendor_id`, `profile_id`, `role` (owner/staff)
- `vendor_subscriptions`: `plan`, `status`, Stripe customer and subscription ids,
  `current_period_end`
- `products`: `vendor_id`, `category_id`, title/description EN+TE, `kind`
  (product / ad / menu_item / catering_package / service), `sale_mode` (contact / checkout /
  both), price, compare-at price, `status` (draft / pending_review / active / hidden),
  stock tracking on/off, search vector + trigram, like listings
- `product_variants`: size and color etc., SKU, price override, stock
- `product_images`: same as `listing_images`
- `inquiries`: buyer, vendor, product, message, event date, guest count, status
- `carts` / `cart_items`
- `orders`: buyer, vendor, totals, fee, tax, fulfilment type and address or slot, status
  (paid → accepted → ready/shipped → completed / cancelled / refunded), Stripe payment ids
- `order_items`: a snapshot of title, variant and price at the time of purchase
- `social_accounts`: vendor, network, encrypted page token, expiry
- `social_posts`: vendor, product, caption, image, network, `scheduled_at`, `posted_at`,
  external post id, status
- `boosts`: product, category, `starts_at`, `ends_at`, Stripe payment id
- `stripe_events`: webhook idempotency log

New categories (seed, EN + Telugu): Clothing & sarees, Jewelry, Home decor, Books, Restaurants
(exists), Caterers, Sweets & snacks, Pooja items, Gifts, Beauty.

## 6. Pages

- Shoppers:
  - `/marketplace`: categories, featured vendors, boosted items
  - `/marketplace/c/<category>`: filters for price, city, pickup/delivery/shipping, "buy online"
  - `/marketplace/<vendor-slug>`: the storefront
  - `/marketplace/<vendor-slug>/<product>`
  - `/cart` and `/orders`
- Vendors, under `/vendor` (their CMS):
  - Overview: views, inquiries, orders, revenue
  - Storefront editor
  - Products (list, editor, AI draft from photos, bulk CSV import)
  - Menus and catering packages
  - Inquiries and Orders
  - Social posts (builder, calendar, connected accounts)
  - Plan and billing, Payouts (Stripe Express dashboard link)
  - Staff
- `/vendor/join`: claim an existing directory entry or create one, pick a plan, go to review
- Admin, under `/admin/vendors`:
  - Approvals
  - Products queue
  - Orders, disputes and refunds
  - Plans, commission and boosts

## 7. Build order

Each phase ships on its own and gets a sign-off before the next one starts.

1. **Storefronts + vendor CMS (contact selling).**
   - Delivers: vendor sign-up/claim, storefront, products and images, catering inquiries,
     `/marketplace` browsing and search, moderation, new categories.
   - Size: about 2-3 weeks.
2. **Subscriptions.**
   - Delivers: Stripe Billing, plans and limits, Customer Portal, webhooks, boosts and featured
     slots, vendor stats.
   - Size: about 1-2 weeks.
3. **Social posts.**
   - Delivers: the AI caption writer, branded images and share/download first, then the Meta
     connection and scheduled auto-posting once app review passes.
   - Size: about 1-2 weeks, plus Meta's review time.
4. **In-app checkout.**
   - Delivers: Stripe Connect onboarding, cart, checkout, orders, commission, refunds, order
     emails, payouts, tax.
   - Size: about 3-4 weeks.

## 8. Decisions and checks before launch

- **Prices:** plan prices and the commission rate.
- **Sales tax:**
  - Virginia's marketplace-facilitator rules can make AskMitra responsible for collecting
    sales tax on in-app sales, including prepared food.
  - Plan: Stripe Tax, plus a check with an accountant before Phase 4 goes live.
- **Terms:** vendor terms, buyer terms, a refund policy and a prohibited-items list.
  These are legal documents, so a lawyer should review them.
- **Food sellers:** require a food permit or license number from restaurants and home caterers
  before they can sell.
- **Meta:** the business-verification documents for AskMitra's Meta app.
