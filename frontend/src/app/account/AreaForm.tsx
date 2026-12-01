"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import type { Dictionary } from "@/i18n/dictionaries";
import { BrowserApiError, browserApi } from "@/lib/browser-api";
import { countryOptions } from "@/lib/geo";
import type { Language, Profile } from "@/lib/types";

const input = "h-11 w-full rounded-xl border border-line bg-surface px-4";

/** The member's ZIP / postcode and country: the home page shows what's near it. */
export function AreaForm({ profile, lang, t }: { profile: Profile; lang: Language; t: Dictionary["account"]["area"] }) {
  const router = useRouter();
  const [zip, setZip] = useState(profile.zip_code ?? "");
  const [city, setCity] = useState(profile.city ?? "");
  const [country, setCountry] = useState(profile.country ?? "US");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const [found, setFound] = useState(Boolean(profile.location));
  const countries = countryOptions(lang === "te" ? "te" : "en");

  async function save(e: FormEvent) {
    e.preventDefault();
    if (!zip.trim() && !city.trim()) return setStatus({ kind: "error", text: t.needOne });
    setBusy(true);
    setStatus(null);
    try {
      const updated = await browserApi<Profile>("/api/v1/me", {
        method: "PATCH",
        body: JSON.stringify({ zip_code: zip.trim() || null, city: city.trim() || null, country }),
      });
      setFound(Boolean(updated.location));
      setStatus(updated.location ? { kind: "ok", text: t.saved } : { kind: "error", text: t.notFound });
      router.refresh();
    } catch (err) {
      const text = err instanceof BrowserApiError && err.status === 422 && err.message ? err.message : t.error;
      setStatus({ kind: "error", text });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form id="area" onSubmit={save} className="mt-6 scroll-mt-24 space-y-3 border-t border-line pt-6 text-sm">
      <div>
        <h2 className="text-base font-semibold">📍 {t.title}</h2>
        <p className="text-muted">{t.help}</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <label className="space-y-1">
          <span className="block font-medium">{t.zip}</span>
          <input
            value={zip}
            onChange={(e) => setZip(e.target.value)}
            maxLength={16}
            autoComplete="postal-code"
            className={input}
          />
        </label>
        <label className="space-y-1">
          <span className="block font-medium">{t.city}</span>
          <input
            value={city}
            onChange={(e) => setCity(e.target.value)}
            maxLength={80}
            autoComplete="address-level2"
            className={input}
          />
        </label>
        <label className="space-y-1">
          <span className="block font-medium">{t.country}</span>
          <select value={country} onChange={(e) => setCountry(e.target.value)} autoComplete="country" className={input}>
            {countries.map((c) => (
              <option key={c.code} value={c.code}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={busy}>
          {busy ? t.saving : t.save}
        </Button>
        {found && !status && <span className="text-brand-700">✓ {t.onFile}</span>}
        {status && (
          <span role={status.kind === "error" ? "alert" : "status"} className={status.kind === "error" ? "text-red-700" : "text-brand-700"}>
            {status.text}
          </span>
        )}
      </div>
    </form>
  );
}
