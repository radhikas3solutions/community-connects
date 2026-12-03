"use client";

import { useEffect, useState } from "react";
import { Button } from "@/components/ui/Button";
import type { Dictionary } from "@/i18n/dictionaries";
import { BrowserApiError, browserApi } from "@/lib/browser-api";
import { fieldLabel } from "@/lib/categories";
import { fromCents, toCents } from "@/lib/shop";
import type { CategoryAttribute, Language, Product, ProductVariant } from "@/lib/types";
import { inputClass } from "../Field";
import { suggestionKey } from "./AiStudio";

type T = Dictionary["vendor"]["products"]["variants"];

/** An editable row: money as text (dollars) until saved. */
type Row = {
  id?: string;
  options: ProductVariant["options"];
  label: string;
  sku: string;
  price: string;
  cost: string;
  stock: string;
  active: boolean;
};

const toRow = (v: ProductVariant): Row => ({
  id: v.id,
  options: v.options,
  label: v.label,
  sku: v.sku ?? "",
  price: fromCents(v.price_cents),
  cost: fromCents(v.cost_cents ?? null),
  stock: v.stock_qty?.toString() ?? "",
  active: v.is_active,
});

const small = `${inputClass} h-9 px-2 text-sm`;

/**
 * A shop item's options (sizes, colours…): add every combination of a few values, then set each
 * option's SKU, price, cost and stock. Saved as one list.
 */
