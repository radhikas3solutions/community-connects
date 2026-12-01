import type { Metadata } from "next";
import Link from "next/link";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getCategories } from "@/lib/api";
import type { ProductKind } from "@/lib/types";
import { requireMyVendor } from "../../load";
import { ProductForm } from "../ProductForm";

export const metadata: Metadata = { title: "Add an item" };

const DEFAULT_KIND: Record<string, ProductKind> = {
  "shop-restaurants": "menu_item",
  "shop-caterers": "catering_package",
  "shop-beauty": "service",
};

export default async function NewProductPage() {
  const [{ lang, t }, { vendor }, cats] = await Promise.all([
    getDictionary(),
    requireMyVendor("/vendor/products/new"),
    getCategories("shop"),
  ]);
  return (
    <Container className="max-w-3xl py-8">
      <Link href="/vendor/products" className="text-sm text-brand-700 hover:underline">
        ← {t.vendor.products.back}
      </Link>
      <h1 className="mt-2 text-3xl font-bold" lang={lang}>
        {t.vendor.products.newTitle}
      </h1>
      <ProductForm
        vendorId={vendor.id}
        vendorCountry={vendor.country}
        categories={cats.data}
        defaultKind={DEFAULT_KIND[vendor.category?.slug ?? ""] ?? "product"}
        lang={lang}
        t={t.vendor.products}
        shop={{ kinds: t.shop.kinds, veg: t.shop.veg, nonVeg: t.shop.nonVeg }}
      />
    </Container>
  );
}
