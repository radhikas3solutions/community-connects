import type { Dictionary } from "@/i18n/dictionaries";
import { fieldLabel } from "@/lib/categories";
import type { CategoryAttribute, Language, ListingQuality } from "@/lib/types";

/** The owner's view of how complete a listing is, with the next things to add. */
export function QualityPanel({
  quality,
  fields,
  lang,
  t,
}: {
  quality: ListingQuality;
  fields: CategoryAttribute[];
  lang: Language;
  t: Dictionary["quality"];
}) {
  const names = new Map(fields.map((f) => [f.key, fieldLabel(f, lang)]));
  const todo = quality.parts.filter((p) => p.tips.length > 0);
  const tone = quality.score >= 80 ? "bg-emerald-600" : quality.score >= 50 ? "bg-accent-500" : "bg-accent-600";

  return (
    <section aria-labelledby="quality-heading" className="mt-6 rounded-[var(--radius-card)] border border-line bg-surface p-4" lang={lang}>
      <div className="flex items-baseline justify-between gap-3">
        <h2 id="quality-heading" className="text-lg">
          {t.title}
        </h2>
        <p className="text-2xl font-semibold tabular-nums">
          {quality.score}
          <span className="text-sm font-normal text-muted">/100</span>
        </p>
      </div>
      <div
        className="mt-2 h-2 overflow-hidden rounded-full bg-brand-100"
        role="meter"
        aria-label={t.title}
        aria-valuenow={quality.score}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div className={`h-full ${tone}`} style={{ width: `${quality.score}%` }} />
      </div>
      <p className="mt-2 text-xs text-muted">{t.note}</p>

      {todo.length === 0 ? (
        <p className="mt-3 text-sm">✓ {t.allGood}</p>
      ) : (
        <ul className="mt-3 space-y-2 text-sm">
          {todo.map((part) => (
            <li key={part.key} className="flex gap-3">
              <span className="w-28 shrink-0 text-muted">
                {t.parts[part.key]} <span className="tabular-nums">{part.points}/{part.max}</span>
              </span>
              <span>
                {part.tips
                  .map((tip) =>
                    (t.tips[tip] ?? tip).replace("{fields}", part.missing.map((k) => names.get(k) ?? k).join(", ")),
                  )
                  .join(" ")}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
