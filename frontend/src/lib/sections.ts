import "server-only";

import { searchListings, searchProducts } from "@/lib/api";
import type { Category, Listing } from "@/lib/types";

/**
 * The homepage's marketplace sections, built from existing listing types and categories (no new
 * data yet; see docs/HOMEPAGE_REDESIGN_PLAN.md, phase H1):
 * Give Back = free items; Share = wanted posts and free items; RentVogue = rentals in clothing and
 * jewellery; Rent & Borrow = every other rental; Sell New = shop products; Buy = pre-owned for sale.
 */

/** Categories whose rentals belong in RentVogue (a parent includes its subcategories). */
export const RENTVOGUE_CATEGORIES = ["clothing", "jewelry"];

/** Ids of the RentVogue categories and their subcategories. */
export function rentVogueIds(categories: Category[]): Set<number> {
  const roots = categories.filter((c) => RENTVOGUE_CATEGORIES.includes(c.slug)).map((c) => c.id);
  return new Set([...roots, ...categories.filter((c) => c.parent_id != null && roots.includes(c.parent_id)).map((c) => c.id)]);
}

const newestFirst = (a: Listing, b: Listing) => b.created_at.localeCompare(a.created_at);

export async function giveItems(limit: number) {
  return searchListings({ listing_type: "free", sort: "newest", limit: String(limit) });
}

export async function shareItems(limit: number) {
  const [wanted, free] = await Promise.all([
    searchListings({ listing_type: "buy", sort: "newest", limit: String(limit) }),
    searchListings({ listing_type: "free", sort: "newest", limit: String(limit) }),
  ]);
  return { wanted, free, ok: wanted.ok && free.ok };
}

export async function rentVogueItems(limit: number): Promise<{ items: Listing[]; ok: boolean }> {
  const pages = await Promise.all(
    RENTVOGUE_CATEGORIES.map((category) =>
      searchListings({ listing_type: "rent", category, sort: "newest", limit: String(limit) }),
    ),
  );
  const items = pages.flatMap((p) => p.data.items).sort(newestFirst).slice(0, limit);
  return { items, ok: pages.every((p) => p.ok) };
}

/** Rentals outside RentVogue. Fetches extra so filtering out outfits still fills the row. */
export async function rentalItems(limit: number, categories: Category[]): Promise<{ items: Listing[]; ok: boolean }> {
  const fashion = rentVogueIds(categories);
  const page = await searchListings({ listing_type: "rent", sort: "newest", limit: String(Math.min(limit * 3, 100)) });
  const items = page.data.items.filter((l) => !l.category || !fashion.has(l.category.id)).slice(0, limit);
  return { items, ok: page.ok };
}

export async function newProducts(limit: number) {
  return searchProducts({ sort: "newest", limit: String(limit) });
}

export async function preOwnedItems(limit: number) {
  return searchListings({ listing_type: "sell", sort: "newest", limit: String(limit) });
}
