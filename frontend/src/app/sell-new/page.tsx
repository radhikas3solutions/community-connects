import type { Metadata } from "next";
import Link from "next/link";
import { EmptyState, HomeSection } from "@/components/home/HomeSection";
import { ProductResults } from "@/components/home/ListingResults";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { newProducts } from "@/lib/sections";

export const metadata: Metadata = {
  title: "Sell New",
  description: "New products from small businesses, independent brands, artisans and entrepreneurs.",
};

export default async function SellNewPage() {
  const [{ lang, t }, products] = await Promise.all([getDictionary(), newProducts(48)]);
  const L = t.landing;
  const cta = { href: "/vendor/join", label: L.sellNew.cta };
  return (
    <Container className="py-10">
      <HomeSection id="sell-new" as="h1" lang={lang} title={L.sellNew.title} body={L.sellNew.body} cta={cta}>
        {products.data.items.length ? (
          <ProductResults items={products.data.items} lang={lang} t={t} />
        ) : (
          <EmptyState lang={lang} text={L.sellNew.empty} cta={cta} />
        )}
      </HomeSection>
      <p className="mt-8 text-sm" lang={lang}>
        <Link href="/marketplace" className="font-semibold underline-offset-4 hover:underline">
          {L.moreFilters} →
        </Link>
      </p>
    </Container>
  );
}
