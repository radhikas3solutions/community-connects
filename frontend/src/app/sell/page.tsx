import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getSession } from "@/lib/supabase/server";
import { SellFlow } from "./SellFlow";

export const metadata: Metadata = { title: "Sell or give" };

type SearchParams = Promise<Record<string, string | string[] | undefined>>;
const TYPES = ["sell", "rent", "free"] as const;

/** `?type=free` (Donate) or `?type=rent` (Rent it out) opens the form with that choice picked. */
export default async function SellPage({ searchParams }: { searchParams: SearchParams }) {
  const { type } = await searchParams;
  const initialType = TYPES.find((x) => x === type);
  const session = await getSession();
  const here = initialType ? `/sell?type=${initialType}` : "/sell";
  if (!session) redirect(`/login?next=${encodeURIComponent(here)}`);
  const { lang, t } = await getDictionary();

  return (
    <Container className="max-w-xl py-10">
      <h1 className="text-3xl font-bold" lang={lang}>
        📸 {t.sell.title}
      </h1>
      <p className="mt-2 mb-8 text-muted" lang={lang}>
        {t.sell.intro}
      </p>
      <SellFlow t={t.sell} initialType={initialType} />
    </Container>
  );
}
