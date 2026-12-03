import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { ShareListing } from "@/components/ShareListing";
import { ButtonLink } from "@/components/ui/Button";
import { Container } from "@/components/ui/Container";
import { getDictionary, getLang } from "@/i18n/server";
import { getProduct, getVendor } from "@/lib/api";
import { SITE_URL } from "@/lib/env";
import { productShareText, productShareUrl, shareLabels } from "@/lib/share";
import { money, productDescription, productPrice, productTitle, vendorName } from "@/lib/shop";
import { getSession } from "@/lib/supabase/server";
import type { InquiryKind, Product } from "@/lib/types";
import { InquiryForm } from "../../InquiryForm";
import { VendorContact } from "../../VendorContact";

type Params = Promise<{ slug: string; productId: string }>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { productId } = await params;
  const [product, lang] = await Promise.all([getProduct(productId).catch(() => null), getLang()]);
  if (!product) return { title: "Marketplace" };
  const title = `${productTitle(product, lang)} · ${vendorName(product.vendor, lang)}`;
  const description = productDescription(product, lang).slice(0, 200);
  return {
    title,
    description,
    alternates: { canonical: `/marketplace/${product.vendor.slug}/${product.id}` },
    openGraph: { type: "website", title, description, images: product.images[0] ? [product.images[0].url] : undefined },
  };
}

const inquiryKind = (p: Product): InquiryKind =>
  p.kind === "catering_package" ? "catering" : p.kind === "ad" || p.kind === "service" ? "question" : "order";

