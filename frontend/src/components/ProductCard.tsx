import Image from "next/image";
import Link from "next/link";
import type { Dictionary } from "@/i18n/dictionaries";
import { money, productPrice, productTitle, vendorName } from "@/lib/shop";
import type { Language, Product } from "@/lib/types";

export function ProductCard({
  product,
  lang,
  t,
  showVendor = true,
}: {
  product: Product;
  lang: Language;
  t: Dictionary;
  showVendor?: boolean;
}) {
  const s = t.shop;
  const title = productTitle(product, lang);
  const price = productPrice(product, lang);
  const cover = product.images[0];
  const onSale = product.compare_at_cents != null && product.price_cents != null;

  return (
    <article className="relative flex h-full flex-col overflow-hidden rounded-[var(--radius-card)] border border-line bg-surface transition-shadow focus-within:shadow-md hover:shadow-md">
      {cover ? (
        <Image
          src={cover.url}
          alt=""
          width={cover.width}
          height={cover.height}
          unoptimized
          className="aspect-square w-full object-cover"
        />
      ) : (
        <div aria-hidden className="grid aspect-square place-items-center bg-brand-50 text-4xl">
          {product.category?.icon ?? "🛍️"}
        </div>
      )}
      <div className="flex flex-1 flex-col gap-1 p-3">
        <div className="flex flex-wrap gap-1">
          {product.is_featured && (
            <span className="w-fit rounded-full bg-accent-500 px-2 py-0.5 text-xs font-semibold text-white">
              ⭐ {t.plans.featured}
            </span>
          )}
          {product.kind !== "product" && (
            <span className="w-fit rounded-full bg-accent-100 px-2 py-0.5 text-xs font-semibold text-accent-600">
              {s.kinds[product.kind]}
            </span>
          )}
          {product.status === "sold_out" && (
            <span className="w-fit rounded-full bg-canvas px-2 py-0.5 text-xs font-semibold text-muted">{s.soldOut}</span>
          )}
          {product.is_vegetarian != null && (
            <span className="w-fit rounded-full bg-brand-100 px-2 py-0.5 text-xs font-semibold text-brand-700">
              {product.is_vegetarian ? `🟢 ${s.veg}` : `🔴 ${s.nonVeg}`}
            </span>
          )}
        </div>
        <h3 className="line-clamp-2 font-semibold" lang={lang}>
          <Link
            href={`/marketplace/${product.vendor.slug}/${product.id}`}
            className="after:absolute after:inset-0"
          >
            {title}
          </Link>
        </h3>
        <p className="mt-auto text-lg font-bold text-brand-700">
          {price ?? <span className="text-base text-muted">{s.askPrice}</span>}
          {onSale && (
            <s className="ml-2 text-sm font-normal text-muted">
              {money(product.compare_at_cents!, lang, product.currency)}
            </s>
          )}
        </p>
        {showVendor && (
          <p className="truncate text-xs text-muted" lang={lang}>
            {vendorName(product.vendor, lang)}
            {product.vendor.is_verified && " ✓"}
            {product.vendor.city && ` · ${product.vendor.city}`}
          </p>
        )}
      </div>
    </article>
  );
}
