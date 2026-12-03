import type { Metadata } from "next";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getCategories } from "@/lib/api";
import { vendorName } from "@/lib/shop";
import { requireMyVendor } from "../load";
import { StorefrontForm } from "../StorefrontForm";
import { VendorNav } from "../VendorNav";
import { PhotoUpload } from "./PhotoUpload";

export const metadata: Metadata = { title: "Shop details" };

export default async function StorefrontSettingsPage() {
  const [{ lang, t }, { vendor }, cats] = await Promise.all([
    getDictionary(),
    requireMyVendor("/vendor/storefront"),
    getCategories("shop"),
  ]);
  const f = t.vendor.form;

  return (
    <Container className="max-w-3xl py-8">
      <h1 className="mb-4 text-3xl font-bold" lang={lang}>
        {vendorName(vendor, lang)}
      </h1>
      <VendorNav vendor={vendor} t={t.vendor} current="storefront" planLabel={`${t.plans.nav} · ${t.plans.names[vendor.plan]}`} teamLabel={t.team.nav} />
      <div className="grid gap-6 sm:grid-cols-[auto_1fr]" lang={lang}>
        <PhotoUpload vendorId={vendor.id} kind="logo" current={vendor.logo_url} label={f.logo} t={f} />
        <PhotoUpload vendorId={vendor.id} kind="banner" current={vendor.banner_url} label={f.banner} t={f} />
      </div>
      <StorefrontForm vendor={vendor} categories={cats.data} lang={lang} t={f} />
    </Container>
  );
}
