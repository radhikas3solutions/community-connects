import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getCategories } from "@/lib/api";
import { loadMyVendor } from "../load";
import { StorefrontForm } from "../StorefrontForm";

export const metadata: Metadata = { title: "Open your shop" };

export default async function JoinPage() {
  const [{ lang, t }, { vendor }, cats] = await Promise.all([
    getDictionary(),
    loadMyVendor("/vendor/join"),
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
      <StorefrontForm categories={cats.data} lang={lang} t={t.vendor.form} />
    </Container>
  );
}
