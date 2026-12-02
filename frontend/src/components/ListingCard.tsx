import Image from "next/image";
import Link from "next/link";
import type { Dictionary } from "@/i18n/dictionaries";
import { formatPrice, localized } from "@/lib/format";
import type { Language, Listing } from "@/lib/types";

const badge: Record<Listing["listing_type"], string> = {
  free: "bg-brand-100 text-ink",
  buy: "bg-accent-100 text-accent-600",
  sell: "bg-brand-50 text-muted",
};

export function ListingCard({ listing, lang, t }: { listing: Listing; lang: Language; t: Dictionary }) {
  const title = localized(listing.title_en, listing.title_te, lang);
  const label =
    listing.listing_type === "free" ? t.listing.free : listing.listing_type === "buy" ? t.listing.wanted : t.listing.sell;

  const cover = listing.images?.[0];

  return (
    <article className="group relative flex h-full flex-col">
      {cover ? (
        <Image
          src={cover.url}
          alt=""
          width={cover.width}
          height={cover.height}
          unoptimized
          className="aspect-[4/3] w-full rounded-[var(--radius-card)] object-cover transition duration-300 group-hover:shadow-lg group-hover:brightness-[1.03]"
        />
      ) : (
        <div aria-hidden className="grid aspect-[4/3] place-items-center rounded-[var(--radius-card)] bg-brand-50 text-4xl transition duration-300 group-hover:shadow-lg">
          {listing.category?.icon ?? "📦"}
        </div>
      )}
      <div className="flex flex-1 flex-col gap-1 px-0.5 pt-2.5">
        <span className={`w-fit rounded-full px-2 py-0.5 text-xs font-semibold ${badge[listing.listing_type]}`}>
          {label}
        </span>
        <h3 className="line-clamp-2 text-[0.95rem] leading-snug group-hover:underline" lang={lang}>
          {/* Stretched link: the whole card is clickable, but only the title is announced. */}
          <Link href={`/listings/${listing.id}`} className="after:absolute after:inset-0">
            {title}
          </Link>
        </h3>
        <p className="mt-auto text-lg font-semibold text-ink">{formatPrice(listing, lang)}</p>
        <p className="text-xs text-muted">
          {[listing.city, listing.distance_km != null ? `${listing.distance_km} ${t.listing.km}` : null]
            .filter(Boolean)
            .join(" · ")}
        </p>
      </div>
    </article>
  );
}
