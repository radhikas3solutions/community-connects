import { localized } from "@/lib/format";
import type { Business, Language } from "@/lib/types";

export const businessName = (b: Pick<Business, "name" | "name_te">, lang: Language) =>
  (lang === "te" && b.name_te) || b.name;

export const businessDescription = (b: Business, lang: Language) =>
  localized(b.description_en, b.description_te, lang);

const digits = (phone: string) => phone.replace(/\D/g, "");

/** `tel:` link; keeps a leading + for international numbers. */
export const telHref = (phone: string) => `tel:${phone.trim().startsWith("+") ? "+" : ""}${digits(phone)}`;

/**
 * WhatsApp link that opens WhatsApp with `text` ready to send, to `phone` or (without one) to
 * the chat picker, where people can tick several chats and groups. Uses api.whatsapp.com rather
 * than wa.me: wa.me's redirect turns newer emoji (🥻, 🆓) into "�".
 * Needs the full international number; bare 10-digit numbers are taken as US (+1).
 */
export function whatsappSendHref({ phone, text }: { phone?: string; text?: string }) {
  const params = new URLSearchParams();
  if (phone) {
    const d = digits(phone);
    params.set("phone", d.length === 10 ? `1${d}` : d);
  }
  if (text) params.set("text", text);
  return `https://api.whatsapp.com/send?${params.toString().replace(/\+/g, "%20")}`;
}

/** WhatsApp chat link; `text` pre-fills the customer's first message. */
export const whatsappChatHref = (phone: string, text?: string) => whatsappSendHref({ phone, text });

/** Google Maps search for a business's street address; null for individuals / no address. */
export function directionsHref(b: Business) {
  if (!b.address) return null;
  const query = [b.address, b.city, "VA", b.zip_code].filter(Boolean).join(", ");
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query)}`;
}

export const menuPrice = (cents: number | null) =>
  cents == null ? "" : `$${(cents / 100).toFixed(cents % 100 === 0 ? 0 : 2)}`;
