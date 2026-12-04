import type { Metadata } from "next";
import Link from "next/link";
import { EmptyState, HomeSection } from "@/components/home/HomeSection";
import { ListingResults } from "@/components/home/ListingResults";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getCategories } from "@/lib/api";
import { rentalItems } from "@/lib/sections";

export const metadata: Metadata = {
  title: "Rent & Borrow",
  description: "Electronics, instruments, event décor, furniture, tools and more for rent from people nearby.",
};

export default async function RentalsPage() {
  const [{ lang, t }, cats] = await Promise.all([getDictionary(), getCategories()]);
  const rentals = await rentalItems(48, cats.data);
  const L = t.landing;
  const cta = { href: "/sell?type=rent", label: L.rentals.cta };
  return (
    <Container className="py-10">
      <HomeSection id="rentals" as="h1" lang={lang} title={L.rentals.title} body={L.rentals.body} cta={cta}>
        {rentals.items.length ? (
          <ListingResults items={rentals.items} lang={lang} t={t} />
        ) : (
          <EmptyState lang={lang} text={L.rentals.empty} cta={cta} />
        )}
      </HomeSection>
      <p className="mt-8 text-sm" lang={lang}>
        <Link href="/listings?listing_type=rent" className="font-semibold underline-offset-4 hover:underline">
          {L.moreFilters} →
        </Link>
      </p>
    </Container>
  );
}
