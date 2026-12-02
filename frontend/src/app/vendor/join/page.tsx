import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getCategories } from "@/lib/api";
import { loadMyVendor } from "../load";
import { StorefrontForm } from "../StorefrontForm";

export const metadata: Metadata = { title: "Open your shop" };

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

/** `?category=shop-event-decor` opens the form with that category picked: a link to share with a trade. */
export default async function JoinPage({ searchParams }: { searchParams: SearchParams }) {
  const { category } = await searchParams;
  const initialCategory = typeof category === "string" ? category : undefined;
  const here = `/vendor/join${initialCategory ? `?category=${encodeURIComponent(initialCategory)}` : ""}`;
  const [{ lang, t }, { vendor }, cats] = await Promise.all([
    getDictionary(),
    loadMyVendor(here),
    getCategories("shop"),
  ]);
  if (vendor) redirect("/vendor");

  return (
    <Container className="max-w-2xl py-10">
      <Link href="/marketplace" className="text-sm text-brand-700 hover:underline">
        ← {t.shop.title}
      </Link>
      <h1 className="mt-2 text-3xl font-bold" lang={lang}>
        {t.vendor.joinTitle}
      </h1>
      <p className="mt-2 text-muted" lang={lang}>
        {t.vendor.startBody}
      </p>
      <StorefrontForm categories={cats.data} initialCategory={initialCategory} lang={lang} t={t.vendor.form} />
    </Container>
  );
}
