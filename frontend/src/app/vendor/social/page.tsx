import type { Metadata } from "next";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { vendorName } from "@/lib/shop";
import { requireMyVendor } from "../load";
import { VendorNav } from "../VendorNav";
import { SocialInbox } from "./SocialInbox";

export const metadata: Metadata = { title: "Social inbox" };

export default async function SocialInboxPage() {
  const [{ lang, t }, { vendor }] = await Promise.all([getDictionary(), requireMyVendor("/vendor/social")]);
  const s = t.vendor.social;
  return (
    <Container className="py-8">
      <h1 className="mb-4 text-3xl font-bold" lang={lang}>
        {vendorName(vendor, lang)}
      </h1>
      <VendorNav vendor={vendor} t={t.vendor} current="social" planLabel={`${t.plans.nav} · ${t.plans.names[vendor.plan]}`} teamLabel={t.team.nav} />
      {vendor.inbox_enabled ? (
        <SocialInbox vendorId={vendor.id} lang={lang} />
      ) : (
        <p className="rounded-xl border border-dashed border-line p-8 text-center text-muted" lang={lang}>
          {s.off}
        </p>
      )}
    </Container>
  );
}
