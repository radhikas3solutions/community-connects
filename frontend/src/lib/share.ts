import { SITE_URL } from "@/lib/env";
import { formatPrice, localized } from "@/lib/format";
import { businessName } from "@/lib/directory";
import { productPrice, productTitle, vendorName } from "@/lib/shop";
import type { Dictionary } from "@/i18n/dictionaries";
import type { ShareLabels } from "@/components/ShareListing";
import type { Business, Language, Listing, Product } from "@/lib/types";

const typeEmoji: Record<Listing["listing_type"], string> = { free: "🆓", sell: "🏷️", buy: "🔎", rent: "🔑" };

/**
 * Public link to a listing. It carries the language so the person (and WhatsApp's preview
 * fetcher, which has no language cookie) sees the listing in the language it was shared in.
 */
export function listingShareUrl(id: string, lang: Language) {
  return `${SITE_URL}/listings/${id}?lang=${lang}`;
}

/** Stable image URL for link previews; redirects to a fresh signed photo URL. */
export function listingCoverUrl(id: string) {
  return `${SITE_URL}/listings/${id}/cover`;
}

/** Ready-to-send message, e.g. "🆓 Natural wood baby crib\nFree · Herndon\nhttps://…". */
export function listingShareText(listing: Listing, lang: Language) {
  const title = localized(listing.title_en, listing.title_te, lang);
  const details = [formatPrice(listing, lang), listing.city].filter(Boolean).join(" · ");
  return `${typeEmoji[listing.listing_type]} ${title}\n${details}\n${listingShareUrl(listing.id, lang)}`;
}

export const businessShareUrl = (id: string, lang: Language) => `${SITE_URL}/directory/${id}?lang=${lang}`;

/** e.g. "🍽️ Godavari Kitchen\nRestaurants · Ashburn\nhttps://…" */
export function businessShareText(b: Business, lang: Language) {
  const category = b.category ? (lang === "te" ? b.category.name_te : b.category.name_en) : null;
  const details = [category, b.city].filter(Boolean).join(" · ");
  return `${b.category?.icon ?? "📍"} ${businessName(b, lang)}\n${details}\n${businessShareUrl(b.id, lang)}`;
}

export const productShareUrl = (p: Pick<Product, "id" | "vendor">, lang: Language) =>
  `${SITE_URL}/marketplace/${p.vendor.slug}/${p.id}?lang=${lang}`;

/** e.g. "🛍️ Kalamkari silk saree\n$120 · Zuriq Studio\nhttps://…" */
export function productShareText(p: Product, lang: Language) {
  const details = [productPrice(p, lang), vendorName(p.vendor, lang)].filter(Boolean).join(" · ");
  return `${p.category?.icon ?? "🛍️"} ${productTitle(p, lang)}\n${details}\n${productShareUrl(p, lang)}`;
}

/** Labels for <ShareListing>, with a section title of the caller's choosing. */
export function shareLabels(t: Dictionary, title: string): ShareLabels {
  const d = t.detail;
  return {
    title,
    whatsapp: d.shareWhatsapp,
    copy: d.copyLink,
    copied: d.copied,
    sharePhoto: d.sharePhoto,
    downloadPhoto: d.downloadPhoto,
    copyCaption: d.copyCaption,
    captionCopied: d.captionCopied,
    photoHint: d.photoHint,
    photoFailed: d.photoFailed,
  };
}
