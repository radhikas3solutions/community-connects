import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getSession } from "@/lib/supabase/server";
import { AcceptInvite } from "./AcceptInvite";

export const metadata: Metadata = { title: "Join a shop team" };

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

/** Opened from the invitation email. Signs the person in first, then joins on a button press. */
export default async function JoinTeamPage({ searchParams }: { searchParams: SearchParams }) {
  const { token } = await searchParams;
  const value = typeof token === "string" ? token : "";
  if (!(await getSession())) {
    redirect(`/login?next=${encodeURIComponent(`/vendor/team/join?token=${value}`)}`);
  }
  const { lang, t } = await getDictionary();
  return (
    <Container className="max-w-xl py-10">
      <h1 className="mb-6 text-3xl" lang={lang}>
        {t.team.join.title}
      </h1>
      {value ? <AcceptInvite token={value} t={t.team} /> : <p>{t.team.join.missing}</p>}
    </Container>
  );
}
