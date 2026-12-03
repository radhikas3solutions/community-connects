import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getCategories, getProduct } from "@/lib/api";
import { requireMyVendor } from "../../load";
import { ProductForm } from "../ProductForm";
import { VariantsEditor } from "../VariantsEditor";
import { fieldsFor } from "@/lib/categories";

export const metadata: Metadata = { title: "Edit item" };

export default async function EditProductPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ ai?: string }>;
}) {
  const [{ id }, { ai }] = await Promise.all([params, searchParams]);
  const [{ lang, t }, { session, vendor }, cats] = await Promise.all([
    getDictionary(),
    requireMyVendor(`/vendor/products/${id}`),
    getCategories("shop"),
  ]);
  const product = await getProduct(id, session.accessToken);
  if (!product || product.vendor.id !== vendor.id) notFound();

  return (
    <Container className="max-w-3xl py-8">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <Link href="/vendor/products" className="text-sm text-brand-700 hover:underline">
          ← {t.vendor.products.back}
        </Link>
        <Link href={`/marketplace/${vendor.slug}/${product.id}`} className="text-sm text-brand-700 hover:underline">
          👀 {t.vendor.view}
        </Link>
      </div>
      <h1 className="mt-2 text-3xl font-bold" lang={lang}>
        {t.vendor.products.editTitle}
      </h1>
      {ai === "1" && product.status === "draft" && (
        <p role="status" className="mt-4 rounded-xl border border-brand-200 bg-brand-50 p-3 text-sm" lang={lang}>
          ✨ {t.vendor.products.studio.review}
        </p>
      )}
      <ProductForm
        key={product.updated_at + product.images.length}
        vendorId={vendor.id}
        vendorCountry={vendor.country}
        product={product}
        categories={cats.data}
        defaultKind={product.kind}
        lang={lang}
        t={t.vendor.products}
        shop={{ kinds: t.shop.kinds, veg: t.shop.veg, nonVeg: t.shop.nonVeg }}
      />
      <VariantsEditor
        key={`variants-${product.updated_at}`}
        product={product}
        axes={fieldsFor(cats.data, product.category?.id).filter((a) => a.kind === "text" || a.kind === "select")}
        lang={lang}
        t={t.vendor.products.variants}
      />
    </Container>
  );
}
