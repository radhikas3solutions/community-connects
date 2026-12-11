import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { ButtonLink } from "@/components/ui/Button";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getPlans, getSubscription, getVendorBoosts, getVendorProducts } from "@/lib/api";
import { money, productPrice, productTitle, shortDate, vendorName } from "@/lib/shop";
import { requireMyVendor } from "../load";
import { VendorNav } from "../VendorNav";
import { BoostButton } from "./BoostButton";

export const metadata: Metadata = { title: "My items" };

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

export default async function VendorProductsPage({ searchParams }: { searchParams: SearchParams }) {
  const [{ lang, t }, { session, vendor }, catalog, sp] = await Promise.all([
    getDictionary(),
    requireMyVendor("/vendor/products"),
    getPlans(),
    searchParams,
  ]);
  const [products, sub, boosts] = await Promise.all([
    getVendorProducts(session.accessToken, vendor.id),
    getSubscription(session.accessToken, vendor.id).catch(() => null),
    getVendorBoosts(session.accessToken, vendor.id).catch(() => []),
  ]);
  const v = t.vendor;
  const p = t.plans;
  // The latest end of a running (or queued) boost, per item.
  const featuredUntil = new Map<string, string>();
  for (const b of boosts) {
    if (new Date(b.ends_at) > new Date() && (featuredUntil.get(b.product_id) ?? "") < b.ends_at) {
      featuredUntil.set(b.product_id, b.ends_at);
    }
  }
  const canBoost = vendor.status === "active";
  const boostPrice =
    canBoost && vendor.my_role === "owner" && catalog.data.billing_enabled && catalog.data.boost_price_cents > 0
      ? money(catalog.data.boost_price_cents, lang)
      : null;
  const freeSlot = canBoost && (sub?.featured_left ?? 0) > 0;
  const boostLabels = {
    hint: p.boostHint(catalog.data.boost_days),
    boost: p.boost(boostPrice ?? ""),
    featureFree: p.featureFree,
    redirecting: p.redirecting,
    error: p.boostError,
  };
  const boostDone = (Array.isArray(sp.boost) ? sp.boost[0] : sp.boost) === "success";

  return (
    <Container className="max-w-4xl py-8">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-3xl font-bold" lang={lang}>
          {vendorName(vendor, lang)}
        </h1>
        <ButtonLink href="/vendor/products/new">➕ {v.newItem}</ButtonLink>
      </div>
      <VendorNav vendor={vendor} t={v} current="products" planLabel={`${t.plans.nav} · ${t.plans.names[vendor.plan]}`} teamLabel={t.team.nav} />
      {boostDone && (
        <p role="status" className="mb-4 rounded-xl border border-brand-200 bg-brand-50 p-4 text-sm text-brand-700" lang={lang}>
          {p.boostSuccess}
        </p>
      )}
      {sub && sub.hidden_by_plan > 0 && (
        <p role="status" className="mb-4 rounded-xl border border-accent-400 bg-accent-100 p-4 text-sm" lang={lang}>
          {p.hiddenByPlan(sub.hidden_by_plan)}{" "}
          <a href="/vendor/plan" className="font-semibold text-brand-700 hover:underline">
            {p.seePlans}
          </a>
        </p>
      )}
      {products.length === 0 ? (
        <p className="rounded-xl border border-dashed border-line p-8 text-center text-muted" lang={lang}>
          {v.products.empty}
        </p>
      ) : (
        <ul className="divide-y divide-line rounded-[var(--radius-card)] border border-line bg-surface">
          {products.map((item) => (
            <li key={item.id} className="flex flex-wrap items-center gap-3 p-3">
              {item.images[0] ? (
                <Image
                  src={item.images[0].url}
                  alt=""
                  width={item.images[0].width}
                  height={item.images[0].height}
                  unoptimized
                  className="size-14 shrink-0 rounded-xl object-cover"
                />
              ) : (
                <span aria-hidden className="grid size-14 shrink-0 place-items-center rounded-xl bg-brand-50 text-2xl">
                  {item.category?.icon ?? "🛍️"}
                </span>
              )}
              <div className="min-w-0 flex-1">
                <Link href={`/vendor/products/${item.id}`} className="block truncate font-semibold hover:underline" lang={lang}>
                  {productTitle(item, lang)}
                </Link>
                <p className="text-sm text-muted" lang={lang}>
                  {[t.shop.kinds[item.kind], productPrice(item, lang) ?? t.shop.askPrice].join(" · ")}
                </p>
                {featuredUntil.has(item.id) && (
                  <p className="text-xs font-semibold text-accent-600" lang={lang}>
                    ⭐ {p.featuredUntil(shortDate(featuredUntil.get(item.id)!, lang))}
                  </p>
                )}
              </div>
              {(item.status === "active" || item.status === "sold_out") && !item.plan_hidden && (
                <BoostButton
                  productId={item.id}
                  freeSlot={freeSlot}
                  price={boostPrice}
                  labels={boostLabels}
                />
              )}
              {item.plan_hidden && (
                <span className="shrink-0 rounded-full bg-accent-100 px-2 py-0.5 text-xs font-semibold text-accent-600">
                  {p.hiddenPill}
                </span>
              )}
              <span
                className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-semibold ${
                  item.status === "active" ? "bg-brand-100 text-brand-700" : item.status === "taken_down" ? "bg-red-100 text-red-700" : "bg-canvas text-muted"
                }`}
              >
                {v.products.statuses[item.status]}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Container>
  );
}
