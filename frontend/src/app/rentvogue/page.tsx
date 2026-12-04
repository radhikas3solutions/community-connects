import type { Metadata } from "next";
import Link from "next/link";
import { EmptyState, HomeSection } from "@/components/home/HomeSection";
import { ListingResults } from "@/components/home/ListingResults";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getCategories } from "@/lib/api";
import { RENTVOGUE_CATEGORIES, rentVogueItems } from "@/lib/sections";

export const metadata: Metadata = {
  title: "RentVogue",
  description: "Rent sarees, lehengas, designer outfits, evening gowns and jewellery for your next occasion.",
};

export default async function RentVoguePage() {
  const [{ lang, t }, vogue, cats] = await Promise.all([getDictionary(), rentVogueItems(48), getCategories("marketplace")]);
  const L = t.landing;
  const cta = { href: "/sell?type=rent", label: L.rentVogue.cta };
  const filters = cats.data.filter((c) => RENTVOGUE_CATEGORIES.includes(c.slug));
  return (
    <Container className="py-10">
      <HomeSection id="rentvogue" as="h1" lang={lang} title={L.rentVogue.title} body={L.rentVogue.body} cta={cta}>
        {vogue.items.length ? (
          <ListingResults items={vogue.items} lang={lang} t={t} />
        ) : (
          <EmptyState lang={lang} text={L.rentVogue.empty} cta={cta} />
        )}
      </HomeSection>
      {filters.length > 0 && (
        <p className="mt-8 flex flex-wrap gap-x-6 gap-y-2 text-sm" lang={lang}>
          <span className="text-muted">{L.moreFilters}:</span>
          {filters.map((c) => (
            <Link
              key={c.slug}
              href={`/listings?listing_type=rent&category=${c.slug}`}
              className="font-semibold underline-offset-4 hover:underline"
            >
              {lang === "te" ? c.name_te : c.name_en} →
            </Link>
          ))}
        </p>
      )}
    </Container>
  );
}
