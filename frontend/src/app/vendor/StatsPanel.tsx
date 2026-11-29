import { ButtonLink } from "@/components/ui/Button";
import type { Dictionary } from "@/i18n/dictionaries";
import { productTitle } from "@/lib/shop";
import type { Language, VendorStats } from "@/lib/types";

/** Shop stats on the dashboard: totals (Starter), plus daily bars and top items (Pro). */
export function StatsPanel({ stats, lang, t }: { stats: VendorStats | null; lang: Language; t: Dictionary["plans"] }) {
  if (!stats) {
    return (
      <section className="mb-8 flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-card)] border border-dashed border-line p-4" lang={lang}>
        <p className="text-sm text-muted">📈 {t.statsUpsell}</p>
        <ButtonLink href="/vendor/plan" variant="secondary" size="sm">
          {t.seePlans}
        </ButtonLink>
      </section>
    );
  }
  const totals: [string, number][] = [
    [t.shopViews, stats.storefront_views],
    [t.itemViews, stats.item_views],
    [t.messages, stats.inquiries],
  ];
  const daily = stats.daily ?? [];
  const peak = Math.max(1, ...daily.map((d) => d.storefront_views + d.item_views));

  return (
    <section className="mb-8" aria-labelledby="stats-heading" lang={lang}>
      <h2 id="stats-heading" className="mb-3 text-xl font-bold">
        📈 {t.statsTitle(stats.days)}
      </h2>
      <ul className="grid gap-3 sm:grid-cols-3">
        {totals.map(([label, n]) => (
          <li key={label} className="rounded-[var(--radius-card)] border border-line bg-surface p-4">
            <p className="text-sm text-muted">{label}</p>
            <p className="text-3xl font-bold">{n.toLocaleString(lang === "te" ? "te-IN" : "en-US")}</p>
          </li>
        ))}
      </ul>

      {daily.length > 0 && (
        <figure className="mt-4 rounded-[var(--radius-card)] border border-line bg-surface p-4">
          <figcaption className="mb-2 text-sm text-muted">
            {t.shopViews} + {t.itemViews}
          </figcaption>
          <div className="flex h-24 items-end gap-0.5" role="img" aria-label={`${t.shopViews} + ${t.itemViews}`}>
            {daily.map((d) => {
              const views = d.storefront_views + d.item_views;
              return (
                <div
                  key={d.day}
                  title={`${d.day}: ${views}`}
                  className="flex-1 rounded-t bg-brand-700/80"
                  style={{ height: `${Math.max((views / peak) * 100, views ? 4 : 1)}%` }}
                />
              );
            })}
          </div>
        </figure>
      )}

      {stats.top_items && stats.top_items.length > 0 && (
        <div className="mt-4">
          <h3 className="mb-2 font-semibold">{t.topItems}</h3>
          <ol className="divide-y divide-line rounded-[var(--radius-card)] border border-line bg-surface text-sm">
            {stats.top_items.map((item) => (
              <li key={item.product_id} className="flex justify-between gap-3 p-3">
                <span className="truncate">{productTitle(item, lang)}</span>
                <span className="shrink-0 text-muted">
                  {t.views(item.views)} · {t.messages} {item.inquiries}
                </span>
              </li>
            ))}
          </ol>
        </div>
      )}
    </section>
  );
}
