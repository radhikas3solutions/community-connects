# AI architecture

## Existing AI functionality (verified)

| Feature | Code | Model use | Guardrails |
|---|---|---|---|
| Photo → listing (classifieds) | `services/ai_listing.py`, `POST /ai/draft-listing` | Claude (`claude_model`, default `claude-opus-5-5`), images + seller note → structured JSON (titles/descriptions EN + TE, category incl. subcategory, condition, price range, confidence, problem flag) | Prohibited / no-item / unclear-photo outcomes rejected; draft status until the seller publishes; per-user hourly and daily limits |
| Ask Mitra search | `services/ai_search.py`, `POST /assistant/ask` | Claude agent with two read-only tools (`search_directory`, `search_marketplace`) and strict JSON output | Cards only from ids returned by tools in the same turn; fallback to all categories; no invented entries; rate limits |
| Directory intake assistant | `services/ai_intake.py`, `POST /assistant/directory-intake` | Conversational form-filling for directory entries | Human review queue before publishing |
| Menu reading | `services/ai_menu.py`, `POST /businesses/{id}/menu/read-photos` | Menu photos → items | Owner reviews a suggestion before saving |
| Usage and cost | `models/ai_usage.py`, `estimate_cost()` | Tokens, latency, request id, estimated cost per call | Outcome recorded (`ok`, `rejected`, `error`, `refused`) |

Pattern to keep: **the model proposes, people approve; tools are read-only and typed; outputs are
structured and validated; every call is logged with cost.**

## Proposed AI services

| Service | Inputs | Tools / data | Approval |
|---|---|---|---|
| AI Listing Studio (extend `ai_listing`) | Photos, text, barcode/ISBN, CSV rows, Shopify/WooCommerce imports | Category + attribute definitions; barcode lookup (licensed source) | Seller reviews every field; uncertainty shown; nothing published automatically |
| Listing improvement | An existing listing + its quality score | Category attributes | Side-by-side suggestion; seller accepts per field |
| Pricing suggestions | Cost, fees, shipping, own sales/rental history | Business's own orders and bookings only | Labelled "cost-based" when no history; auto-repricing off by default |
| Marketing Studio | Selected products, theme (Diwali, Sankranti, Ugadi…), channel | Catalogue | Draft + preview; approval before any external send |
| Business Assistant | Owner's questions | Typed tools scoped to one business: sales summary, slow movers, bookings by date, open inquiries, low stock, incomplete listings, expenses. **No SQL, no unrestricted writes** | Consequential actions (publish, price change, cancel, message, inventory, refund) return a confirmation card the user must approve |
| Inbox assistant | A conversation | Conversation + customer record | Summary and suggested reply; the employee sends |
| Consumer search (extend Ask Mitra) | Natural language | New tools: products, rentals by dates, campaigns; filters for price, condition, verification, language | Read-only |
| Moderation | New listings, campaigns, posts | Policy list | Flags go to a human queue; appeals |
| Shared-message extraction | Pasted WhatsApp text, screenshots, links the user is allowed to share | — | Draft entry for review; personal numbers withheld unless the business consents |

## Cross-cutting rules

- **Tenant isolation:** every business-scoped tool takes the business id from the authenticated
  session, never from the model.
- **Cost control:** per-plan AI quotas from `plan_entitlements`, enforced before the call; prompt
  caching for long system prompts; cheaper models for classification-style tasks.
- **Languages:** EN + TE today; HI once the UI supports it.
- **Testing:** fakes for every model call (existing pattern), contract tests on tool schemas.
