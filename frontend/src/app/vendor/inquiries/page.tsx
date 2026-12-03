import type { Metadata } from "next";
import Link from "next/link";
import { buttonClass } from "@/components/ui/Button";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getVendorInquiries } from "@/lib/api";
import { telHref, whatsappChatHref } from "@/lib/directory";
import { money, productTitle, vendorName } from "@/lib/shop";
import { requireMyVendor } from "../load";
import { VendorNav } from "../VendorNav";
import { InquiryActions } from "./InquiryActions";

export const metadata: Metadata = { title: "Messages" };

const STATUS_STYLE = {
  new: "bg-accent-100 text-accent-600",
  replied: "bg-brand-100 text-brand-700",
  closed: "bg-canvas text-muted",
} as const;

export default async function VendorInquiriesPage() {
  const [{ lang, t }, { session, vendor }] = await Promise.all([getDictionary(), requireMyVendor("/vendor/inquiries")]);
  const inquiries = await getVendorInquiries(session.accessToken, vendor.id);
  const v = t.vendor;
  const b = v.inbox;
  const date = (iso: string) =>
    new Date(iso).toLocaleDateString(lang === "te" ? "te-IN" : "en-US", { month: "short", day: "numeric", year: "numeric" });

  return (
    <Container className="max-w-3xl py-8">
      <h1 className="mb-4 text-3xl font-bold" lang={lang}>
        {vendorName(vendor, lang)}
      </h1>
      <VendorNav vendor={vendor} t={v} current="inquiries" planLabel={`${t.plans.nav} · ${t.plans.names[vendor.plan]}`} teamLabel={t.team.nav} />
      {inquiries.length === 0 ? (
        <p className="rounded-xl border border-dashed border-line p-8 text-center text-muted" lang={lang}>
          {b.empty}
        </p>
      ) : (
        <ul className="space-y-4">
          {inquiries.map((i) => (
            <li key={i.id} className="space-y-3 rounded-[var(--radius-card)] border border-line bg-surface p-4" lang={lang}>
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <p className="font-semibold">
                  {i.contact_name ?? "—"} · {t.shop.inquiry.kinds[i.kind]}
                </p>
                <span className="flex items-center gap-2 text-xs text-muted">
                  {date(i.created_at)}
                  <span className={`rounded-full px-2 py-0.5 font-semibold ${STATUS_STYLE[i.status]}`}>{b.statuses[i.status]}</span>
                </span>
              </div>
              {i.product && (
                <p className="text-sm">
                  <span className="text-muted">{b.about}: </span>
                  <Link href={`/marketplace/${vendor.slug}/${i.product.id}`} className="font-semibold text-brand-700 hover:underline">
                    {productTitle(i.product, lang)}
                  </Link>
                </p>
              )}
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
                {i.event_date && (
                  <>
                    <dt className="text-muted">{b.eventDate}</dt>
                    <dd>{date(`${i.event_date}T12:00:00`)}</dd>
                  </>
                )}
                {i.guest_count != null && (
                  <>
                    <dt className="text-muted">{b.guests}</dt>
                    <dd>{i.guest_count}</dd>
                  </>
                )}
                {i.budget_cents != null && (
                  <>
                    <dt className="text-muted">{b.budget}</dt>
                    <dd>{money(i.budget_cents, lang)}</dd>
                  </>
                )}
                {i.quantity != null && (
                  <>
                    <dt className="text-muted">{b.quantity}</dt>
                    <dd>{i.quantity}</dd>
                  </>
                )}
              </dl>
              <p className="whitespace-pre-line">{i.message}</p>
              <div className="flex flex-wrap gap-2">
                {i.contact_phone && (
                  <>
                    <a href={telHref(i.contact_phone)} className={buttonClass("secondary", "sm")}>
                      📞 {i.contact_phone}
                    </a>
                    <a
                      href={whatsappChatHref(i.contact_phone)}
                      target="_blank"
                      rel="noopener noreferrer"
                      className={buttonClass("secondary", "sm")}
                    >
                      💬 {t.shop.whatsapp}
                    </a>
                  </>
                )}
                {i.contact_email && (
                  <a href={`mailto:${i.contact_email}`} className={buttonClass("secondary", "sm")}>
                    ✉️ {i.contact_email}
                  </a>
                )}
              </div>
              <InquiryActions inquiry={i} t={b} />
            </li>
          ))}
        </ul>
      )}
    </Container>
  );
}
