"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import type { Dictionary } from "@/i18n/dictionaries";
import { BrowserApiError, browserApi } from "@/lib/browser-api";
import type { Category, Language, Vendor } from "@/lib/types";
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
  "city",
  "zip_code",
  "service_area",
  "policies",
] as const;
type TextField = (typeof TEXT_FIELDS)[number];
const FLAGS = ["offers_pickup", "offers_delivery", "offers_shipping"] as const;
type Flag = (typeof FLAGS)[number];

const orNull = (s: string) => s.trim() || null;

type Props = {
  vendor?: Vendor;
  categories: Category[];
  lang: Language;
  t: Dictionary["vendor"]["form"];
};

/** Create a shop (no `vendor`) or edit its details. */
export function StorefrontForm({ vendor, categories, lang, t }: Props) {
  const router = useRouter();
  const [f, setF] = useState<Record<TextField, string>>(
    () => Object.fromEntries(TEXT_FIELDS.map((k) => [k, (vendor?.[k] as string | null) ?? ""])) as Record<TextField, string>,
  );
  const [flags, setFlags] = useState<Record<Flag, boolean>>({
    offers_pickup: vendor?.offers_pickup ?? true,
    offers_delivery: vendor?.offers_delivery ?? false,
    offers_shipping: vendor?.offers_shipping ?? false,
  });
  const [categoryId, setCategoryId] = useState(vendor?.category ? String(vendor.category.id) : "");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const set = (key: TextField) => (e: { target: { value: string } }) => setF((prev) => ({ ...prev, [key]: e.target.value }));

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMessage(null);
    const body: Record<string, unknown> = {
      ...Object.fromEntries(TEXT_FIELDS.map((k) => [k, orNull(f[k])])),
      ...flags,
      category_id: categoryId ? Number(categoryId) : null,
    };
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
      const text = err instanceof BrowserApiError && err.status !== 422 && err.message ? err.message : t.error;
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

      <div className="grid gap-4 sm:grid-cols-3">
        <Field label={t.city} htmlFor="city">
          {text("city", { maxLength: 80 })}
        </Field>
        <Field label={t.zip} htmlFor="zip_code">
          {text("zip_code", { inputMode: "numeric", pattern: "\\d{5}(-\\d{4})?" })}
        </Field>
        <Field label={t.serviceArea} htmlFor="service_area">
          {text("service_area", { maxLength: 200, placeholder: "Ashburn, Sterling, Herndon" })}
        </Field>
      </div>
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
