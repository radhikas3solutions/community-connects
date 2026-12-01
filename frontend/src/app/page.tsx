import Link from "next/link";
import { CategoryGrid } from "@/components/CategoryGrid";
import { BusinessCard } from "@/components/BusinessCard";
import { ListingCard } from "@/components/ListingCard";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getCategories, searchDirectory, searchListings, searchVendors } from "@/lib/api";
import { getViewerArea, nearParams } from "@/lib/near";
import { vendorName } from "@/lib/shop";

export default async function HomePage() {
  const { area, profile } = await getViewerArea();
  const near = nearParams(area);
  const hasArea = Object.keys(near).length > 0;
  const [{ lang, t }, cats, recent, nearListings, nearRestaurants, nearShops] = await Promise.all([
    getDictionary(),
    getCategories(),
    searchListings({ limit: "8", sort: "newest" }),
    hasArea ? searchListings({ ...near, limit: "8" }) : null,
    hasArea ? searchDirectory({ ...near, category: "restaurants", limit: "6" }) : null,
    hasArea ? searchVendors({ lat: near.lat, lng: near.lng, radius_km: "80", limit: "6" }) : null,
  ]);
  // A member without a ZIP (or one we couldn't find) is asked for it.
  const askForZip = Boolean(profile) && area?.source !== "profile";
  const areaLabel = area && area.source !== "missing" && area.label ? area.label : null;
  const mapHref = hasArea ? `/map?lat=${near.lat}&lng=${near.lng}&z=11` : "/map";

  const marketplace = cats.data.filter((c) => c.kind === "marketplace");
  const general = marketplace.filter((c) => !c.is_community_specific);
  const community = marketplace.filter((c) => c.is_community_specific);
  const business = cats.data.filter((c) => c.kind === "business");

  const quick = [
    { href: "/listings?listing_type=free", label: t.home.quick.free, icon: "🎁", live: true },
    { href: "/listings?listing_type=buy", label: t.home.quick.wanted, icon: "🔎", live: true },
    { href: "/directory", label: t.home.quick.directory, icon: "🏪", live: true },
    { href: null, label: t.home.quick.events, icon: "🎬", live: false },
  ];

  return (
    <>
      <section className="border-b border-line bg-gradient-to-b from-brand-50 to-canvas">
        <Container className="grid gap-8 py-12 md:grid-cols-[1.3fr_1fr] md:items-center md:py-16">
          <div>
            <p className="mb-3 text-sm font-semibold tracking-wide text-accent-600 uppercase">{t.tagline}</p>
            <h1 className="text-4xl font-extrabold tracking-tight text-brand-900 md:text-5xl" lang={lang}>
              {t.home.heroTitle}
            </h1>
            <p className="mt-4 max-w-xl text-lg text-muted" lang={lang}>
              {t.home.heroBody}
            </p>
            <form action="/ask" role="search" className="mt-6 flex max-w-xl gap-2">
              <label htmlFor="home-ask" className="sr-only">
                {t.home.askPlaceholder}
              </label>
              <input
                id="home-ask"
                name="q"
                required
                maxLength={1000}
                placeholder={t.home.askPlaceholder}
                className="h-12 min-w-0 flex-1 rounded-full border border-line bg-surface px-5 shadow-sm"
                lang={lang}
              />
              <Button type="submit" size="lg">
                ✨ {t.nav.ask}
              </Button>
            </form>
            <div className="mt-6 flex flex-wrap gap-3">
              <ButtonLink href="/sell" variant="accent" size="lg">
                📸 {t.home.ctaSell}
              </ButtonLink>
              <ButtonLink href="/listings" variant="secondary" size="lg">
                {t.home.ctaBrowse}
              </ButtonLink>
            </div>
          </div>
          <ul className="grid grid-cols-2 gap-3">
            {quick.map((q) => {
              const body = (
                <>
                  <span aria-hidden className="text-3xl">
                    {q.icon}
                  </span>
                  <span className="font-semibold">{q.label}</span>
                  {!q.live && <span className="text-xs text-muted">{t.home.comingSoon}</span>}
                </>
              );
              const cls =
                "flex h-full flex-col gap-1 rounded-[var(--radius-card)] border border-line bg-surface p-4 shadow-sm";
              return (
                <li key={q.label}>
                  {q.href ? (
                    <Link href={q.href} className={`${cls} hover:border-brand-200`}>
                      {body}
                    </Link>
                  ) : (
                    <div className={cls}>{body}</div>
                  )}
                </li>
              );
            })}
          </ul>
        </Container>
      </section>

      <Container className="space-y-12 py-10">
        {!cats.ok && (
          <p role="status" className="rounded-xl border border-accent-400 bg-accent-100 p-4 text-sm">
            {t.apiOffline}
          </p>
        )}

        {askForZip && (
          <p className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-brand-200 bg-brand-50 p-4 text-sm">
            <span>📍 {t.home.addZip}</span>
            <ButtonLink href="/account#area" size="sm">
              {t.home.addZipCta}
            </ButtonLink>
          </p>
        )}

        {hasArea && (
          <div className="space-y-8">
            <div className="flex flex-wrap items-baseline justify-between gap-3">
              <h2 className="text-2xl font-bold">
                📍 {areaLabel ? `${t.home.nearArea} ${areaLabel}` : t.home.nearYou}
              </h2>
              <span className="flex gap-4 text-sm font-semibold">
                <Link href={mapHref} className="text-brand-600 hover:underline">
                  🗺️ {t.home.seeMap}
                </Link>
                {area?.source === "profile" && (
                  <Link href="/account#area" className="text-brand-600 hover:underline">
                    {t.home.changeArea}
                  </Link>
                )}
              </span>
            </div>
            {area?.source === "ip" && <p className="-mt-6 text-xs text-muted">{t.home.fromIp}</p>}

            <Section title={t.home.listingsNear} action={{ href: `/listings?${new URLSearchParams(near)}`, label: t.home.seeAll }}>
              {nearListings?.data.items.length ? (
                <ul className="grid grid-cols-2 gap-4 md:grid-cols-4">
                  {nearListings.data.items.map((l) => (
                    <li key={l.id}>
                      <ListingCard listing={l} lang={lang} t={t} />
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="rounded-xl border border-dashed border-line p-6 text-center text-muted">{t.home.nothingNear}</p>
              )}
            </Section>

            {nearRestaurants?.data.items.length ? (
              <Section
                title={t.home.restaurantsNear}
                action={{ href: `/directory?${new URLSearchParams({ ...near, category: "restaurants" })}`, label: t.home.seeAll }}
              >
                <ul className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
                  {nearRestaurants.data.items.map((b) => (
                    <li key={b.id}>
                      <BusinessCard business={b} lang={lang} t={t} />
                    </li>
                  ))}
                </ul>
              </Section>
            ) : null}

            {nearShops?.data.items.length ? (
              <Section title={t.home.shopsNear} action={{ href: `/map?lat=${near.lat}&lng=${near.lng}&z=10&show=vendors`, label: t.home.seeAll }}>
                <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {nearShops.data.items.map((v) => (
                    <li key={v.id}>
                      <Link
                        href={`/marketplace/${v.slug}`}
                        className="flex items-center gap-3 rounded-xl border border-line bg-surface p-3 hover:border-brand-600"
                      >
                        <span aria-hidden className="text-2xl">🏪</span>
                        <span className="min-w-0">
                          <span className="block truncate font-medium">
                            {vendorName(v, lang)}
                            {v.is_verified && <span className="ml-1 text-brand-700">✓</span>}
                          </span>
                          {v.city && <span className="block truncate text-sm text-muted">{v.city}</span>}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </Section>
            ) : null}
          </div>
        )}

        <Section title={t.home.recent} action={{ href: "/listings", label: t.home.seeAll }}>
          {recent.data.items.length ? (
            <ul className="grid grid-cols-2 gap-4 md:grid-cols-4">
              {recent.data.items.map((l) => (
                <li key={l.id}>
                  <ListingCard listing={l} lang={lang} t={t} />
                </li>
              ))}
            </ul>
          ) : (
            <p className="rounded-xl border border-dashed border-line p-8 text-center text-muted">{t.listing.empty}</p>
          )}
        </Section>

        {general.length > 0 && (
          <Section title={t.home.marketplace}>
            <CategoryGrid categories={general} lang={lang} hrefFor={(c) => `/listings?category=${c.slug}`} />
          </Section>
        )}
        {community.length > 0 && (
          <Section title={t.home.community}>
            <CategoryGrid categories={community} lang={lang} hrefFor={(c) => `/listings?category=${c.slug}`} />
          </Section>
        )}
        {business.length > 0 && (
          <Section title={t.home.directory} action={{ href: "/directory", label: t.home.seeAll }}>
            <CategoryGrid categories={business} lang={lang} hrefFor={(c) => `/directory?category=${c.slug}`} />
          </Section>
        )}
      </Container>
    </>
  );
}

function Section({
  title,
  action,
  badge,
  children,
}: {
  title: string;
  action?: { href: string; label: string };
  badge?: string;
  children: React.ReactNode;
}) {
  return (
    <section>
      <div className="mb-4 flex items-baseline justify-between gap-4">
        <h2 className="text-xl font-bold">
          {title}
          {badge && (
            <span className="ml-2 rounded-full bg-accent-100 px-2 py-0.5 align-middle text-xs font-semibold text-accent-600">
              {badge}
            </span>
          )}
        </h2>
        {action && (
          <Link href={action.href} className="text-sm font-semibold text-brand-600 hover:underline">
            {action.label} →
          </Link>
        )}
      </div>
      {children}
    </section>
  );
}
