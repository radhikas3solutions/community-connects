import type { Metadata } from "next";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getCategories } from "@/lib/api";
import { PUBLIC_API_URL, SITE_URL } from "@/lib/env";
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
      {vendor.status === "active" && (
        <section aria-labelledby="qr-heading" className="mt-6 flex flex-wrap items-center gap-4 rounded-[var(--radius-card)] border border-line bg-surface p-4" lang={lang}>
          {/* eslint-disable-next-line @next/next/no-img-element -- SVG from the API */}
          <img
            src={`${PUBLIC_API_URL}/api/v1/vendors/${vendor.slug}/qr.svg`}
            alt={f.qrTitle}
            width={128}
            height={128}
            className="size-32 rounded-lg border border-line bg-white"
          />
          <div className="min-w-0 flex-1 space-y-2 text-sm">
            <h2 id="qr-heading" className="text-lg font-bold">
              {f.qrTitle}
            </h2>
            <p className="text-muted">{f.qrHelp}</p>
            <p>
              <span className="font-medium">{f.shareLink}:</span>{" "}
              <a href={`/business/${vendor.slug}`} className="break-all text-brand-700 hover:underline">
                {`${SITE_URL.replace(/^https?:\/\//, "")}/business/${vendor.slug}`}
              </a>
            </p>
            <a
              href={`${PUBLIC_API_URL}/api/v1/vendors/${vendor.slug}/qr.svg`}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-block font-semibold text-brand-700 hover:underline"
            >
              ⬇ {f.qrDownload}
            </a>
          </div>
        </section>
      )}
      <StorefrontForm vendor={vendor} categories={cats.data} lang={lang} t={f} days={t.shop.days} closed={t.shop.closed} />
    </Container>
  );
}
