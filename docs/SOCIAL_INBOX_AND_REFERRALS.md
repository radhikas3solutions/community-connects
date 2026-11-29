# Vendor Social Inbox and Consumer Referral Importer

Two modules on top of the AskMitra Marketplace (vendor storefronts, formerly "Shop"):

- **Vendor Unified Social Inbox**: a shop connects its WhatsApp Business number and Instagram
  professional account, then reads and answers customers from one inbox in AskMitra, with
  AI-suggested replies, enquiry categories, a customer list, quotations, follow-up reminders and
  analytics.
- **Consumer AI Referral Importer**: members forward a recommendation ("try Lakshmi Tailors,
  9876…") or a business-card photo to AskMitra's own WhatsApp number. AskMitra extracts the business,
  saves it privately for that member, and lets them recommend it to the community, which then goes
  through moderation and the business's own consent before anything is public.

Status: **Phases 0 and 1 are live (merged 2026-11-29). Phase 2 (WhatsApp inbox) is built on
`feature/inbox-phase2`, works end to end in mock mode, and goes live after Meta setup.**

## What exists today (checked 2026-11-29)

| Area | Today |
|---|---|
| Stack | FastAPI + SQLAlchemy + Alembic on Fly.io (`askmitra-api`); Next.js 16 + Tailwind on Vercel; Supabase Postgres (PostGIS), Auth and Storage; Claude for AI; Stripe (test mode, off) |
| Shops | Storefronts, items, photos, plans and boosts, a per-shop "Messages" inbox for questions sent through the site form |
| WhatsApp | Only `wa.me` links (Call / WhatsApp buttons, "Ask on WhatsApp" with the item pre-filled). No WhatsApp Business API, no webhooks, nothing sent or received through Meta |
| Instagram | A profile link only |
| Email | Resend: shops are emailed about new site messages (deployed; turned on once `RESEND_API_KEY` holds a real key) |
| Background jobs, queues | None. Everything runs inside the request |
| Webhooks | Stripe only (signature-checked, `stripe_events` for idempotency) |
| Directory | Member-submitted businesses with moderation; "claiming" a listing is planned, not built |
| Referrals, CRM, quotations, reminders | None |

None of the requested inbox or referral features exist yet.

### Stack decisions (agreed)

The brief mentioned Bootstrap and AWS; AskMitra uses neither, so the modules follow the existing
stack:

| Brief | Built with | Why |
|---|---|---|
| Bootstrap screens | Next.js + Tailwind, responsive, English + Telugu | Matches every other page; no second CSS framework |
| AWS SQS | `jobs` table in Postgres, claimed with `FOR UPDATE SKIP LOCKED`, run by a Fly worker process (`python -m app.worker`) | No new cloud account; transactional with the data it changes. A `JobQueue` interface keeps an SQS adapter a drop-in later |
| AWS S3 | Supabase Storage, private buckets, signed URLs | Already used for photos. A `MediaStore` interface keeps S3 a drop-in |
| Tenant access control | A shop (`vendors` row) is the tenant; `vendor_members` gives roles | Already enforced for items and messages |

### Naming (agreed)

- **Shop → Marketplace**: vendor storefronts and items. URLs move from `/shop/...` to
  `/marketplace/...`; old links redirect permanently.
- **Browse → Classifieds**: the people-to-people listings (for sale, free, wanted) at `/listings`,
  so "Marketplace" means one thing only.
- Internal names (`vendors`, `products`, category kind `shop`) stay, to avoid a risky data migration.

## Rules that are never broken

1. **Official APIs only.** WhatsApp Business Cloud API and the Instagram API through Meta. No
   unofficial WhatsApp libraries, no WhatsApp Web automation, no reading anyone's chats.
2. **No group scraping.** The referral bot only sees messages a member sends or forwards to it,
   one-to-one. It is never added to groups, and refuses group invites.
3. **Nothing private is published automatically.** Forwarded messages, phone numbers and emails
   found in them stay private to the member who sent them. A business becomes public only after
   moderation **and** the business's own consent (or it was already public in the directory).
4. **No made-up business details.** The AI only extracts what is in the message or image. Missing
   fields stay empty; every extracted field keeps the text it came from; uncertain fields are
   flagged for the member to confirm.
5. **Messaging windows are enforced in code**, not just in the UI (see below).
6. **Credentials are encrypted** at rest and never returned by any API or written to logs.

## Messaging-window policy

| Channel | Free-form reply allowed | Outside the window |
|---|---|---|
| WhatsApp | Within 24 h of the customer's last message (the customer service window) | Only an approved message template. The reply box switches to a template picker |
| Instagram | Within 24 h of the customer's last message | Only with the `HUMAN_AGENT` tag, up to 7 days, if the app has that permission; after that, no message |
| Referral bot | Within 24 h of the member's last message | Never messages first except an approved template the member opted in to (e.g. "your recommendation was approved") |

`MessagingWindow.check(conversation, now)` runs server-side before every send and returns
`free_form`, `template_only`, `human_agent` or `closed`; the API refuses anything else with
`409 window_closed`. Quotations and follow-up reminders go through the same check, so a reminder
due outside the window becomes a template or a task for the shop, never a silent free-form send.

## Phases

Every phase ships behind a feature flag, is tested in **mock mode** first, and leaves existing
features untouched. **Approval is needed before each phase from Phase 2.**

### Phase 0: Marketplace naming ✅ (this branch)
- Shop → Marketplace across the site, menus, page titles, metadata and both languages; Browse →
  Classifieds.
- `/shop/*` → `/marketplace/*` with permanent redirects; vendor dashboard wording updated.
- **Done when**: every old `/shop` URL redirects; the menu, page titles and section headings say Marketplace / Classifieds in English and
  Telugu (individual stores are still "shops"); e2e and unit tests pass.

### Phase 1: Foundation ✅ (this branch; no Meta account needed)
- `app/core/crypto.py`: Fernet/MultiFernet encryption for tokens (`ENCRYPTION_KEYS`, rotation by
  adding a new key first).
- `app/services/meta/signature.py`: `X-Hub-Signature-256` HMAC-SHA256 check against the app secret,
  constant-time; GET verification with `hub.verify_token`.
- `webhook_events` table: every inbound payload stored once, keyed by provider + event id
  (idempotency); raw payload purged after the retention period.
- `jobs` table + `JobQueue` (Postgres, `SKIP LOCKED`, retries with backoff, dead-letter after N
  tries) + worker entry point.
- `MediaStore` interface (Supabase Storage now).
- `consent_events` table: append-only audit of every consent given or withdrawn (who, what,
  scope, when, how).
- `MetaClient` interface with `HttpMetaClient` and `MockMetaClient` (mock mode, `META_MODE=mock`):
  records sends, returns fake message ids, and can replay sample webhooks.
- Webhook endpoints `GET/POST /api/v1/webhooks/meta`: verify, check the signature, store, enqueue,
  answer 200 fast.
- Retention job: purges expired raw payloads and media.
- **Done when**: tests cover encryption round-trip and rotation, bad and good signatures, duplicate
  webhook delivered twice is processed once, job retry and dead-letter, retention purge.

### Phase 2: Vendor inbox (WhatsApp first) ✅ built (mock mode)
- Meta Embedded Signup in the vendor dashboard (Facebook Login for Business with the Embedded
  Signup configuration), including **coexistence** onboarding for numbers already on the WhatsApp
  Business app where Meta supports it; store the business token (encrypted), WABA id and phone
  number id; subscribe the app to the WABA; register the number.
- Tables: `channel_accounts`, `contacts` (the shop's customer list), `conversations`, `messages`,
  `message_templates`.
- Inbound messages (text, image, audio, document, location, contacts, interactive replies), status
  updates (sent, delivered, read, failed), coexistence echoes and history sync.
- Inbox screens: conversation list with filters, thread view, reply box with the window badge,
  template picker, assign to a team member, open/closed status, unread counts.
- **Done when**: in mock mode and with a Meta test number, a customer message appears in the inbox
  within 5 s, a reply inside 24 h is delivered, a reply after 24 h is refused unless it is a
  template, and a webhook replayed twice creates one message.

### Phase 3: Instagram, AI assist and CRM
- Instagram professional account authorization (Instagram API with Instagram Login), DMs into the
  same inbox, story mentions and replies as messages, HUMAN_AGENT tag handling.
- AI: suggested replies (English/Telugu, grounded in the shop's items and prices, never inventing a
  price or stock), enquiry category (price, availability, order, catering, complaint, other),
  language detection. The shop always presses Send; nothing is sent automatically.
- Customer list: name, channels, tags, notes, consent to marketing (logged), order history from
  quotations.

### Phase 4: Quotations, reminders, analytics
- Quotations: line items from the shop's items, totals, validity date, PDF, send as a WhatsApp
  document or template; accepted / declined / expired.
- Follow-up reminders: per conversation or quotation, run by the worker, delivered to the shop
  (email and in-app); customer-facing follow-ups only through the window check.
- Analytics: first-response time, open conversations, enquiries by category and channel,
  quotation conversion, busiest hours.

### Phase 5: Referral bot (consumer module)
- AskMitra's own WhatsApp number (a separate phone number on AskMitra's WABA).
- Members link the number to their account once (a code sent from the website), then forward
  text, images, business cards (photo) and shared contacts (vCards) to it.
- Pipeline (worker): download media into a private bucket → Claude vision/text extraction into a
  strict schema (name, category, phone, WhatsApp, email, website, Instagram, address, city,
  languages, services, prices mentioned, source snippet per field, confidence) → English/Telugu
  normalisation → duplicate check (phone digits, website domain, name trigram + city) against the
  directory, marketplace and the member's own saves → reply in the chat with what was found.
- Private saves ("My recommendations") on the website; edit, delete, add a note.
- "Recommend to the community": the member confirms the details, ticks that they personally used
  the business, and the entry goes to the moderation queue without the forwarded text or any
  private numbers.
- Vendor consent and claiming: before a recommended business is public, AskMitra contacts it only
  through a public channel or an approved template it can opt out of; the business can approve,
  correct, or ask for removal, and can claim the listing (verified by a code to the listed
  number or email). Every step is in `consent_events`.

### Phase 6: Mobile sharing
- Web Share Target in the PWA manifest, so on Android (Chrome) "Share → AskMitra" sends text or an
  image straight into the importer. iOS Safari does not support Web Share Target; iPhone users
  forward to the WhatsApp bot instead.
- Native apps (planned, not built): Android share intent (`ACTION_SEND` for `text/plain` and
  `image/*`) and an iOS Share Extension posting to the same importer API with the member's token.

## Data model (new tables)

| Table | Purpose | Tenant key |
|---|---|---|
| `webhook_events` | Raw inbound events, idempotency, retention | provider + event id (unique) |
| `jobs` | Background work | none (system) |
| `consent_events` | Append-only consent audit | subject (vendor, profile, or phone hash) |
| `channel_accounts` | A shop's connected WhatsApp number or Instagram account; encrypted token | `vendor_id` |
| `contacts` | A shop's customers | `vendor_id` |
| `conversations` | One per contact + channel account; window timestamps | `vendor_id` |
| `messages` | Inbound/outbound, provider id (unique), status, media | `vendor_id` |
| `message_templates` | Synced approved templates | `vendor_id` |
| `quotations`, `quotation_items` | Quotes | `vendor_id` |
| `reminders` | Follow-ups | `vendor_id` |
| `bot_links` | A member's WhatsApp number ↔ account (number stored hashed + encrypted) | `profile_id` |
| `referral_imports` | One forwarded item: status, media, extraction, duplicates found | `profile_id` |
| `saved_businesses` | A member's private saves | `profile_id` |
| `community_recommendations` | Submitted for moderation | moderation |

Every query on a vendor table filters by a `vendor_id` the caller is a member of; every query on a
member table filters by the caller's `profile_id`; staff routes need `moderator` or `admin`. Tests
check that one shop cannot read another shop's conversations.

## Retention

| Data | Kept for |
|---|---|
| Raw webhook payloads | 30 days |
| Referral media (forwarded images, cards) | 90 days, or until the member deletes the import |
| Referral source text | Until the member deletes it; never published |
| Inbox messages and media | While the shop is active; deleted 90 days after the shop disconnects the channel or closes |
| Consent events | 6 years (audit) |
| Dead-lettered jobs | 30 days |

## Environment variables

| Variable | Used for | Phase |
|---|---|---|
| `ENCRYPTION_KEYS` | Comma-separated Fernet keys, newest first. Generate: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` | 1 |
| `META_MODE` | `mock` (default) or `live` | 1 |
| `META_APP_ID` | Meta app id | 2 |
| `META_APP_SECRET` | Webhook signatures and token exchange (secret) | 1 |
| `META_WEBHOOK_VERIFY_TOKEN` | Webhook GET verification (secret, any random string) | 1 |
| `META_GRAPH_VERSION` | e.g. `v23.0` | 2 |
| `META_EMBEDDED_SIGNUP_CONFIG_ID` | Facebook Login for Business configuration id (the API hands it to the website) | 2 |
| `INBOX_ENABLED_SHOPS` | Feature flag: comma-separated shop slugs, or `*` for all. Empty = inbox hidden | 2 |
| `META_SYSTEM_USER_TOKEN` | AskMitra's own WABA (referral bot) (secret) | 5 |
| `REFERRAL_BOT_PHONE_NUMBER_ID` | AskMitra bot number | 5 |
| `INSTAGRAM_APP_ID`, `INSTAGRAM_APP_SECRET` | Instagram Login | 3 |
| `MEDIA_BUCKET_INBOX`, `MEDIA_BUCKET_REFERRALS` | Private Supabase buckets | 2, 5 |
| `RETENTION_WEBHOOK_DAYS`, `RETENTION_REFERRAL_MEDIA_DAYS` | Overrides | 1 |

Secrets go in with `fly secrets set`, never in `fly.toml` or the repo.

## Meta configuration (do this before Phase 2 goes live)

Long lead times: business verification and app review can take days to weeks. Start early.

1. **Meta Business portfolio** for the company that runs AskMitra; complete **business
   verification** (legal name, address, documents, domain `askmitra.ai`).
2. **Meta app** (developers.facebook.com → Create app → type *Business*), linked to the portfolio.
   Add products: **WhatsApp**, **Facebook Login for Business**, **Instagram** (API with Instagram
   Login), **Webhooks**.
3. **Tech Provider**: in the WhatsApp product, finish the steps to become a Tech Provider so shops
   can onboard their own numbers through Embedded Signup.
4. **Embedded Signup configuration**: Facebook Login for Business → Configurations → create one
   for WhatsApp Embedded Signup; enable coexistence (WhatsApp Business app onboarding) if offered
   in your region. Copy the configuration id.
5. **Webhooks**: callback `https://api.askmitra.ai/api/v1/webhooks/meta`, verify token =
   `META_WEBHOOK_VERIFY_TOKEN`. Subscribe the WhatsApp Business Account object to `messages`,
   `message_template_status_update`, `account_update`, and for coexistence `history`,
   `smb_app_state_sync`, `smb_message_echoes`. Subscribe Instagram to `messages`,
   `messaging_postbacks`, `messaging_seen`.
6. **Permissions for App Review** (with screencasts from mock mode and a test number):
   `whatsapp_business_management`, `whatsapp_business_messaging`, `business_management`,
   `instagram_business_basic`, `instagram_business_manage_messages`, and optionally Human Agent.
7. **Referral bot number**: add a second phone number to AskMitra's own WABA, set the display name
   "AskMitra", create a system user with a permanent token, and submit opt-in templates (e.g.
   `referral_approved`, `link_code`).
8. **Domains and policies**: privacy policy and terms URLs on askmitra.ai describing the inbox and
   the referral bot (what is stored, retention, deletion), and a data deletion URL.
9. Check Meta's current coexistence availability and messaging pricing for the US and India before
   launch; they change.

## Phase 2 in practice

- Turn it on for one shop: `fly secrets set INBOX_ENABLED_SHOPS=zuriqstudio ENCRYPTION_KEYS=<key> -a askmitra-api`.
- The shop owner opens **My shop → Social inbox**. In mock mode the button reads "Connect a test number";
  "Send a test message" then plays a customer writing in, through the real webhook pipeline.
- Live: set `META_MODE=live`, `META_APP_ID`, `META_APP_SECRET`, `META_WEBHOOK_VERIFY_TOKEN`,
  `META_EMBEDDED_SIGNUP_CONFIG_ID`. The button opens Meta's Embedded Signup; with "I use this number in
  the WhatsApp Business app" ticked it runs the coexistence flow and the number is not re-registered.
- API: `GET /vendors/{id}/inbox/status`, `POST …/whatsapp/connect`, `DELETE …/accounts/{id}`,
  `GET …/conversations`, `GET|PATCH …/conversations/{id}`, `POST …/conversations/{id}/read`,
  `POST …/conversations/{id}/messages` (409 `window_closed` outside the window), `GET …/templates`,
  `POST …/templates/sync`, `POST …/try` (mock only).
- Access: shop members only. AskMitra moderators can't read shops' customer chats. Connecting and
  disconnecting is owner-only. Disconnecting deletes the token; past chats stay.

## Mock integration mode

`META_MODE=mock` (the default everywhere except production once live):
- Sending uses `MockMetaClient`: nothing leaves the server; messages get ids like `mock.wamid.…`
  and a delivered status is simulated.
- Embedded Signup returns a fake WABA and phone number so the dashboard flow can be clicked through.
- `POST /api/v1/dev/meta/simulate` (staff only, mock mode only) injects a sample inbound message,
  image, vCard or status update through the same signed webhook path.
- Tests use mock mode exclusively; no test calls Meta.

## Deployment

1. Merge the phase's branch after CI passes (CI runs lint, typecheck, unit and PostGIS tests, and
   checks migrations are reversible).
