"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { dictionaries } from "@/i18n/dictionaries";
import { BrowserApiError, browserApi } from "@/lib/browser-api";
import { money } from "@/lib/shop";
import type { BillingInterval, Language, PlanInfo, Subscription } from "@/lib/types";

type Props = {
  vendorId: string;
  plans: PlanInfo[];
  sub: Subscription;
  /** Only the owner (or an admin) can pay; staff see the plans read-only. */
  canPay: boolean;
  /** False while the shop waits for review. */
  approved: boolean;
  lang: Language;
};

/** Plan cards with a monthly / yearly switch; paying and managing happen on Stripe. */
export function PlanActions({ vendorId, plans, sub, canPay, approved, lang }: Props) {
  // Read here, not passed in: this text includes functions, which a server page can't hand to a client component.
  const t = dictionaries[lang].plans;
  const [interval, setInterval] = useState<BillingInterval>(sub.interval ?? "month");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const subscribed = sub.paid_plan !== null && sub.has_billing_account;

  async function go(key: string, path: string, body?: object) {
    setBusy(key);
    setError(null);
    try {
      const { url } = await browserApi<{ url: string }>(path, {
        method: "POST",
        body: body ? JSON.stringify(body) : undefined,
      });
      window.location.assign(url);
    } catch (err) {
      setBusy(null);
      setError(err instanceof BrowserApiError && err.code !== "error" ? err.message : t.error);
    }
  }

  const features = (p: PlanInfo) =>
    [
      t.items(p.max_items),
      t.contactSelling,
      p.stats === "basic" && t.statsBasic,
      p.stats === "full" && t.statsFull,
      p.featured_per_month > 0 && t.featuredSlot,
      p.staff_accounts && t.staff,
      p.social_posts_per_month > 0 && t.postWriter(p.social_posts_per_month),
      p.auto_post && t.autoPost,
      p.checkout && t.checkout,
    ].filter((f): f is string => Boolean(f));

  return (
    <div lang={lang}>
      {subscribed && canPay && (
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-card)] border border-line bg-surface p-4">
          <p className="text-sm text-muted">{t.manageHint}</p>
          <Button
            variant="secondary"
            disabled={busy !== null}
            onClick={() => go("portal", `/api/v1/vendors/${vendorId}/billing/portal`)}
          >
            {busy === "portal" ? t.redirecting : t.manage}
          </Button>
        </div>
      )}

      <fieldset className="mb-4 inline-flex rounded-full border border-line bg-surface p-1 text-sm">
        <legend className="sr-only">{t.title}</legend>
        {(["month", "year"] as const).map((i) => (
          <label
            key={i}
            className={`cursor-pointer rounded-full px-4 py-1.5 ${
              interval === i ? "bg-brand-700 font-semibold text-white" : "text-muted"
            }`}
          >
            <input
              type="radio"
              name="interval"
              value={i}
              checked={interval === i}
              onChange={() => setInterval(i)}
              className="sr-only"
            />
            {i === "month" ? t.monthly : t.yearly}
          </label>
        ))}
      </fieldset>

      <ul className="grid gap-4 md:grid-cols-3">
        {plans.map((p) => {
          const current = p.plan === sub.plan;
          const price = interval === "month" ? p.price_month_cents : p.price_year_cents;
          const paid = p.plan !== "free";
          return (
            <li
              key={p.plan}
              className={`flex flex-col rounded-[var(--radius-card)] border bg-surface p-5 ${
                current ? "border-brand-700 ring-2 ring-brand-200" : "border-line"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-xl font-bold">{t.names[p.plan]}</h2>
                {current && (
                  <span className="rounded-full bg-brand-100 px-2 py-0.5 text-xs font-semibold text-brand-700">
                    {t.currentBadge}
                  </span>
                )}
              </div>
              <p className="mt-2 text-3xl font-bold">
                {paid ? money(price, lang) : t.free}
                {paid && (
                  <span className="text-base font-normal text-muted">{interval === "month" ? t.perMonth : t.perYear}</span>
                )}
              </p>
              <ul className="mt-4 flex-1 space-y-2 text-sm">
                {features(p).map((f) => (
                  <li key={f} className="flex gap-2">
                    <span aria-hidden className="text-brand-700">
                      ✓
                    </span>
                    {f}
                  </li>
                ))}
              </ul>
              {paid && !current && !subscribed && canPay && approved && sub.billing_enabled && (
                <Button
                  className="mt-5"
                  disabled={busy !== null}
                  onClick={() =>
                    go(p.plan, `/api/v1/vendors/${vendorId}/billing/checkout`, { plan: p.plan, interval })
                  }
                >
                  {busy === p.plan ? t.redirecting : t.choose(t.names[p.plan])}
                </Button>
              )}
              {paid && !current && subscribed && canPay && (
                <Button
                  className="mt-5"
                  variant="secondary"
                  disabled={busy !== null}
                  onClick={() => go("portal", `/api/v1/vendors/${vendorId}/billing/portal`)}
                >
                  {busy === "portal" ? t.redirecting : t.choose(t.names[p.plan])}
                </Button>
              )}
            </li>
          );
        })}
      </ul>

      {error && (
        <p role="alert" className="mt-4 text-sm text-red-700">
          {error}
        </p>
      )}
      <p className="mt-6 text-xs text-muted">🔒 {t.secure}</p>
    </div>
  );
}
