import type { Metadata } from "next";
import Link from "next/link";
import { ButtonLink } from "@/components/ui/Button";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getVendorHub, getVendorInquiries, getVendorProducts, getVendorStats } from "@/lib/api";
import { productPrice, productTitle, vendorName } from "@/lib/shop";
import { VendorStatusBanner } from "../marketplace/VendorContact";
import { loadMyVendor } from "./load";
import { HubPanel } from "./HubPanel";
import { ShopSwitcher } from "./ShopSwitcher";
import { StatsPanel } from "./StatsPanel";
import { VendorNav, VendorStatusPill } from "./VendorNav";

export const metadata: Metadata = { title: "My shop" };

export default async function VendorDashboardPage() {
  const [{ lang, t }, { session, vendor, vendors }] = await Promise.all([getDictionary(), loadMyVendor("/vendor")]);
  const v = t.vendor;

  if (!vendor) {
    return (
      <Container className="max-w-2xl py-12 text-center" >
        <p aria-hidden className="text-6xl">
          🏪
        </p>
        <h1 className="mt-4 text-3xl font-bold" lang={lang}>
          {v.startTitle}
        </h1>
        <p className="mt-3 text-muted" lang={lang}>
          {v.startBody}
        </p>
        <ButtonLink href="/vendor/join" size="lg" className="mt-6">
          {v.start}
        </ButtonLink>
      </Container>
    );
  }

  const [products, inquiries, stats, hub] = await Promise.all([
    getVendorProducts(session.accessToken, vendor.id).catch(() => []),
    getVendorInquiries(session.accessToken, vendor.id).catch(() => []),
    getVendorStats(session.accessToken, vendor.id).catch(() => null),
    getVendorHub(session.accessToken, vendor.id).catch(() => null),
  ]);
  const fresh = inquiries.filter((i) => i.status === "new").slice(0, 5);
  const live = products.filter((p) => p.status === "active").length;

  return (
    <Container className="max-w-4xl py-8">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-3xl font-bold" lang={lang}>
          {vendorName(vendor, lang)}
        </h1>
        <div className="flex flex-wrap items-center gap-2">
          <ShopSwitcher
            shops={vendors.map((s) => ({ id: s.id, name: vendorName(s, lang) }))}
            current={vendor.id}
            label={v.hub.shop}
          />
          <VendorStatusPill vendor={vendor} t={v} />
          <ButtonLink href={`/marketplace/${vendor.slug}`} variant="secondary" size="sm">
            👀 {v.view}
          </ButtonLink>
        </div>
      </div>
      <VendorNav vendor={vendor} t={v} current="overview" planLabel={`${t.plans.nav} · ${t.plans.names[vendor.plan]}`} teamLabel={t.team.nav} />
      <div className="mb-6">
        <VendorStatusBanner vendor={vendor} t={t.shop} />
      </div>

      {hub && <HubPanel hub={hub} lang={lang} t={v.hub} />}

      <ul className="mb-8 grid gap-3 sm:grid-cols-3">
        {!hub?.catalogue && (
          <li className="rounded-[var(--radius-card)] border border-line bg-surface p-4">
            <p className="text-sm text-muted">{v.items}</p>
            <p className="text-3xl font-bold">{live}</p>
            <p className="text-xs text-muted">{v.itemCount(products.length)}</p>
          </li>
        )}
        <li className="rounded-[var(--radius-card)] border border-line bg-surface p-4">
          <p className="text-sm text-muted">{v.inquiries}</p>
          <p className="text-3xl font-bold">{vendor.new_inquiries ?? 0}</p>
          <p className="text-xs text-muted">{v.newCount(vendor.new_inquiries ?? 0)}</p>
        </li>
        <li className="flex items-center justify-center rounded-[var(--radius-card)] border border-dashed border-line p-4">
          <ButtonLink href="/vendor/products/new">➕ {v.newItem}</ButtonLink>
        </li>
      </ul>

      <StatsPanel stats={stats} lang={lang} t={t.plans} />

      <section className="mb-8">
        <div className="mb-3 flex items-baseline justify-between">
          <h2 className="text-xl font-bold" lang={lang}>
            {v.inquiries}
          </h2>
          <Link href="/vendor/inquiries" className="text-sm font-semibold text-brand-700 hover:underline">
            {t.home.seeAll}
          </Link>
        </div>
        {fresh.length ? (
          <ul className="divide-y divide-line rounded-[var(--radius-card)] border border-line bg-surface">
            {fresh.map((i) => (
              <li key={i.id} className="p-3 text-sm">
                <p className="font-semibold">
                  {i.contact_name ?? "—"} · {t.shop.inquiry.kinds[i.kind]}
                  {i.product && <span className="font-normal text-muted"> · {productTitle(i.product, lang)}</span>}
                </p>
                <p className="line-clamp-2 text-muted">{i.message}</p>
              </li>
            ))}
          </ul>
        ) : (
          <p className="rounded-xl border border-dashed border-line p-6 text-center text-sm text-muted" lang={lang}>
            {v.inbox.empty}
          </p>
        )}
      </section>

      <section>
        <div className="mb-3 flex items-baseline justify-between">
          <h2 className="text-xl font-bold" lang={lang}>
            {v.items}
          </h2>
          <Link href="/vendor/products" className="text-sm font-semibold text-brand-700 hover:underline">
            {t.home.seeAll}
          </Link>
        </div>
        {products.length ? (
          <ul className="divide-y divide-line rounded-[var(--radius-card)] border border-line bg-surface">
            {products.slice(0, 6).map((p) => (
              <li key={p.id} className="flex items-center justify-between gap-3 p-3 text-sm">
                <Link href={`/vendor/products/${p.id}`} className="min-w-0 truncate font-semibold hover:underline">
                  {productTitle(p, lang)}
                </Link>
                <span className="shrink-0 text-muted">
                  {productPrice(p, lang) ?? t.shop.askPrice} · {v.products.statuses[p.status]}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="rounded-xl border border-dashed border-line p-6 text-center text-sm text-muted" lang={lang}>
            {v.products.empty}
          </p>
        )}
      </section>
    </Container>
  );
}
