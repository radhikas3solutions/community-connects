import Link from "next/link";
import type { Dictionary } from "@/i18n/dictionaries";
import type { HubOverview, HubTipCode, Language } from "@/lib/types";

type T = Dictionary["vendor"]["hub"];

function tipHref(code: HubTipCode, productId: string | null): string {
  switch (code) {
    case "slow_replies":
    case "new_inquiries":
      return "/vendor/inquiries";
    case "unread_chats":
      return "/messages";
    case "first_item":
      return "/vendor/products/new";
    case "plan_hidden":
      return "/vendor/plan";
    case "storefront":
      return "/vendor/storefront";
    default:
      return productId ? `/vendor/products/${productId}` : "/vendor/products";
  }
}

const URGENT: HubTipCode[] = ["slow_replies", "out_of_stock", "first_item"];

/**
 * Business Hub overview: rule-based tips (each links to what needs doing), catalogue numbers,
 * and money tiles that say "not tracked yet" until orders and expenses exist. Only real data.
 */
export function HubPanel({ hub, lang, t }: { hub: HubOverview; lang: Language; t: T }) {
  const cat = hub.catalogue;
  const tiles: [string, number][] = cat
    ? [
        [t.catalogue.live, cat.live],
        [t.catalogue.drafts, cat.drafts],
        [t.catalogue.outOfStock, cat.out_of_stock],
        [t.catalogue.lowStock, cat.low_stock],
      ]
    : [];
  return (
    <div className="mb-8 space-y-6" lang={lang}>
      <section aria-labelledby="hub-tips" className="rounded-[var(--radius-card)] border border-line bg-surface p-4">
        <h2 id="hub-tips" className="mb-3 text-xl font-bold">
          {t.title}
        </h2>
        {hub.tips.length ? (
          <ul className="divide-y divide-line">
            {hub.tips.map((tip) => (
              <li key={tip.code} className="flex items-center justify-between gap-3 py-2 text-sm">
                <p className={URGENT.includes(tip.code) ? "font-semibold" : undefined}>
                  <span aria-hidden className="mr-2">
                    {URGENT.includes(tip.code) ? "🔴" : "•"}
                  </span>
                  {t.tips[tip.code].replace("{n}", String(tip.count))}
                </p>
                <Link
                  href={tipHref(tip.code, tip.product_id)}
                  className="shrink-0 font-semibold text-brand-700 hover:underline"
                >
                  {t.open} →
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted">✓ {t.allDone}</p>
        )}
      </section>

      {tiles.length > 0 && (
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {tiles.map(([label, n]) => (
            <li key={label} className="rounded-[var(--radius-card)] border border-line bg-surface p-4">
              <p className="text-sm text-muted">{label}</p>
              <p className="text-3xl font-bold">{n}</p>
            </li>
          ))}
        </ul>
      )}

      <section aria-labelledby="hub-money">
        <h2 id="hub-money" className="mb-3 text-xl font-bold">
          {t.money.title}
        </h2>
        <ul className="grid gap-3 sm:grid-cols-3">
          {hub.not_tracked.map((key) => (
            <li key={key} className="rounded-[var(--radius-card)] border border-dashed border-line p-4">
              <p className="text-sm text-muted">{t.money[key]}</p>
              <p className="mt-1 font-semibold text-muted">{t.money.notTracked}</p>
            </li>
          ))}
        </ul>
        <p className="mt-2 text-xs text-muted">{t.money.hint}</p>
      </section>
    </div>
  );
}
