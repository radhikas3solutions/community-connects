import type { Metadata } from "next";
import Link from "next/link";
import { EmptyState, HomeSection } from "@/components/home/HomeSection";
import { ListingResults } from "@/components/home/ListingResults";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { shareItems } from "@/lib/sections";

export const metadata: Metadata = {
  title: "Share",
  description: "Offer things you no longer need, or see what your neighbours are looking for.",
};

export default async function SharePage() {
  const [{ lang, t }, share] = await Promise.all([getDictionary(), shareItems(24)]);
  const L = t.landing;
  const cta = { href: "/sell?type=free", label: L.share.cta };
  const wanted = share.wanted.data.items;
  const free = share.free.data.items;
  return (
    <Container className="space-y-10 py-10">
      <HomeSection id="share" as="h1" lang={lang} title={L.share.title} body={L.share.body} cta={cta}>
        {!wanted.length && !free.length && <EmptyState lang={lang} text={L.share.empty} cta={cta} />}
      </HomeSection>
      {wanted.length > 0 && (
        <section aria-labelledby="wanted-heading">
          <h2 id="wanted-heading" className="mb-4 text-xl" lang={lang}>
            {L.share.requests}
          </h2>
          <ListingResults items={wanted} lang={lang} t={t} />
          <p className="mt-4 text-sm" lang={lang}>
            <Link href="/listings?listing_type=buy" className="font-semibold underline-offset-4 hover:underline">
              {L.moreFilters} →
            </Link>
          </p>
        </section>
      )}
      {free.length > 0 && (
        <section aria-labelledby="free-heading">
          <h2 id="free-heading" className="mb-4 text-xl" lang={lang}>
            {L.share.offers}
          </h2>
          <ListingResults items={free} lang={lang} t={t} />
          <p className="mt-4 text-sm" lang={lang}>
            <Link href="/listings?listing_type=free" className="font-semibold underline-offset-4 hover:underline">
              {L.moreFilters} →
            </Link>
          </p>
        </section>
      )}
    </Container>
  );
}