export function VariantsEditor({
  product,
  axes,
  lang,
  t,
}: {
  product: Product;
  axes: CategoryAttribute[];
  lang: Language;
  t: T;
}) {
  const [rows, setRows] = useState<Row[]>(product.variants.map(toRow));
  const [picked, setPicked] = useState<Record<string, string[]>>({});
  const [typed, setTyped] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const [suggested, setSuggested] = useState(false);

  // Options the AI Listing Studio saw in the photos: prefill the choices for the owner to check.
  useEffect(() => {
    let raw: string | null = null;
    try {
      raw = sessionStorage.getItem(suggestionKey(product.id));
      sessionStorage.removeItem(suggestionKey(product.id));
    } catch {
      return;
    }
    if (!raw) return;
    let found: Record<string, string[]>;
    try {
      found = JSON.parse(raw) as Record<string, string[]>;
    } catch {
      return;
    }
    const nextPicked: Record<string, string[]> = {};
    const nextTyped: Record<string, string> = {};
    for (const [key, list] of Object.entries(found)) {
      const axis = axes.find((a) => a.key === key);
      if (axis?.kind === "select") nextPicked[key] = list.filter((v) => axis.options.some((o) => o.value === v));
      else if (axis || key === "option") nextTyped[key] = list.join(", ");
    }
    // Reading browser storage after hydration is the point of this effect.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setPicked(nextPicked);
    setTyped(nextTyped);
    setSuggested(true);
  }, [product.id, axes]);

  const update = (i: number, patch: Partial<Row>) => setRows((prev) => prev.map((r, j) => (j === i ? { ...r, ...patch } : r)));

  function values(): Record<string, string[]> {
    const out: Record<string, string[]> = {};
    for (const a of axes) {
      const list = a.kind === "select" ? (picked[a.key] ?? []) : splitList(typed[a.key]);
      if (list.length) out[a.key] = list;
    }
    const other = splitList(typed.option);
    if (other.length) out.option = other;
    return out;
  }

  async function call(path: string, method: "POST" | "PUT", body: unknown) {
    setBusy(true);
    setMessage(null);
    try {
      const saved = await browserApi<Product>(path, { method, body: JSON.stringify(body) });
      setRows(saved.variants.map(toRow));
      setMessage({ kind: "ok", text: t.saved });
    } catch (err) {
      setMessage({ kind: "error", text: err instanceof BrowserApiError && err.message ? err.message : t.error });
    } finally {
      setBusy(false);
    }
  }

  function save() {
    const variants = rows.map((r) => ({
      ...(r.id ? { id: r.id } : {}),
      options: r.options,
      sku: r.sku.trim() || null,
      price_cents: toCents(r.price),
      cost_cents: toCents(r.cost),
      stock_qty: r.stock.trim() === "" ? null : Math.max(0, Math.round(Number(r.stock))),
      is_active: r.active,
    }));
    if (variants.some((v) => Number.isNaN(v.price_cents) || Number.isNaN(v.cost_cents) || Number.isNaN(v.stock_qty))) {
      setMessage({ kind: "error", text: t.error });
      return;
    }
    void call(`/api/v1/products/${product.id}/variants`, "PUT", { variants });
  }

  const chosen = values();
  return (
    <section aria-labelledby="variants-heading" className="mt-10 space-y-4 rounded-[var(--radius-card)] border border-line bg-surface p-4" lang={lang}>
      <div>
        <h2 id="variants-heading" className="text-xl">
          {t.title}
        </h2>
        <p className="text-sm text-muted">{t.intro}</p>
      </div>

      <div className="space-y-3 rounded-xl bg-brand-50 p-3">
        {suggested && (
          <p role="status" className="text-sm font-medium text-brand-700">
            ✨ {t.suggested}
          </p>
        )}
        {axes.map((a) =>
          a.kind === "select" ? (
            <fieldset key={a.key}>
              <legend className="mb-1 text-sm font-medium">{fieldLabel(a, lang)}</legend>
              <div className="flex flex-wrap gap-2">
                {a.options.map((o) => {
                  const on = (picked[a.key] ?? []).includes(o.value);
                  return (
                    <label key={o.value} className={`cursor-pointer rounded-full border px-3 py-1 text-sm ${on ? "border-ink bg-ink text-white" : "border-line bg-surface"}`}>
                      <input
                        type="checkbox"
                        className="sr-only"
                        checked={on}
                        onChange={() =>
                          setPicked((prev) => ({
                            ...prev,
                            [a.key]: on ? (prev[a.key] ?? []).filter((x) => x !== o.value) : [...(prev[a.key] ?? []), o.value],
                          }))
                        }
                      />
                      {lang === "te" ? o.label_te : o.label_en}
                    </label>
                  );
                })}
              </div>
            </fieldset>
          ) : (
            <div key={a.key}>
              <label htmlFor={`axis-${a.key}`} className="mb-1 block text-sm font-medium">
                {fieldLabel(a, lang)}
              </label>
              <input
                id={`axis-${a.key}`}
                value={typed[a.key] ?? ""}
                onChange={(e) => setTyped((prev) => ({ ...prev, [a.key]: e.target.value }))}
                placeholder={t.valuesHint}
                className={inputClass}
              />
            </div>
          ),
        )}
        <div>
          <label htmlFor="axis-option" className="mb-1 block text-sm font-medium">
            {t.other}
          </label>
          <input
            id="axis-option"
            value={typed.option ?? ""}
            onChange={(e) => setTyped((prev) => ({ ...prev, option: e.target.value }))}
            placeholder={t.valuesHint}
            className={inputClass}
          />
        </div>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          disabled={busy || Object.keys(chosen).length === 0 || Object.keys(chosen).length > 3}
          onClick={() => call(`/api/v1/products/${product.id}/variants/generate`, "POST", { values: chosen })}
        >
          {t.generate}
        </Button>
      </div>

      {rows.length === 0 ? (
        <p className="text-sm text-muted">{t.empty}</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[40rem] text-sm">
            <thead>
              <tr className="text-left text-muted">
                <th className="py-1 pr-2 font-medium">{t.option}</th>
                <th className="py-1 pr-2 font-medium">{t.sku}</th>
                <th className="py-1 pr-2 font-medium">{t.price}</th>
                <th className="py-1 pr-2 font-medium">{t.cost}</th>
                <th className="py-1 pr-2 font-medium">{t.stock}</th>
                <th className="py-1 pr-2 font-medium">{t.active}</th>
                <th className="py-1 font-medium">
                  <span className="sr-only">{t.remove}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={r.id ?? `new-${i}`} className="border-t border-line">
                  <td className="py-1 pr-2 font-medium">{r.label}</td>
                  <td className="py-1 pr-2">
                    <input aria-label={`${t.sku} ${r.label}`} value={r.sku} maxLength={64} onChange={(e) => update(i, { sku: e.target.value })} className={small} />
                  </td>
                  <td className="py-1 pr-2">
                    <input aria-label={`${t.price} ${r.label}`} inputMode="decimal" value={r.price} placeholder={fromCents(product.price_cents)} onChange={(e) => update(i, { price: e.target.value })} className={`${small} w-24`} />
                  </td>
                  <td className="py-1 pr-2">
                    <input aria-label={`${t.cost} ${r.label}`} inputMode="decimal" value={r.cost} onChange={(e) => update(i, { cost: e.target.value })} className={`${small} w-24`} />
                  </td>
                  <td className="py-1 pr-2">
                    <input aria-label={`${t.stock} ${r.label}`} inputMode="numeric" value={r.stock} onChange={(e) => update(i, { stock: e.target.value })} className={`${small} w-20`} />
                  </td>
                  <td className="py-1 pr-2 text-center">
                    <input type="checkbox" aria-label={`${t.active} ${r.label}`} checked={r.active} onChange={(e) => update(i, { active: e.target.checked })} />
                  </td>
                  <td className="py-1 text-right">
                    <Button type="button" variant="ghost" size="sm" onClick={() => setRows((prev) => prev.filter((_, j) => j !== i))}>
                      {t.remove}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <Button type="button" disabled={busy} onClick={save}>
          {t.save}
        </Button>
        {message && (
          <p role={message.kind === "error" ? "alert" : "status"} className={`text-sm ${message.kind === "error" ? "text-accent-600" : "text-muted"}`}>
            {message.kind === "ok" ? "✓ " : ""}
            {message.text}
          </p>
        )}
      </div>
    </section>
  );
}

function splitList(value: string | undefined): string[] {
  return [...new Set((value ?? "").split(",").map((v) => v.trim()).filter(Boolean))];
}