export default async function ProductPage({ params }: { params: Params }) {
  const { slug, productId } = await params;
  const [session, { lang, t }] = await Promise.all([getSession(), getDictionary()]);
  const s = t.shop;

  let product: Product | null;
  try {
    product = await getProduct(productId, session?.accessToken, { track: true });
  } catch (err) {
    console.error("[shop] product fetch failed", err);
    return (
      <Container className="py-16">
        <p role="status" className="rounded-xl border border-accent-400 bg-accent-100 p-4 text-sm">
          {t.apiOffline}
        </p>
      </Container>
    );
  }
  if (!product) notFound();
  // Old links keep working after a shop changes its address.
  if (product.vendor.slug !== slug) redirect(`/marketplace/${product.vendor.slug}/${product.id}`);
  const vendor = await getVendor(product.vendor.slug, session?.accessToken).catch(() => null);
  if (!vendor) notFound();

  const p = product;
  const title = productTitle(p, lang);
  const description = productDescription(p, lang);
  const price = productPrice(p, lang);
  const isPublic = (p.status === "active" || p.status === "sold_out") && vendor.status === "active";
  const [cover, ...rest] = p.images;

  return (
    <Container className="py-8">
      <Link href={`/marketplace/${vendor.slug}`} className="text-sm text-brand-700 hover:underline" lang={lang}>
        ← {vendorName(vendor, lang)}
      </Link>
      {!isPublic && (
        <p className="mt-4 rounded-xl border border-accent-400 bg-accent-100 p-3 text-sm font-semibold" lang={lang}>
          {s.notPublic} ({t.vendor.products.statuses[p.status]})
          {p.review_note && (
            <span className="mt-1 block font-normal">
              {s.reviewerNote} {p.review_note}
            </span>
          )}
        </p>
      )}

      <div className="mt-6 grid gap-8 lg:grid-cols-2">
        <div className="space-y-3">
          {cover ? (
            <Image
              src={cover.url}
              alt={title}
              width={cover.width}
              height={cover.height}
              unoptimized
              priority
              className="w-full rounded-[var(--radius-card)] border border-line object-cover"
            />
          ) : (
            <div aria-hidden className="grid aspect-square place-items-center rounded-[var(--radius-card)] bg-brand-50 text-7xl">
              {p.category?.icon ?? "🛍️"}
            </div>
          )}
          {rest.length > 0 && (
            <ul className="grid grid-cols-4 gap-2">
              {rest.map((img) => (
                <li key={img.id}>
                  <Image
                    src={img.url}
                    alt=""
                    width={img.width}
                    height={img.height}
                    unoptimized
                    className="aspect-square w-full rounded-xl border border-line object-cover"
                  />
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="space-y-5">
          <div>
            <p className="text-sm font-semibold text-accent-600" lang={lang}>
              {[s.kinds[p.kind], p.category ? (lang === "te" ? p.category.name_te : p.category.name_en) : null]
                .filter(Boolean)
                .join(" · ")}
            </p>
            <h1 className="mt-1 text-3xl font-bold" lang={lang === "te" && p.title_te ? "te" : undefined}>
              {title}
            </h1>
            <p className="mt-2 text-2xl font-bold text-brand-700">
              {price ?? <span className="text-lg text-muted">{s.askPrice}</span>}
              {p.compare_at_cents != null && p.price_cents != null && (
                <s className="ml-3 text-base font-normal text-muted">{money(p.compare_at_cents, lang, p.currency)}</s>
              )}
            </p>
            <p className="mt-1 flex flex-wrap gap-3 text-sm text-muted" lang={lang}>
              {p.status === "sold_out" && <span className="font-semibold">{s.soldOut}</span>}
              {p.stock_qty != null && p.status !== "sold_out" && <span>{s.inStock(p.stock_qty)}</span>}
              {p.min_order_qty != null && <span>{s.minOrder(p.min_order_qty)}</span>}
              {p.is_vegetarian != null && <span>{p.is_vegetarian ? `🟢 ${s.veg}` : `🔴 ${s.nonVeg}`}</span>}
            </p>
          </div>

          {p.variants.length > 0 && (
            <section aria-labelledby="options-heading" lang={lang}>
              <h2 id="options-heading" className="mb-2 text-sm font-semibold text-muted">
                {s.options}
              </h2>
              <ul className="flex flex-wrap gap-2">
                {p.variants.map((v) => {
                  const out = v.stock_qty === 0;
                  const cents = v.price_cents ?? p.price_cents;
                  return (
                    <li
                      key={v.id}
                      className={`rounded-full border px-3 py-1 text-sm ${out ? "border-line text-muted line-through" : "border-ink/30"}`}
                    >
                      {v.label}
                      {cents != null && v.price_cents != null && v.price_cents !== p.price_cents && (
                        <span className="ml-1 text-muted">{money(cents, lang, p.currency)}</span>
                      )}
                      {out && <span className="sr-only"> ({s.soldOut})</span>}
                    </li>
                  );
                })}
              </ul>
            </section>
          )}

          {description && (
            <p className="whitespace-pre-line" lang={lang === "te" && p.description_te ? "te" : "en"}>
              {description}
            </p>
          )}

          <VendorContact
            vendor={vendor}
            t={s}
            size="sm"
            whatsappText={s.whatsappAbout(title, price, `${SITE_URL}/marketplace/${vendor.slug}/${p.id}`)}
          />

          {isPublic && (
            <ShareListing
              text={productShareText(p, lang)}
              url={productShareUrl(p, lang)}
              imageUrl={cover?.url}
              fileName={`${vendor.slug}-${p.id.slice(0, 8)}`}
              labels={shareLabels(t, t.detail.share)}
            />
          )}

          {isPublic && (
            <InquiryForm
              vendorId={vendor.id}
              productId={p.id}
              defaultKind={inquiryKind(p)}
              signedIn={Boolean(session)}
              loginNext={`/marketplace/${vendor.slug}/${p.id}`}
              lang={lang}
              t={s.inquiry}
            />
          )}
          {vendor.can_edit && (
            <ButtonLink href={`/vendor/products/${p.id}`} variant="secondary" size="sm">
              ✏️ {t.vendor.products.edit}
            </ButtonLink>
          )}
          <p className="text-xs text-muted" lang={lang}>
            {s.payNote}
          </p>
        </div>
      </div>
    </Container>
  );
}