2. The API deploys itself after CI on `main` (`deploy-api.yml`), runs `alembic upgrade head` as the
   release command, and the website deploys on Vercel.
3. Worker: a second Fly process group `worker` (`python -m app.worker`), same image; scale with
   `fly scale count worker=1`.
4. Secrets: set the Phase's variables with `fly secrets set` (API) and in Vercel (website
   `NEXT_PUBLIC_*`). Generate `ENCRYPTION_KEYS` once and keep a copy in the team password manager.
5. Turn the feature flag on for one test shop, check, then for everyone.
6. Rollback: `fly releases rollback`; migrations are reversible; flags off hides the screens.

## Acceptance criteria (whole programme)

- No message is sent outside its window except an approved template or a valid HUMAN_AGENT send;
  enforced by the API and covered by tests.
- Every webhook is signature-checked; an unsigned or wrongly signed call gets 401 and is not stored.
- The same webhook delivered N times produces exactly one message or import.
- Tokens are encrypted in the database and never appear in API responses or logs.
- A member of shop A cannot see, reply to or export anything of shop B (tested).
- Forwarded referral content is never public; a recommendation becomes public only after
  moderation and business consent, and every consent step is in `consent_events`.
- The AI never fills a field that isn't supported by the source; every extracted field shows its
  source snippet; tests use fixtures with missing fields.
- Existing features (classifieds, directory, marketplace, ask, billing, messages form) pass their
  existing tests unchanged.
- English and Telugu on every new screen; usable at 360 px wide.
