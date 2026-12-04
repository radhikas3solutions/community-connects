"use client";

import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import type { Dictionary } from "@/i18n/dictionaries";
import { BrowserApiError, browserApi } from "@/lib/browser-api";
import type { Plan, Subscription, Vendor } from "@/lib/types";

const input = "w-full rounded-xl border border-line bg-surface px-3 py-2";

type Plans = Dictionary["plans"];
/** Plain strings only: functions can't be passed from a server page to a client component. */
export type PlanOverrideStrings = Pick<
  Plans,
  "names" | "adminTitle" | "adminHint" | "adminShop" | "adminPlan" | "adminNone" | "adminUntil" | "adminNote" | "adminSave" | "adminNotFound" | "error"
> & { adminSaved: string };

/** Admin: give a shop a plan without payment (partners, early vendors), or take it back. */
export function PlanOverrideForm({ t }: { t: PlanOverrideStrings }) {
  const [shop, setShop] = useState("");
  const [plan, setPlan] = useState<Plan | "">("pro");
  const [until, setUntil] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setResult(null);
    // Accept "lakshmi-silks", "/marketplace/lakshmi-silks", an old /shop/ link or the full link.
    const slug = shop.trim().toLowerCase().replace(/\/+$/, "").split("/").pop() ?? "";
    try {
      const vendor = await browserApi<Vendor>(`/api/v1/vendors/${encodeURIComponent(slug)}`);
      const sub = await browserApi<Subscription>(`/api/v1/vendors/${vendor.id}/plan`, {
        method: "PUT",
        body: JSON.stringify({
          plan: plan || null,
          until: plan && until ? new Date(`${until}T23:59:59`).toISOString() : null,
          note: note.trim() || null,
        }),
      });
      setResult({ ok: true, text: t.adminSaved.replace("{plan}", t.names[sub.plan]) });
    } catch (err) {
      const notFound = err instanceof BrowserApiError && (err.status === 404 || err.status === 422);
      setResult({ ok: false, text: notFound ? t.adminNotFound : err instanceof Error ? err.message : t.error });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-3 rounded-[var(--radius-card)] border border-line bg-surface p-4">
      <h2 className="text-xl font-bold">{t.adminTitle}</h2>
      <p className="text-sm text-muted">{t.adminHint}</p>
      <div>
        <label htmlFor="po-shop" className="mb-1 block text-sm font-medium">
          {t.adminShop}
        </label>
        <input id="po-shop" required value={shop} onChange={(e) => setShop(e.target.value)} className={input} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label htmlFor="po-plan" className="mb-1 block text-sm font-medium">
            {t.adminPlan}
          </label>
          <select id="po-plan" value={plan} onChange={(e) => setPlan(e.target.value as Plan | "")} className={input}>
            {(["pro", "starter", "free"] as const).map((p) => (
              <option key={p} value={p}>
                {t.names[p]}
              </option>
            ))}
            <option value="">{t.adminNone}</option>
          </select>
        </div>
        <div>
          <label htmlFor="po-until" className="mb-1 block text-sm font-medium">
            {t.adminUntil}
          </label>
          <input
            id="po-until"
            type="date"
            value={until}
            disabled={!plan}
            min={new Date().toISOString().slice(0, 10)}
            onChange={(e) => setUntil(e.target.value)}
            className={input}
          />
        </div>
      </div>
      <div>
        <label htmlFor="po-note" className="mb-1 block text-sm font-medium">
          {t.adminNote}
        </label>
        <input id="po-note" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} className={input} />
      </div>
      {result && (
        <p role={result.ok ? "status" : "alert"} className={`text-sm ${result.ok ? "text-brand-700" : "text-red-700"}`}>
          {result.text}
        </p>
      )}
      <Button type="submit" disabled={busy}>
        {t.adminSave}
      </Button>
    </form>
  );
}
