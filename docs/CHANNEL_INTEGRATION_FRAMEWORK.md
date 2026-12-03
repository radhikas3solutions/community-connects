# Channel integration framework (proposed)

Nothing here is built. Today the only external channel is the WhatsApp Business inbox (messaging,
not catalogue). The framework reuses existing pieces: `core/crypto.py` (encrypted tokens),
`webhook_events` (signed, de-duplicated events) and `jobs` (durable queue with retries).

## Capability matrix (to verify with each provider before building)

| Channel | Connect | Import catalogue | Publish / update | Inventory sync | Import orders | Webhooks | Notes |
|---|---|---|---|---|---|---|---|
| AskMitra (native) | — | — | ✅ | ✅ | ✅ | — | First channel |
| Shopify | OAuth app | Admin API | Admin API | Inventory API | Orders API | Yes | **Phase 5 first**; needs a Shopify Partner app |
| WooCommerce | REST keys per store | REST API | REST API | REST API | REST API | Yes | **Phase 5 first** |
| eBay | OAuth | Sell APIs | Sell Inventory API | Yes | Fulfillment API | Notifications | Developer program approval |
| Etsy | OAuth | Open API v3 | Listings API | Yes | Receipts API | Limited | App approval; handmade/vintage rules |
| Amazon | SP-API | Yes | Listings API | Yes | Orders API | Notifications | Seller account + developer registration |
| Walmart Marketplace | API keys | Yes | Items API | Yes | Orders API | Yes | Approved sellers only |
| TikTok Shop | OAuth | Yes | Yes | Yes | Yes | Yes | Partner approval |
| Meta Commerce / Instagram Shopping | Meta app | Catalog API | Catalog API | Partial | Limited | Yes | Eligibility and app review |
| Facebook Marketplace | — | — | **No general API for individuals** | — | — | — | Out of scope; share-a-link only |
| WhatsApp Business | Embedded Signup ✅ | Catalogue (Commerce) | Partial | — | — | ✅ | Messaging built; catalogue later |

Only operations marked as supported by official APIs, for authorised accounts, are enabled. No
scraping or automated browser posting.

## Data model

`sales_channels` (provider, capabilities) · `channel_connections` (business, encrypted
credentials, status, last sync) · `channel_category_mappings` · `channel_product_mappings`
(internal variant ↔ external id/SKU) · `channel_listings` (status: draft, ready, publishing,
published, update pending, failed, unpublished, archived; channel price) · `channel_sync_jobs` ·
`channel_sync_events` (reuse `webhook_events`) · `channel_sync_errors`.

## Sale on an external channel → inventory

1. Verified webhook (or polled order) stored once in `webhook_events` (unique provider event id).
2. Job claims it; out-of-order guard via the provider's `updated_at`/version per order.
3. Match external SKU → variant; record the order.
4. Inventory movement + balance update in one transaction (no negatives).
5. Queue inventory updates to the other connected channels; unpublish where stock is zero and the
   provider supports it.
6. Notify the seller; record the result. Failures retry with exponential backoff, then go to a
   dead-letter state shown on the Sales Channels screen.
7. A nightly reconciliation job compares channel stock with AskMitra and reports drift.

Synchronisation is "near real-time where the provider sends webhooks", never promised as instant.
