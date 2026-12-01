import type { Metadata } from "next";
import Link from "next/link";
import { CategoryGrid } from "@/components/CategoryGrid";
import { ProductCard } from "@/components/ProductCard";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getCategories, searchProducts, searchVendors } from "@/lib/api";
import { vendorName } from "@/lib/shop";
import { ScrollRow } from "@/components/ScrollRow";

export const metadata: Metadata = {
  title: "Marketplace",
  description: "Sarees, jewelry, decor, books, sweets and caterers from small businesses in Northern Virginia.",
};

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);
const PAGE = 48;

export default async function ShopPage({ searchParams }: { searchParams: SearchParams }) {
  const sp = await searchParams;
  const params = {
    q: one(sp.q),
    category: one(sp.category),
    city: one(sp.city),
    sort: one(sp.sort),
    offset: one(sp.offset),
  };
  const filtered = Boolean(params.q || params.category || params.city);
  const offset = Number(params.offset ?? 0) || 0;
  const [{ lang, t }, cats, results, shops, featured] = await Promise.all([
    getDictionary(),
    getCategories("shop"),
    searchProducts({ ...params, limit: String(PAGE) }),
    searchVendors({ category: params.category, city: params.city, q: params.q, limit: "12" }),
    // Boosted items, on the landing view only (filtered results already list them first).
    filtered || offset > 0 ? null : searchProducts({ featured: "true", limit: "8" }),
  ]);
  const s = t.shop;
  const select = "h-11 rounded-full border border-line bg-surface px-4";
  const nextOffset = offset + PAGE < results.data.total ? offset + PAGE : null;
  const nextHref = () => {
    const qs = new URLSearchParams(
      Object.entries({ ...params, offset: String(nextOffset) }).filter((e): e is [string, string] => Boolean(e[1])),
    );
    return `/marketplace?${qs}`;
  };

  return (
    <Container className="py-8">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold" lang={lang}>
            {s.title}
          </h1>
          <p className="mt-1 text-muted" lang={lang}>
            {s.subtitle}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <ButtonLink href={`/map?show=vendors${params.q ? `&q=${encodeURIComponent(params.q)}` : ""}`} variant="secondary">
            {t.map.openMap}
          </ButtonLink>
          <ButtonLink href="/vendor" variant="secondary">
            🏪 {s.sellCta}
          </ButtonLink>
        </div>
      </div>

      <form action="/marketplace" className="mb-6 grid gap-2 md:grid-cols-[1fr_auto_auto_auto_auto]" role="search">
        <label htmlFor="q" className="sr-only">
          {s.search}
        </label>
        <input
          id="q"
          name="q"
          type="search"
          defaultValue={params.q}
          placeholder={s.search}
          className="h-11 rounded-full border border-line bg-surface px-4"
        />
        <label htmlFor="category" className="sr-only">
          {s.anyCategory}
        </label>
        <select id="category" name="category" defaultValue={params.category ?? ""} className={select}>
          <option value="">{s.anyCategory}</option>
          {cats.data.map((c) => (
            <option key={c.id} value={c.slug}>
              {c.icon} {lang === "te" ? c.name_te : c.name_en}
            </option>
          ))}
        </select>
        <label htmlFor="city" className="sr-only">
          {s.city}
        </label>
        <input id="city" name="city" defaultValue={params.city} placeholder={s.city} className={select} />
        <label htmlFor="sort" className="sr-only">
          {s.sortNewest}
        </label>
        <select id="sort" name="sort" defaultValue={params.sort ?? "newest"} className={select}>
          <option value="newest">{s.sortNewest}</option>
          <option value="price_asc">{s.sortPriceAsc}</option>
          <option value="price_desc">{s.sortPriceDesc}</option>
        </select>
        <Button type="submit">{s.searchButton}</Button>
      </form>

      {!filtered && cats.data.length > 0 && (
        <div className="mb-10">
          <CategoryGrid categories={cats.data} lang={lang} hrefFor={(c) => `/marketplace?category=${c.slug}`} />
        </div>
      )}

      {featured && featured.data.items.length > 0 && (
        <section className="mb-10" aria-labelledby="featured-heading">
          <h2 id="featured-heading" className="mb-3 text-xl font-bold" lang={lang}>
            ⭐ {t.plans.featuredTitle}
          </h2>
          <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
            {featured.data.items.map((p) => (
              <li key={p.id}>
                <ProductCard product={p} lang={lang} t={t} />
              </li>
            ))}
          </ul>
        </section>
      )}

      {shops.data.items.length > 0 && (
        <section className="mb-10" aria-labelledby="shops-heading">
          <h2 id="shops-heading" className="mb-3 text-xl font-bold" lang={lang}>
            {s.shops}
          </h2>
          <ScrollRow as="ul" className="flex gap-3 pb-2">
            {shops.data.items.map((v) => (
              <li key={v.id} className="shrink-0">
                <Link
                  href={`/marketplace/${v.slug}`}
                  className="flex w-40 flex-col items-center gap-2 rounded-[var(--radius-card)] border border-line bg-surface p-3 text-center hover:border-brand-200 hover:bg-brand-50"
                >
                  {v.logo_url ? (
                    // eslint-disable-next-line @next/next/no-img-element -- signed storage URL
                    <img src={v.logo_url} alt="" className="size-14 rounded-full object-cover" />
                  ) : (
                    <span aria-hidden className="grid size-14 place-items-center rounded-full bg-brand-50 text-2xl">
                      🏪
                    </span>
                  )}
                  <span className="line-clamp-2 text-sm font-semibold" lang={lang}>
                    {vendorName(v, lang)}
                    {v.is_verified && " ✓"}
                  </span>
                  {v.city && <span className="text-xs text-muted">{v.city}</span>}
                </Link>
              </li>
            ))}
          </ScrollRow>
        </section>
      )}

      {!results.ok ? (
        <p role="status" className="rounded-xl border border-accent-400 bg-accent-100 p-4 text-sm">
          {t.apiOffline}
        </p>
      ) : (
        <>
          <p className="mb-4 text-sm text-muted">
            {s.results(results.data.total)}
            {filtered && (
              <>
                {" · "}
                <Link href="/marketplace" className="text-brand-700 hover:underline">
                  {s.anyCategory}
                </Link>
              </>
            )}
          </p>
          {results.data.items.length ? (
            <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
              {results.data.items.map((p) => (
                <li key={p.id}>
                  <ProductCard product={p} lang={lang} t={t} />
                </li>
              ))}
            </ul>
          ) : (
            <div className="rounded-xl border border-dashed border-line p-8 text-center" lang={lang}>
              <p className="text-muted">{s.empty}</p>
            </div>
          )}
          {nextOffset != null && (
            <div className="mt-6 text-center">
              <ButtonLink href={nextHref()} variant="secondary">
                {s.more} →
              </ButtonLink>
            </div>
          )}
        </>
      )}

      <aside className="mt-12 rounded-[var(--radius-card)] border border-line bg-brand-50 p-6" lang={lang}>
        <h2 className="text-xl font-bold">{s.sellTitle}</h2>
        <p className="mt-1 text-muted">{s.sellBody}</p>
        <ButtonLink href="/vendor" className="mt-4">
          {s.sellCta}
        </ButtonLink>
      </aside>
    </Container>
  );
}
