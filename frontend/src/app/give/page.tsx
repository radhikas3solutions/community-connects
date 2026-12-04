import type { Metadata } from "next";
import Link from "next/link";
import { EmptyState, HomeSection } from "@/components/home/HomeSection";
import { ListingResults } from "@/components/home/ListingResults";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { giveItems } from "@/lib/sections";

export const metadata: Metadata = {
  title: "Give Back",
  description: "Donate clothes, books, toys, furniture and essentials to neighbours who can use them.",
};

export default async function GivePage() {
  const [{ lang, t }, give] = await Promise.all([getDictionary(), giveItems(48)]);
  const L = t.landing;
  const cta = { href: "/sell?type=free", label: L.give.cta };
  return (
    <Container className="py-10">
      <HomeSection id="give" as="h1" lang={lang} title={L.give.title} body={L.give.body} cta={cta}>
        {give.data.items.length ? (
          <ListingResults items={give.data.items} lang={lang} t={t} />
        ) : (
          <EmptyState lang={lang} text={L.give.empty} cta={cta} />
        )}
      </HomeSection>
      <p className="mt-8 text-sm" lang={lang}>
        <Link href="/listings?listing_type=free" className="font-semibold underline-offset-4 hover:underline">
          {L.moreFilters} →
        </Link>
      </p>
    </Container>
  );
}
