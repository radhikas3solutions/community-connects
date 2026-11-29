import { buttonClass } from "@/components/ui/Button";
import type { Dictionary } from "@/i18n/dictionaries";
import { telHref, whatsappChatHref } from "@/lib/directory";
import { instagramHref } from "@/lib/shop";
import type { Vendor } from "@/lib/types";

/** Call / WhatsApp / email / web / social buttons for a storefront. `whatsappText` pre-fills a WhatsApp message about an item. */
export function VendorContact({
  vendor,
  t,
  size = "md",
  whatsappText,
}: {
  vendor: Vendor;
  t: Dictionary["shop"];
  size?: "sm" | "md";
  whatsappText?: string;
}) {
  const v = vendor;
  const ext = { target: "_blank", rel: "noopener noreferrer nofollow" } as const;
  return (
    <div className="flex flex-wrap gap-2">
      {v.whatsapp && (
        <a href={whatsappChatHref(v.whatsapp, whatsappText)} {...ext} className={buttonClass("primary", size)}>
          💬 {whatsappText ? t.askWhatsapp : t.whatsapp}
        </a>
      )}
      {v.phone && (
        <a href={telHref(v.phone)} className={buttonClass(v.whatsapp ? "secondary" : "primary", size)}>
          📞 {t.call}
        </a>
      )}
      {v.email && (
        <a href={`mailto:${v.email}`} className={buttonClass("secondary", size)}>
          ✉️ {t.email}
        </a>
      )}
      {v.website && (
        <a href={v.website} {...ext} className={buttonClass("secondary", size)}>
          🌐 {t.website}
        </a>
      )}
      {v.instagram && (
        <a href={instagramHref(v.instagram)} {...ext} className={buttonClass("secondary", size)}>
          📸 {t.instagram}
        </a>
      )}
      {v.facebook && (
        <a href={v.facebook} {...ext} className={buttonClass("secondary", size)}>
          👍 {t.facebook}
        </a>
      )}
    </div>
  );
}

export function VendorStatusBanner({ vendor, t }: { vendor: Vendor; t: Dictionary["shop"] }) {
  if (vendor.status === "active") return null;
  const text = vendor.status === "pending_review" ? t.pending : vendor.status === "rejected" ? t.rejected : t.suspended;
  return (
    <div className="rounded-xl border border-accent-400 bg-accent-100 p-3 text-sm">
      <p className="font-semibold">{text}</p>
      {vendor.review_note && (
        <p className="mt-1">
          {t.reviewerNote} {vendor.review_note}
        </p>
      )}
    </div>
  );
}
