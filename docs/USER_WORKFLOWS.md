# User workflows

✅ built today · ⬜ proposed.

## Post an item (✅, extended later)

1. ✅ Tap Donate, Rent or Sell (or "Post") → `/sell?type=free|rent|sell`.
2. ✅ Add up to 5 photos and an optional note → AI writes an English + Telugu draft with category
   (incl. subcategory), condition and price suggestion.
3. ✅ Review and edit; set town/ZIP or pick a spot on the map → publish.
4. ⬜ Phase 1: add more intentions to the same item (e.g. also rent it out), fill category
   attributes, confirm the AI condition assessment.

## Contact a poster (⬜ P0, Sprint 1)

1. Buyer opens a listing → "Message" (signed in; sign-in keeps the return link).
2. A conversation is created for (listing, buyer); first message sent.
3. Poster gets an in-app notification and an email (Resend); replies in `/messages`.
4. Either side can mark the item reserved / sold / given (owner only), which updates the listing.
5. Abuse: report a conversation; staff see it in the moderation queue.

## Rent an item (⬜ Phase 2)

1. Discover → choose dates → availability check → price breakdown (rate × period + fees + deposit).
2. Submit request → owner approves or rejects → renter confirms → agreement acknowledged.
3. Before photos (private) → check-out → reminders → return → after photos → owner inspection.
4. Dispute if needed (staff resolve) → complete → both review.
5. No overlap: a database exclusion constraint rejects overlapping confirmed bookings, even when two
   requests are approved at the same moment.

## Donate an item (🟡 → ⬜ Phase 3)

1. ✅ Post a free item ("Donate it free").
2. ⬜ Neighbours request it with a short note; the donor chooses a recipient (recipient names are
   never public).
3. ⬜ Reserved → pickup time agreed in messages → handover confirmed by both → history.
4. ⬜ No fees; copy never claims tax deductibility for person-to-person gifts.

## Run a charity drive (⬜ Phase 3)

1. Organisation registers; staff verify documents (private storage) → verified badge.
2. Create a campaign: dates, collection location, requested items with targets, volunteer needs,
   optional external fundraising link.
3. Community pledges items or volunteers; organiser updates received quantities and posts updates.

## Claim a business (⬜ Phase 4)

1. Owner finds their directory entry → "Claim" → verification (phone/email code or documents).
2. Staff approve → owner can edit, add a storefront (existing `vendors.business_id`), see leads.

## Ask Mitra (✅, extended later)

1. ✅ Ask in English or Telugu ("dentist near Aldie", "free crib").
2. ✅ The assistant searches real records with tools and shows them as cards; it never invents
   entries and falls back to all categories when a category search is empty.
3. ⬜ Add product, rental-by-date, price and campaign search tools.
