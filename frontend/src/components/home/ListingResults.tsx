import { ListingCard } from "@/components/ListingCard";
import { ProductCard } from "@/components/ProductCard";
import type { Dictionary } from "@/i18n/dictionaries";
import type { Language, Listing, Product } from "@/lib/types";

/** A full grid of listings for a section landing page. */
export function ListingResults({ items, lang, t }: { items: Listing[]; lang: Language; t: Dictionary }) {
  return (
    <ul className="grid grid-cols-2 gap-x-4 gap-y-6 sm:grid-cols-3 lg:grid-cols-4">
      {items.map((l) => (
        <li key={l.id}>
          <ListingCard listing={l} lang={lang} t={t} />
        </li>
      ))}
    </ul>
  );
}

/** A full grid of shop items for a section landing page. */
export function ProductResults({ items, lang, t }: { items: Product[]; lang: Language; t: Dictionary }) {
  return (
    <ul className="grid grid-cols-2 gap-x-4 gap-y-6 sm:grid-cols-3 lg:grid-cols-4">
      {items.map((p) => (
        <li key={p.id}>
          <ProductCard product={p} lang={lang} t={t} />
        </li>
      ))}
    </ul>
  );
}
