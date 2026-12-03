"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import type { Dictionary } from "@/i18n/dictionaries";
import { PlaceSearch } from "@/components/PlaceSearch";
import { BrowserApiError, browserApi } from "@/lib/browser-api";
import { countryName, countryOptions, type Place } from "@/lib/geo";
import { WEEKDAYS, type Category, type Language, type Vendor, type Weekday } from "@/lib/types";
import { Field, inputClass as input } from "./Field";

const TEXT_FIELDS = [
  "name",
  "name_te",
  "tagline",
  "about_en",
  "about_te",
  "slug",
  "phone",
  "whatsapp",
  "email",
  "website",
  "instagram",
  "facebook",
  "address_line1",
  "address_line2",
  "city",
  "region",
  "zip_code",
  "country",
  "service_area",
  "policies",
] as const;
type TextField = (typeof TEXT_FIELDS)[number];
const FLAGS = ["offers_pickup", "offers_delivery", "offers_shipping"] as const;
type Flag = (typeof FLAGS)[number];

const orNull = (s: string) => s.trim() || null;

type DayHours = { open: boolean; from: string; to: string };

/** One opening time per day in the form (the API allows up to three). */
function initialHours(vendor?: Vendor): Record<Weekday, DayHours> {
  return Object.fromEntries(
    WEEKDAYS.map((d) => {
      const first = vendor?.hours?.[d]?.[0];
      return [d, { open: Boolean(first), from: first?.[0] ?? "10:00", to: first?.[1] ?? "18:00" }];
    }),
  ) as Record<Weekday, DayHours>;
}

type Props = {
  vendor?: Vendor;
  categories: Category[];
  /** Slug of the category to pick for a new shop, from a sign-up link (?category=…). */
  initialCategory?: string;
  lang: Language;
  t: Dictionary["vendor"]["form"];
  /** Weekday names and "Closed" (from the shop dictionary). */
  days?: Dictionary["shop"]["days"];
  closed?: string;
};

