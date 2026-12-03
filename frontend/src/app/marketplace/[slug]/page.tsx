import type { Metadata } from "next";
import Link from "next/link";
import { countryName } from "@/lib/geo";
import { notFound } from "next/navigation";
import { ProductCard } from "@/components/ProductCard";
import { ButtonLink } from "@/components/ui/Button";
import { Container } from "@/components/ui/Container";
import { MessageBox } from "@/components/MessageBox";
import { getDictionary, getLang } from "@/i18n/server";
import { getVendor, getVendorProducts, searchProducts } from "@/lib/api";
import { localized } from "@/lib/format";
import { vendorName } from "@/lib/shop";
import { getSession } from "@/lib/supabase/server";
import type { Product, ProductKind, Vendor } from "@/lib/types";
import { FollowButton } from "../FollowButton";
import { OpeningHours } from "../OpeningHours";
import { InquiryForm } from "../InquiryForm";
import { VendorContact, VendorStatusBanner } from "../VendorContact";

type Params = Promise<{ slug: string }>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { slug } = await params;
  const [vendor, lang] = await Promise.all([getVendor(slug).catch(() => null), getLang()]);
  if (!vendor) return { title: "Marketplace" };
  const title = vendorName(vendor, lang);
  const description = [vendor.tagline, vendor.city].filter(Boolean).join(" · ").slice(0, 200);
  return {
    title,
    description,
    alternates: { canonical: `/marketplace/${vendor.slug}` },
    openGraph: { type: "website", title, description, images: vendor.banner_url ? [vendor.banner_url] : undefined },
  };
}

