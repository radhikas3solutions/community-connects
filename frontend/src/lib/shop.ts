import { localized } from "@/lib/format";
import type { Language, Product, VendorSummary } from "@/lib/types";

export const vendorName = (v: Pick<VendorSummary, "name" | "name_te">, lang: Language) =>
  (lang === "te" && v.name_te) || v.name;

export const productTitle = (p: Pick<Product, "title_en" | "title_te">, lang: Language) =>
  localized(p.title_en, p.title_te, lang);

export const productDescription = (p: Pick<Product, "description_en" | "description_te">, lang: Language) =>
  localized(p.description_en, p.description_te, lang);

export function money(cents: number, lang: Language, currency = "USD") {
  return new Intl.NumberFormat(lang === "te" ? "te-IN" : "en-US", {
    style: "currency",
    currency,
    maximumFractionDigits: cents % 100 === 0 ? 0 : 2,
  }).format(cents / 100);
}

/** "$18", "$18 per person", or null when the vendor asks buyers to enquire. */
export function productPrice(p: Pick<Product, "price_cents" | "currency" | "price_unit">, lang: Language) {
  if (p.price_cents == null) return null;
  return [money(p.price_cents, lang, p.currency), p.price_unit].filter(Boolean).join(" ");
}

/** Dollars typed in a form ("18.50") to cents; "" -> null. NaN when not a number. */
export function toCents(value: string): number | null {
  const v = value.trim().replace(/[$,]/g, "");
  if (v === "") return null;
  const n = Number(v);
  return Number.isFinite(n) && n >= 0 ? Math.round(n * 100) : Number.NaN;
}

export const fromCents = (cents: number | null) => (cents == null ? "" : String(cents / 100));

export const instagramHref = (handle: string) => `https://www.instagram.com/${encodeURIComponent(handle)}/`;

/** "Dec 28, 2026" / Telugu equivalent, for plan and boost dates. */
export const shortDate = (iso: string, lang: Language) =>
  new Date(iso).toLocaleDateString(lang === "te" ? "te-IN" : "en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