/** Create a shop (no `vendor`) or edit its details. */
export function StorefrontForm({ vendor, categories, initialCategory, lang, t, days, closed }: Props) {
  const router = useRouter();
  const [f, setF] = useState<Record<TextField, string>>(
    () => Object.fromEntries(TEXT_FIELDS.map((k) => [k, (vendor?.[k] as string | null) ?? ""])) as Record<TextField, string>,
  );
  const [flags, setFlags] = useState<Record<Flag, boolean>>({
    offers_pickup: vendor?.offers_pickup ?? true,
    offers_delivery: vendor?.offers_delivery ?? false,
    offers_shipping: vendor?.offers_shipping ?? false,
  });
  const [showExact, setShowExact] = useState(vendor?.show_exact_address ?? true);
  const [found, setFound] = useState<string | null>(vendor?.formatted_address ?? null);
  const countries = countryOptions(lang === "te" ? "te" : "en");
  const [categoryId, setCategoryId] = useState(() => {
    if (vendor) return vendor.category ? String(vendor.category.id) : "";
    const picked = categories.find((c) => c.slug === initialCategory);
    return picked ? String(picked.id) : "";
  });
  const [hours, setHours] = useState(() => initialHours(vendor));
  const [hoursNote, setHoursNote] = useState(vendor?.hours_note ?? "");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const set = (key: TextField) => (e: { target: { value: string } }) => {
    if (["address_line1", "city", "region", "zip_code", "country"].includes(key)) setFound(null);
    setF((prev) => ({ ...prev, [key]: e.target.value }));
  };

  function pickAddress(p: Place) {
    setF((prev) => ({
      ...prev,
      address_line1: p.line1 || prev.address_line1,
      city: p.city || prev.city,
      region: p.region,
      zip_code: p.postcode || prev.zip_code,
      country: p.country || prev.country,
    }));
    setFound(p.label);
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMessage(null);
    const body: Record<string, unknown> = {
      ...Object.fromEntries(TEXT_FIELDS.map((k) => [k, orNull(f[k])])),
      ...flags,
      show_exact_address: showExact,
      category_id: categoryId ? Number(categoryId) : null,
    };
    if (vendor) {
      const week = Object.fromEntries(
        WEEKDAYS.filter((d) => hours[d].open).map((d) => [d, [[hours[d].from, hours[d].to]]]),
      );
      body.hours = Object.keys(week).length ? week : null;
      body.hours_note = orNull(hoursNote);
    }
    if (body.slug) body.slug = String(body.slug).toLowerCase();
    else delete body.slug; // created from the name / left unchanged
    try {
      if (vendor) {
        await browserApi(`/api/v1/vendors/${vendor.id}`, { method: "PATCH", body: JSON.stringify(body) });
        setMessage({ kind: "ok", text: t.saved });
        router.refresh();
      } else {
        await browserApi("/api/v1/vendors", { method: "POST", body: JSON.stringify(body) });
        router.push("/vendor");
        router.refresh();
      }
    } catch (err) {
      const text = err instanceof BrowserApiError && err.status !== 401 && err.message ? err.message : t.error;
      setMessage({ kind: "error", text });
    } finally {
      setBusy(false);
    }
  }

  const area = (key: TextField, rows = 4, max = 5000) => (
    <textarea id={key} rows={rows} maxLength={max} value={f[key]} onChange={set(key)} className={input} />
  );
  const text = (key: TextField, props: Record<string, unknown> = {}) => (
    <input id={key} value={f[key]} onChange={set(key)} className={input} {...props} />
  );

  return (
    <form onSubmit={submit} className="mt-6 space-y-5" lang={lang}>
      {vendor && !vendor.address_verified && (
        <p role="alert" className="rounded-xl border border-accent-400 bg-accent-100 p-3 text-sm font-medium">
          📍 {t.addressMissing}{" "}
          <a href="#address" className="underline">
            {t.address} ↓
          </a>
        </p>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t.name} htmlFor="name">
          {text("name", { required: true, minLength: 2, maxLength: 120 })}
        </Field>
        <Field label={t.nameTe} htmlFor="name_te">
          {text("name_te", { maxLength: 240, lang: "te" })}
        </Field>
      </div>
      <Field label={t.category} htmlFor="category">
        <select id="category" required value={categoryId} onChange={(e) => setCategoryId(e.target.value)} className={input}>
          <option value="">{t.pickCategory}</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.icon} {lang === "te" ? c.name_te : c.name_en}
            </option>
          ))}
        </select>
      </Field>
      <Field label={t.tagline} htmlFor="tagline" hint={t.taglineHelp}>
        {text("tagline", { maxLength: 160 })}
      </Field>
      <Field label={t.about} htmlFor="about_en">
        {area("about_en")}
      </Field>
      <Field label={t.aboutTe} htmlFor="about_te">
        {area("about_te", 3, 10000)}
      </Field>
      <Field label={t.slug} htmlFor="slug" hint={t.slugHelp}>
        {text("slug", { pattern: "[a-z0-9][a-z0-9-]{1,62}[a-z0-9]", maxLength: 64, autoCapitalize: "none" })}
      </Field>

      <fieldset className="space-y-4 rounded-[var(--radius-card)] border border-line p-4">
        <legend className="px-1 font-semibold">{t.contact}</legend>
        <p className="text-xs text-muted">{t.contactHelp}</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t.whatsapp} htmlFor="whatsapp">
            {text("whatsapp", { type: "tel", placeholder: "+1 703 555 0123" })}
          </Field>
          <Field label={t.phone} htmlFor="phone">
            {text("phone", { type: "tel", placeholder: "703-555-0123" })}
          </Field>
          <Field label={t.email} htmlFor="email">
            {text("email", { type: "email", maxLength: 320 })}
          </Field>
          <Field label={t.website} htmlFor="website">
            {text("website", { maxLength: 500 })}
          </Field>
          <Field label={t.instagram} htmlFor="instagram">
            {text("instagram", { maxLength: 100, placeholder: "@your_shop", autoCapitalize: "none" })}
          </Field>
          <Field label={t.facebook} htmlFor="facebook">
            {text("facebook", { maxLength: 500 })}
          </Field>
        </div>
      </fieldset>

      <fieldset id="address" className="scroll-mt-24 space-y-4 rounded-[var(--radius-card)] border border-line p-4">
        <legend className="px-1 font-semibold">📍 {t.address}</legend>
        <p className="text-xs text-muted">{t.addressHelp}</p>
        <PlaceSearch
          id="address-search"
          kind="address"
          label={t.addressSearch}
          placeholder={t.addressHint}
          noMatches={t.noMatches}
          lang={lang}
          onPick={pickAddress}
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t.addressLine1} htmlFor="address_line1">
            {text("address_line1", { required: true, maxLength: 200, autoComplete: "address-line1" })}
          </Field>
          <Field label={t.addressLine2} htmlFor="address_line2">
            {text("address_line2", { maxLength: 200, autoComplete: "address-line2" })}
          </Field>
          <Field label={t.city} htmlFor="city">
            {text("city", { required: true, maxLength: 80, autoComplete: "address-level2" })}
          </Field>
          <Field label={t.region} htmlFor="region">
            {text("region", { maxLength: 80, autoComplete: "address-level1" })}
          </Field>
          <Field label={t.zip} htmlFor="zip_code">
            {text("zip_code", { maxLength: 16, pattern: "[A-Za-z0-9][A-Za-z0-9 \\-]{1,14}", autoComplete: "postal-code" })}
          </Field>
          <Field label={t.country} htmlFor="country">
            <select
              id="country"
              required
              value={f.country}
              onChange={set("country")}
              autoComplete="country"
              className={input}
            >
              <option value="">{t.pickCountry}</option>
              {f.country && !countries.some((c) => c.code === f.country) && (
                <option value={f.country}>{countryName(f.country)}</option>
              )}
              {countries.map((c) => (
                <option key={c.code} value={c.code}>
                  {c.name}
                </option>
              ))}
            </select>
          </Field>
        </div>
        {found && (
          <p role="status" className="text-sm text-brand-700">
            ✓ {t.addressFound} {found}
          </p>
        )}
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" checked={showExact} onChange={(e) => setShowExact(e.target.checked)} className="mt-0.5 size-4" />
          <span>
            {t.showExact}
            <span className="block text-xs text-muted">{t.showExactHelp}</span>
          </span>
        </label>
        <Field label={t.serviceArea} htmlFor="service_area">
          {text("service_area", { maxLength: 200 })}
        </Field>
      </fieldset>
      <div className="flex flex-wrap gap-4">
        {FLAGS.map((k) => (
          <label key={k} className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={flags[k]}
              onChange={(e) => setFlags((prev) => ({ ...prev, [k]: e.target.checked }))}
              className="size-4"
            />
            {k === "offers_pickup" ? t.pickup : k === "offers_delivery" ? t.delivery : t.shipping}
          </label>
        ))}
      </div>
      <Field label={t.policies} htmlFor="policies" hint={t.policiesHelp}>
        {area("policies", 3)}
      </Field>
      {vendor && (
        <fieldset className="space-y-2 rounded-xl border border-line p-4">
          <legend className="px-1 font-semibold">{t.hoursTitle}</legend>
          <p className="text-xs text-muted">{t.hoursHelp}</p>
          {WEEKDAYS.map((d) => (
            <div key={d} className="flex flex-wrap items-center gap-2 text-sm">
              <label className="flex w-36 items-center gap-2">
                <input
                  type="checkbox"
                  checked={hours[d].open}
                  onChange={(e) => setHours((prev) => ({ ...prev, [d]: { ...prev[d], open: e.target.checked } }))}
                  className="size-4"
                />
                {days?.[d] ?? d}
              </label>
              {hours[d].open ? (
                <>
                  <input
                    type="time"
                    aria-label={`${days?.[d] ?? d} ${t.opens}`}
                    value={hours[d].from}
                    onChange={(e) => setHours((prev) => ({ ...prev, [d]: { ...prev[d], from: e.target.value } }))}
                    className={`${input} h-9 w-32`}
                  />
                  <span aria-hidden>–</span>
                  <input
                    type="time"
                    aria-label={`${days?.[d] ?? d} ${t.closes}`}
                    value={hours[d].to}
                    onChange={(e) => setHours((prev) => ({ ...prev, [d]: { ...prev[d], to: e.target.value } }))}
                    className={`${input} h-9 w-32`}
                  />
                </>
              ) : (
                <span className="text-muted">{closed}</span>
              )}
            </div>
          ))}
          <Field label={t.hoursNote} htmlFor="hours_note">
            <input
              id="hours_note"
              value={hoursNote}
              maxLength={200}
              placeholder={t.hoursNotePlaceholder}
              onChange={(e) => setHoursNote(e.target.value)}
              className={input}
            />
          </Field>
        </fieldset>
      )}

      {message && (
        <p role={message.kind === "error" ? "alert" : "status"} className={message.kind === "error" ? "text-red-700" : "font-semibold text-brand-700"}>
          {message.text}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={busy}>
          {vendor ? t.save : t.submit}
        </Button>
        {!vendor && <p className="text-sm text-muted">{t.reviewNote}</p>}
      </div>
    </form>
  );
}
