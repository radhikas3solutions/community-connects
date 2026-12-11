import Link from "next/link";
import { CategoryGrid } from "@/components/CategoryGrid";
import { CardGrid, EmptyState, HomeSection } from "@/components/home/HomeSection";
import { LanguageSelect } from "@/components/LanguageSelect";
import { ListingCard } from "@/components/ListingCard";
import { ProductCard } from "@/components/ProductCard";
import { ButtonLink } from "@/components/ui/Button";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getCategories, searchDirectory, searchListings, searchVendors } from "@/lib/api";
import { topLevel } from "@/lib/categories";
import { getMyShop } from "@/lib/my-shop";
import { getViewerArea, nearParams } from "@/lib/near";
import { giveItems, newProducts, preOwnedItems, rentalItems, rentVogueItems, shareItems } from "@/lib/sections";
import { vendorName } from "@/lib/shop";
import type { Listing } from "@/lib/types";

const ROW = 4;

export default async function HomePage() {
  const { area, profile } = await getViewerArea();
  const near = nearParams(area);
  const hasArea = Object.keys(near).length > 0;
  const areaLabel = area && area.source !== "missing" && area.label ? area.label : null;
  // "Community Connect · Ashburn": the member's own town, else the area of their connection.
  const place = (area?.source === "profile" && profile?.city) || areaLabel;

  const [{ lang, t }, cats, give, share, vogue, products, preOwned, latestNear, shops, totals] = await Promise.all([
    getDictionary(),
    getCategories(),
    giveItems(ROW),
    shareItems(ROW),
    rentVogueItems(ROW),
    newProducts(ROW),
    preOwnedItems(ROW),
    hasArea ? searchListings({ ...near, limit: String(ROW * 2) }) : null,
    searchVendors({ ...(hasArea ? { lat: near.lat, lng: near.lng, radius_km: "80" } : {}), limit: "6" }),
    // Real counts for "Community impact": the totals of today's searches, nothing estimated.
    Promise.all([
      searchListings({ limit: "1" }),
      searchListings({ listing_type: "free", limit: "1" }),
      searchVendors({ limit: "1" }),
      searchDirectory({ limit: "1" }),
    ]),
  ]);
  const rentals = await rentalItems(ROW, cats.data);
  // Near the viewer when we know where they are and something's there; otherwise everywhere.
  const latest =
    latestNear?.data.items.length
      ? { items: latestNear.data.items, near: true }
      : { items: (await searchListings({ sort: "newest", limit: String(ROW * 2) })).data.items, near: false };

  const L = t.landing;
  const marketplace = topLevel(cats.data.filter((c) => c.kind === "marketplace"));
  const business = cats.data.filter((c) => c.kind === "business").slice(0, 8);
  const fmt = new Intl.NumberFormat(lang === "te" ? "te-IN" : "en-US");
  const impactOk = totals.every((x) => x.ok);
  const impact = [
    [L.impact.listings, totals[0].data.total, "/listings"],
    [L.impact.free, totals[1].data.total, "/give"],
    [L.impact.shops, totals[2].data.total, "/marketplace"],
    [L.impact.services, totals[3].data.total, "/directory"],
  ] as const;
  // The member's own shop sits beside the hero text (no product or listing photos there).
  const myShop = await getMyShop(lang);
  const listingGrid = (items: Listing[]) => (
    <CardGrid>
      {items.slice(0, ROW).map((l) => (
        <li key={l.id}>
          <ListingCard listing={l} lang={lang} t={t} />
        </li>
      ))}
    </CardGrid>
  );

  return (
    <>
      {/* 2. Hero and AI search */}
      <section className="border-b border-line bg-brand-50">
        <Container className={`grid items-center gap-10 py-10 md:py-16 ${myShop ? "lg:grid-cols-[1.15fr_1fr]" : ""}`}>
          <div lang={lang}>
            <p className="text-sm font-semibold tracking-wide text-accent-600">{L.tagline}</p>
            <h1 className="mt-3 text-4xl leading-tight text-ink md:text-5xl lg:text-[3.4rem]">{L.headline}</h1>
            <p className="mt-4 max-w-xl text-lg text-muted">{L.description}</p>

            <form action="/ask" role="search" className="mt-7 flex max-w-xl gap-2">
              <label htmlFor="hero-ask" className="sr-only">
                {L.askLabel}
              </label>
              <input
                id="hero-ask"
                name="q"
                required
                maxLength={500}
                placeholder={t.home.askPlaceholder}
                className="h-12 min-w-0 flex-1 rounded-full border border-ink/20 bg-surface px-5 text-[0.95rem] shadow-sm focus:border-ink focus:outline-none"
              />
              <button type="submit" className="h-12 shrink-0 rounded-full bg-ink px-6 font-semibold text-white hover:bg-black">
                {L.askButton}
              </button>
            </form>

            <div className="mt-4 flex flex-wrap items-center gap-3 text-sm">
              <Link
                href="/account#area"
                className="inline-flex h-9 items-center gap-1.5 rounded-full border border-line bg-surface px-3 font-medium hover:border-brand-200"
              >
                <svg aria-hidden viewBox="0 0 24 24" className="size-4 text-muted" fill="none" stroke="currentColor" strokeWidth="1.8">
                  <path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21Z" />
                  <circle cx="12" cy="9.5" r="2.5" />
                </svg>
                {place ? L.near.replace("{area}", place) : L.setLocation}
                {place && <span className="text-muted">· {L.change}</span>}
              </Link>
              <LanguageSelect lang={lang} label={t.nav.language} />
            </div>

            <div className="mt-7 flex flex-wrap gap-3">
              <ButtonLink href="/buy" variant="primary" size="lg">
                {L.explore}
              </ButtonLink>
              <ButtonLink href="/sell" variant="accent" size="lg">
                {L.create}
              </ButtonLink>
            </div>
          </div>

          {myShop && (
            <Link
              href="/vendor"
              lang={lang}
              className="flex items-center gap-4 rounded-[1.25rem] border border-line bg-surface p-5 shadow-sm hover:border-brand-200 lg:flex-col lg:justify-center lg:gap-5 lg:p-10 lg:text-center"
            >
              {myShop.logo ? (
                // eslint-disable-next-line @next/next/no-img-element -- signed storage URL
                <img src={myShop.logo} alt="" className="size-16 shrink-0 rounded-full object-cover lg:size-28" />
              ) : (
                <span
                  aria-hidden
                  className="grid size-16 shrink-0 place-items-center rounded-full bg-brand-50 text-3xl lg:size-28 lg:text-5xl"
                >
                  {myShop.icon ?? "🏪"}
                </span>
              )}
              <span className="min-w-0">
                <span className="block text-sm font-semibold tracking-wide text-accent-600">{t.nav.myShop}</span>
                <span className="mt-1 block truncate font-serif text-2xl font-semibold text-ink lg:text-3xl">
                  {myShop.name}
                </span>
                <span className="mt-2 block text-sm font-semibold text-ink underline underline-offset-4 lg:mt-4">
                  {t.shop.manage}
                </span>
              </span>
            </Link>
          )}
        </Container>
      </section>

      <Container className="space-y-16 py-12 md:space-y-20 md:py-16">
        {!cats.ok && (
          <p role="status" className="rounded-xl border border-accent-400 bg-accent-100 p-4 text-sm">
            {t.apiOffline}
          </p>
        )}

        {/* 3. Giving Back to Community */}
        <HomeSection
          id="give"
          lang={lang}
          title={L.give.title}
          body={L.give.body}
          cta={{ href: "/sell?type=free", label: L.give.cta }}
          seeAll={{ href: "/give", label: L.seeAll }}
        >
          {give.data.items.length ? (
            listingGrid(give.data.items)
          ) : (
            <EmptyState lang={lang} text={L.give.empty} cta={{ href: "/sell?type=free", label: L.give.cta }} />
          )}
        </HomeSection>

        {/* 4. Sharing is Caring */}
        <HomeSection
          id="share"
          lang={lang}
          title={L.share.title}
          body={L.share.body}
          cta={{ href: "/sell?type=free", label: L.share.cta }}
          seeAll={{ href: "/share", label: L.seeAll }}
        >
          {share.wanted.data.items.length ? (
            <>
              <h3 className="mb-3 text-base font-semibold" lang={lang}>
                {L.share.requests}
              </h3>
              {listingGrid(share.wanted.data.items)}
            </>
          ) : (
            // Free items already show under Give Back; don't repeat them here.
            <EmptyState lang={lang} text={L.share.empty} cta={{ href: "/sell?type=free", label: L.share.cta }} />
          )}
        </HomeSection>

        {/* 5. RentVogue */}
        <HomeSection
          id="rentvogue"
          lang={lang}
          title={L.rentVogue.title}
          body={L.rentVogue.body}
          cta={{ href: "/sell?type=rent", label: L.rentVogue.cta }}
          seeAll={{ href: "/rentvogue", label: L.seeAll }}
        >
          {vogue.items.length ? (
            listingGrid(vogue.items)
          ) : (
            <EmptyState lang={lang} text={L.rentVogue.empty} cta={{ href: "/sell?type=rent", label: L.rentVogue.cta }} />
          )}
        </HomeSection>

        {/* 6. Rent & Borrow */}
        <HomeSection
          id="rentals"
          lang={lang}
          title={L.rentals.title}
          body={L.rentals.body}
          cta={{ href: "/sell?type=rent", label: L.rentals.cta }}
          seeAll={{ href: "/rentals", label: L.seeAll }}
        >
          {rentals.items.length ? (
            listingGrid(rentals.items)
          ) : (
            <EmptyState lang={lang} text={L.rentals.empty} cta={{ href: "/sell?type=rent", label: L.rentals.cta }} />
          )}
        </HomeSection>

        {/* 7. Sell New and small businesses */}
        <HomeSection
          id="sell-new"
          lang={lang}
          title={L.sellNew.title}
          body={L.sellNew.body}
          cta={{ href: "/vendor/join", label: L.sellNew.cta }}
          seeAll={{ href: "/sell-new", label: L.seeAll }}
        >
          {products.data.items.length ? (
            <CardGrid>
              {products.data.items.map((p) => (
                <li key={p.id}>
                  <ProductCard product={p} lang={lang} t={t} />
                </li>
              ))}
            </CardGrid>
          ) : (
            <EmptyState lang={lang} text={L.sellNew.empty} cta={{ href: "/vendor/join", label: L.sellNew.cta }} />
          )}
          {shops.data.items.length > 0 && (
            <div className="mt-8">
              <h3 className="mb-3 text-base font-semibold" lang={lang}>
                {hasArea && place ? L.sellNew.featuredNear.replace("{area}", place) : L.sellNew.featured}
              </h3>
              <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {shops.data.items.map((v) => (
                  <li key={v.id}>
                    <Link
                      href={`/marketplace/${v.slug}`}
                      className="flex items-center gap-3 rounded-[var(--radius-card)] border border-line bg-surface p-3 hover:border-brand-200 hover:shadow-sm"
                    >
                      {v.logo_url ? (
                        // eslint-disable-next-line @next/next/no-img-element -- signed storage URL
                        <img src={v.logo_url} alt="" className="size-11 shrink-0 rounded-full object-cover" />
                      ) : (
                        <span aria-hidden className="grid size-11 shrink-0 place-items-center rounded-full bg-brand-50 text-lg">
                          🏪
                        </span>
                      )}
                      <span className="min-w-0">
                        <span className="block truncate font-semibold">
                          {vendorName(v, lang)}
                          {v.is_verified && <span className="ml-1 text-sm text-brand-700">✓</span>}
                        </span>
                        {v.city && <span className="block truncate text-sm text-muted">{v.city}</span>}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </HomeSection>

        {/* 8. Buy & Discover */}
        <HomeSection id="buy" lang={lang} title={L.buy.title} body={L.buy.body} seeAll={{ href: "/buy", label: L.seeAll }}>
          {preOwned.data.items.length ? (
            <>
              <h3 className="mb-3 text-base font-semibold" lang={lang}>
                {L.buy.preOwned}
              </h3>
              {listingGrid(preOwned.data.items)}
            </>
          ) : (
            <EmptyState lang={lang} text={L.buy.empty} cta={{ href: "/sell", label: L.create }} />
          )}
          {marketplace.length > 0 && (
            <div className="mt-8">
              <h3 className="mb-3 text-base font-semibold" lang={lang}>
                {place ? t.home.communityIn.replace("{area}", place) : t.home.community}
              </h3>
              <CategoryGrid categories={marketplace} lang={lang} hrefFor={(c) => `/listings?category=${c.slug}`} />
            </div>
          )}
        </HomeSection>

        {/* 9. Latest neighbourhood listings */}
        <HomeSection
          id="latest"
          lang={lang}
          title={latest.near && place ? L.latest.near.replace("{area}", place) : L.latest.title}
          seeAll={{ href: "/listings", label: L.seeAll }}
        >
          {latest.items.length ? (
            <ul className="grid grid-cols-2 gap-x-4 gap-y-6 sm:grid-cols-3 lg:grid-cols-4">
              {latest.items.map((l) => (
                <li key={l.id}>
                  <ListingCard listing={l} lang={lang} t={t} />
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState lang={lang} text={L.latest.empty} cta={{ href: "/sell", label: L.create }} />
          )}
        </HomeSection>

        {/* 10. Local services */}
        <HomeSection
          id="services"
          lang={lang}
          title={L.services.title}
          body={L.services.body}
          cta={{ href: "/directory", label: L.services.cta }}
        >
          {business.length > 0 && (
            <CategoryGrid categories={business} lang={lang} hrefFor={(c) => `/directory?category=${c.slug}`} />
          )}
        </HomeSection>

        {/* 11. How AskMitra works */}
        <section aria-labelledby="how-heading" className="rounded-[1.25rem] bg-brand-50 px-6 py-10 md:px-10" lang={lang}>
          <h2 id="how-heading" className="text-2xl md:text-3xl">
            {L.how.title}
          </h2>
          <ol className="mt-6 grid gap-6 md:grid-cols-3">
            {L.how.steps.map((step, i) => (
              <li key={step.title} className="flex gap-4">
                <span
                  aria-hidden
                  className="grid size-10 shrink-0 place-items-center rounded-full bg-surface font-serif text-lg font-semibold text-accent-600"
                >
                  {i + 1}
                </span>
                <span>
                  <span className="block font-semibold">{step.title}</span>
                  <span className="mt-1 block text-sm text-muted">{step.body}</span>
                </span>
              </li>
            ))}
          </ol>
        </section>

        {/* 12. Community impact: only real counts, and only when they all loaded. */}
        {impactOk && (
          <section aria-labelledby="impact-heading" lang={lang}>
            <h2 id="impact-heading" className="text-2xl md:text-3xl">
              {L.impact.title}
            </h2>
            <p className="mt-1.5 text-sm text-muted">{L.impact.note}</p>
            <dl className="mt-6 grid grid-cols-2 gap-3 md:grid-cols-4">
              {impact.map(([label, value, href]) => (
                <div key={label} className="rounded-[var(--radius-card)] border border-line bg-surface p-5">
                  <dt className="text-sm text-muted">{label}</dt>
                  <dd className="mt-1 font-serif text-3xl font-semibold text-ink">
                    <Link href={href} className="hover:underline">
                      {fmt.format(value)}
                    </Link>
                  </dd>
                </div>
              ))}
            </dl>
          </section>
        )}
      </Container>
    </>
  );
}
