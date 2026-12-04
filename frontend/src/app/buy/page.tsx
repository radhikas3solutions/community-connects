import type { Metadata } from "next";
import Link from "next/link";
import { CategoryGrid } from "@/components/CategoryGrid";
import { EmptyState, HomeSection } from "@/components/home/HomeSection";
import { ListingResults, ProductResults } from "@/components/home/ListingResults";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getCategories } from "@/lib/api";
import { topLevel } from "@/lib/categories";
import { newProducts, preOwnedItems } from "@/lib/sections";

export const metadata: Metadata = {
  title: "Buy & Discover",
  description: "Pre-owned finds from neighbours and new products from local shops, in one place.",
};

export default async function BuyPage() {
  const [{ lang, t }, preOwned, products, cats] = await Promise.all([
    getDictionary(),
    preOwnedItems(24),
    newProducts(24),
    getCategories("marketplace"),
  ]);
  const L = t.landing;
  const categories = topLevel(cats.data);
  const used = preOwned.data.items;
  const fresh = products.data.items;
  return (
    <Container className="space-y-12 py-10">
      <HomeSection id="buy" as="h1" lang={lang} title={L.buy.title} body={L.buy.body}>
        {!used.length && !fresh.length && <EmptyState lang={lang} text={L.buy.empty} cta={{ href: "/sell", label: L.create }} />}
      </HomeSection>
      {categories.length > 0 && (
        <section aria-labelledby="cats-heading">
          <h2 id="cats-heading" className="mb-4 text-xl" lang={lang}>
            {L.buy.categories}
          </h2>
          <CategoryGrid categories={categories} lang={lang} hrefFor={(c) => `/listings?category=${c.slug}`} />
        </section>
      )}
      {used.length > 0 && (
        <section aria-labelledby="used-heading">
          <h2 id="used-heading" className="mb-4 text-xl" lang={lang}>
            {L.buy.preOwned}
          </h2>
          <ListingResults items={used} lang={lang} t={t} />
          <p className="mt-4 text-sm" lang={lang}>
            <Link href="/listings?listing_type=sell" className="font-semibold underline-offset-4 hover:underline">
              {L.moreFilters} →
            </Link>
          </p>
        </section>
      )}
      {fresh.length > 0 && (
        <section aria-labelledby="new-heading">
          <h2 id="new-heading" className="mb-4 text-xl" lang={lang}>
            {L.buy.newItems}
          </h2>
          <ProductResults items={fresh} lang={lang} t={t} />
          <p className="mt-4 text-sm" lang={lang}>
            <Link href="/marketplace" className="font-semibold underline-offset-4 hover:underline">
              {L.moreFilters} →
            </Link>
          </p>
        </section>
      )}
    </Container>
  );
}