export default async function StorefrontPage({ params }: { params: Params }) {
  const { slug } = await params;
  const [session, { lang, t }] = await Promise.all([getSession(), getDictionary()]);
  const s = t.shop;

  let vendor: Vendor | null;
  try {
    vendor = await getVendor(slug, session?.accessToken, { track: true });
  } catch (err) {
    console.error("[shop] fetch failed", err);
    return (
      <Container className="py-16">
        <p role="status" className="rounded-xl border border-accent-400 bg-accent-100 p-4 text-sm">
          {t.apiOffline}
        </p>
      </Container>
    );
  }
  if (!vendor) notFound();
  const v = vendor;

  // Members see every live item even while the shop waits for review; shoppers see the public list.
  let items: Product[];
  if (v.can_edit && session) {
    items = (await getVendorProducts(session.accessToken, v.id).catch(() => [])).filter(
      (p) => p.status === "active" || p.status === "sold_out",
    );
  } else {
    items = (await searchProducts({ vendor: v.slug, sort: "shop", limit: "100" })).data.items;
  }
  const name = vendorName(v, lang);
  const about = localized(v.about_en, v.about_te, lang);
  const category = v.category ? (lang === "te" ? v.category.name_te : v.category.name_en) : null;
  const fulfilment = [v.offers_pickup && s.pickup, v.offers_delivery && s.delivery, v.offers_shipping && s.shipping].filter(
    Boolean,
  );
  const isCaterer = v.category?.slug === "shop-caterers";
  // Services, menus and offers each get their own heading when a shop has more than one kind.
  const order: ProductKind[] = ["product", "service", "menu_item", "catering_package", "ad"];
  const groups = order
    .map((kind) => [kind, items.filter((p) => p.kind === kind)] as const)
    .filter(([, list]) => list.length > 0);

  return (
    <div>
      {v.banner_url ? (
        // eslint-disable-next-line @next/next/no-img-element -- signed storage URL
        <img src={v.banner_url} alt="" className="h-40 w-full object-cover sm:h-56" />
      ) : (
        <div aria-hidden className="h-24 w-full bg-gradient-to-r from-brand-100 to-accent-100 sm:h-32" />
      )}
      <Container className="py-6">
        <Link href="/marketplace" className="text-sm text-brand-700 hover:underline">
          ← {s.allShops}
        </Link>
        <div className="mt-3">
          <VendorStatusBanner vendor={v} t={s} />
        </div>

        <header className="mt-4 flex flex-wrap items-start gap-4">
          {v.logo_url ? (
            // eslint-disable-next-line @next/next/no-img-element -- signed storage URL
            <img src={v.logo_url} alt="" className="size-20 rounded-2xl border border-line object-cover" />
          ) : (
            <span aria-hidden className="grid size-20 place-items-center rounded-2xl bg-brand-50 text-4xl">
              {v.category?.icon ?? "🏪"}
            </span>
          )}
          {/* At least 12rem wide, so on phones the Follow / Manage button wraps below the name. */}
          <div className="min-w-[12rem] flex-1">
            <h1 className="text-3xl font-bold break-words" lang={lang === "te" && v.name_te ? "te" : undefined}>
              {name}
            </h1>
            {v.tagline && <p className="mt-1 text-lg">{v.tagline}</p>}
            <p className="mt-1 text-sm text-muted" lang={lang}>
              {[category, v.city, ...fulfilment].filter(Boolean).join(" · ")}
              {v.is_verified && <span className="ml-2 font-semibold text-brand-700">✓ {s.verified}</span>}
            </p>
          </div>
          {v.can_edit ? (
            <ButtonLink href="/vendor" variant="secondary" size="sm">
              ⚙️ {s.manage}
            </ButtonLink>
          ) : (
            v.status === "active" && (
              <FollowButton
                vendorId={v.id}
                following={Boolean(v.following)}
                count={v.follower_count}
                signedIn={Boolean(session)}
                loginNext={`/marketplace/${v.slug}`}
                t={{ follow: s.follow, followingNow: s.followingNow, followers: s.followers, followHint: s.followHint }}
              />
            )
          )}
        </header>

        <div className="mt-5">
          <VendorContact vendor={v} t={s} />
        </div>

        <div className="mt-8 grid gap-8 lg:grid-cols-[1fr_22rem]">
          <section aria-labelledby="items-heading">
            <h2 id="items-heading" className="mb-3 text-xl font-bold" lang={lang}>
              {s.items}
            </h2>
            {items.length ? (
              groups.map(([kind, list]) => (
                <div key={kind} className="mb-6">
                  {groups.length > 1 && (
                    <h3 className="mb-2 text-lg font-semibold" lang={lang}>
                      {s.groups[kind]}
                    </h3>
                  )}
                  <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3">
                    {list.map((p) => (
                      <li key={p.id}>
                        <ProductCard product={p} lang={lang} t={t} showVendor={false} />
                      </li>
                    ))}
                  </ul>
                </div>
              ))
            ) : (
              <p className="rounded-xl border border-dashed border-line p-8 text-center text-muted" lang={lang}>
                {s.empty}
              </p>
            )}
          </section>

          <aside className="space-y-6">
            {about && (
              <section lang={lang === "te" && v.about_te ? "te" : "en"}>
                <h2 className="mb-2 text-lg font-bold">{s.about}</h2>
                <p className="whitespace-pre-line text-sm">{about}</p>
              </section>
            )}
            <OpeningHours vendor={v} lang={lang} t={s} />
            {(v.location || v.city) && (
              <section aria-labelledby="where-heading" className="text-sm">
                <h2 id="where-heading" className="mb-2 text-lg font-bold" lang={lang}>
                  📍 {s.location}
                </h2>
                <p>
                  {v.address_line1
                    ? [v.address_line1, v.address_line2, v.city, [v.region, v.zip_code].filter(Boolean).join(" "), countryName(v.country)]
                        .filter(Boolean)
                        .join(", ")
                    : [v.city, v.region, countryName(v.country)].filter(Boolean).join(", ")}
                </p>
                {!v.address_line1 && v.location && (
                  <p className="mt-1 text-xs text-muted" lang={lang}>
                    {s.areaOnly}
                  </p>
                )}
                {v.location && v.address_line1 && (
                  <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
                    <a
                      href={`https://www.google.com/maps/dir/?api=1&destination=${v.location.lat},${v.location.lng}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="font-semibold text-brand-700 hover:underline"
                    >
                      🧭 {s.directions}
                    </a>
                  </p>
                )}
              </section>
            )}
            {v.service_area && (
              <p className="text-sm">
                <span className="font-semibold">{s.serviceArea}:</span> {v.service_area}
              </p>
            )}
            {v.policies && (
              <section>
                <h2 className="mb-2 text-lg font-bold" lang={lang}>
                  {s.policies}
                </h2>
                <p className="whitespace-pre-line text-sm">{v.policies}</p>
              </section>
            )}
            {v.status === "active" && !v.can_edit && (
              <MessageBox
                target={{ kind: "shop", id: v.id }}
                heading={t.chat.messageShop}
                defaultMessage=""
                signedIn={Boolean(session)}
                returnTo={`/marketplace/${v.slug}`}
                t={t.chat}
              />
            )}
            {v.status === "active" && isCaterer && (
              <InquiryForm
                vendorId={v.id}
                defaultKind="catering"
                signedIn={Boolean(session)}
                loginNext={`/marketplace/${v.slug}`}
                lang={lang}
                t={s.inquiry}
              />
            )}
            <p className="text-xs text-muted" lang={lang}>
              {s.payNote}
            </p>
          </aside>
        </div>
      </Container>
    </div>
  );
}
