import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { ButtonLink } from "@/components/ui/Button";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getVendorProducts } from "@/lib/api";
import { productPrice, productTitle, vendorName } from "@/lib/shop";
import { requireMyVendor } from "../load";
import { VendorNav } from "../VendorNav";

export const metadata: Metadata = { title: "My items" };

export default async function VendorProductsPage() {
  const [{ lang, t }, { session, vendor }] = await Promise.all([getDictionary(), requireMyVendor("/vendor/products")]);
  const products = await getVendorProducts(session.accessToken, vendor.id);
  const v = t.vendor;

  return (
    <Container className="max-w-4xl py-8">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-3xl font-bold" lang={lang}>
          {vendorName(vendor, lang)}
        </h1>
        <ButtonLink href="/vendor/products/new">➕ {v.newItem}</ButtonLink>
      </div>
      <VendorNav vendor={vendor} t={v} current="products" />
      {products.length === 0 ? (
        <p className="rounded-xl border border-dashed border-line p-8 text-center text-muted" lang={lang}>
          {v.products.empty}
        </p>
      ) : (
        <ul className="divide-y divide-line rounded-[var(--radius-card)] border border-line bg-surface">
          {products.map((p) => (
            <li key={p.id} className="flex items-center gap-3 p-3">
              {p.images[0] ? (
                <Image
                  src={p.images[0].url}
                  alt=""
                  width={p.images[0].width}
                  height={p.images[0].height}
                  unoptimized
                  className="size-14 shrink-0 rounded-xl object-cover"
                />
              ) : (
                <span aria-hidden className="grid size-14 shrink-0 place-items-center rounded-xl bg-brand-50 text-2xl">
                  {p.category?.icon ?? "🛍️"}
                </span>
              )}
              <div className="min-w-0 flex-1">
                <Link href={`/vendor/products/${p.id}`} className="block truncate font-semibold hover:underline" lang={lang}>
                  {productTitle(p, lang)}
                </Link>
                <p className="text-sm text-muted" lang={lang}>
                  {[t.shop.kinds[p.kind], productPrice(p, lang) ?? t.shop.askPrice].join(" · ")}
                </p>
              </div>
              <span
                className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-semibold ${
                  p.status === "active" ? "bg-brand-100 text-brand-700" : p.status === "taken_down" ? "bg-red-100 text-red-700" : "bg-canvas text-muted"
                }`}
              >
                {v.products.statuses[p.status]}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Container>
  );
}
