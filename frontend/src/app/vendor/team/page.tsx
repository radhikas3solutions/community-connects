import type { Metadata } from "next";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { ApiError, getTeam } from "@/lib/api";
import { vendorName } from "@/lib/shop";
import type { Team } from "@/lib/types";
import { requireMyVendor } from "../load";
import { VendorNav } from "../VendorNav";
import { TeamManager } from "./TeamManager";

export const metadata: Metadata = { title: "Team" };

export default async function TeamPage() {
  const [{ lang, t }, { session, vendor }] = await Promise.all([getDictionary(), requireMyVendor("/vendor/team")]);
  let team: Team | null = null;
  try {
    team = await getTeam(session.accessToken, vendor.id);
  } catch (err) {
    if (!(err instanceof ApiError && err.status === 403)) throw err;
  }

  return (
    <Container className="max-w-3xl py-8">
      <h1 className="mb-4 text-3xl font-bold" lang={lang}>
        {vendorName(vendor, lang)}
      </h1>
      <VendorNav vendor={vendor} t={t.vendor} current="team" teamLabel={t.team.nav} planLabel={`${t.plans.nav} · ${t.plans.names[vendor.plan]}`} />
      <p className="mb-6 text-muted" lang={lang}>
        {t.team.intro}
      </p>
      {team ? (
        <TeamManager vendorId={vendor.id} initial={team} lang={lang} t={t.team} />
      ) : (
        <p className="rounded-xl bg-brand-50 p-4 text-sm">{t.vendor.permissionNeeded}</p>
      )}
    </Container>
  );
}
