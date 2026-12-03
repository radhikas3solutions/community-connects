import type { Metadata } from "next";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getPlans, getSubscription } from "@/lib/api";
import { shortDate, vendorName } from "@/lib/shop";
import { requireMyVendor } from "../load";
import { VendorNav } from "../VendorNav";
import { PlanActions } from "./PlanActions";

export const metadata: Metadata = { title: "Plan & billing" };

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

export default async function VendorPlanPage({ searchParams }: { searchParams: SearchParams }) {
  const [{ lang, t }, { session, vendor }, catalog, sp] = await Promise.all([
    getDictionary(),
    requireMyVendor("/vendor/plan"),
    getPlans(),
    searchParams,
  ]);
  const sub = await getSubscription(session.accessToken, vendor.id);
  const p = t.plans;
  const checkout = Array.isArray(sp.checkout) ? sp.checkout[0] : sp.checkout;
  const notices: { tone: "good" | "warn"; text: string }[] = [];

  if (checkout === "success") notices.push({ tone: "good", text: p.success });
  if (checkout === "cancelled") notices.push({ tone: "warn", text: p.cancelled });
  if (sub.grace_until) notices.push({ tone: "warn", text: p.grace(shortDate(sub.grace_until, lang)) });
  if (sub.hidden_by_plan > 0) notices.push({ tone: "warn", text: p.hiddenByPlan(sub.hidden_by_plan) });
  if (!sub.billing_enabled) notices.push({ tone: "warn", text: p.billingOff });
  else if (vendor.status !== "active") notices.push({ tone: "warn", text: p.notApproved });
  if (vendor.my_role !== "owner") notices.push({ tone: "warn", text: p.ownerOnly });

  const period = sub.current_period_end ? shortDate(sub.current_period_end, lang) : null;
  const status = sub.override_until !== null || (sub.plan !== "free" && !sub.paid_plan)
    ? p.comped(sub.override_until ? shortDate(sub.override_until, lang) : null)
    : period && sub.paid_plan
      ? sub.cancel_at_period_end
        ? p.endsOn(period)
        : p.renews(period)
      : null;

  return (
    <Container className="max-w-5xl py-8">
      <h1 className="mb-4 text-3xl font-bold" lang={lang}>
        {vendorName(vendor, lang)}
      </h1>
      <VendorNav vendor={vendor} t={t.vendor} current="plan" planLabel={`${p.nav} · ${p.names[sub.plan]}`} teamLabel={t.team.nav} />

      <section className="mb-6 flex flex-wrap items-end justify-between gap-3" lang={lang}>
        <div>
          <h2 className="text-2xl font-bold">{p.title}</h2>
          <p className="mt-1 text-muted">
            {p.names[sub.plan]} · {p.usage(sub.live_items, sub.max_items)}
            {status && <> · {status}</>}
          </p>
        </div>
      </section>

      {notices.map((n) => (
        <p
          key={n.text}
          role="status"
          className={`mb-4 rounded-xl border p-4 text-sm ${
            n.tone === "good" ? "border-brand-200 bg-brand-50 text-brand-700" : "border-accent-400 bg-accent-100"
          }`}
          lang={lang}
        >
          {n.text}
        </p>
      ))}

      <PlanActions
        vendorId={vendor.id}
        plans={catalog.data.plans}
        sub={sub}
        canPay={vendor.my_role === "owner"}
        approved={vendor.status === "active"}
        lang={lang}
        t={p}
      />
    </Container>
  );
}
