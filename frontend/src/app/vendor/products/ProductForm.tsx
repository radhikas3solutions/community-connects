"use client";

import Image from "next/image";
import { useRouter } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import type { Dictionary } from "@/i18n/dictionaries";
import { BrowserApiError, browserApi } from "@/lib/browser-api";
import { currencyForCountry, currencyLabel, currencyOptions } from "@/lib/geo";
import { resizeForUpload } from "@/lib/resize-image";
import { fromCents, toCents } from "@/lib/shop";
import { AttributeFields } from "@/components/AttributeFields";
import { fieldsFor } from "@/lib/categories";
import type { AttributeValue, Category, Language, Product, ProductKind, ProductStatus } from "@/lib/types";
import { Field, inputClass as input } from "../Field";

const KINDS: ProductKind[] = ["product", "ad", "menu_item", "catering_package", "service"];
const STATUSES: ProductStatus[] = ["draft", "active", "hidden", "sold_out"];
const FOOD_KINDS = new Set<ProductKind>(["menu_item", "catering_package"]);
const TEXT = ["title_en", "title_te", "description_en", "description_te", "price_unit"] as const;
type Text = (typeof TEXT)[number];

type Props = {
  vendorId: string;
  /** New items are priced in the shop's local currency by default. */
  vendorCountry?: string | null;
  product?: Product;
  categories: Category[];
  defaultKind: ProductKind;
  lang: Language;
  t: Dictionary["vendor"]["products"];
  // Plain strings only: the shop dictionary also holds functions, which cannot cross to a client component.
  shop: Pick<Dictionary["shop"], "kinds" | "veg" | "nonVeg">;
};

const intOrNull = (s: string) => (s.trim() === "" ? null : Math.max(0, Math.round(Number(s))));

export function ProductForm({ vendorId, vendorCountry, product, categories, defaultKind, lang, t, shop }: Props) {
  const router = useRouter();
  const fileRef = useRef<HTMLInputElement>(null);
  const [f, setF] = useState<Record<Text, string>>(
    () => Object.fromEntries(TEXT.map((k) => [k, product?.[k] ?? ""])) as Record<Text, string>,
  );
  const [kind, setKind] = useState<ProductKind>(product?.kind ?? defaultKind);
  const [status, setStatus] = useState<ProductStatus>(product?.status ?? "active");
  const [categoryId, setCategoryId] = useState(product?.category ? String(product.category.id) : "");
  const [price, setPrice] = useState(fromCents(product?.price_cents ?? null));
  const [currency, setCurrency] = useState(product?.currency ?? currencyForCountry(vendorCountry));
  const [compareAt, setCompareAt] = useState(fromCents(product?.compare_at_cents ?? null));
  const [minOrder, setMinOrder] = useState(product?.min_order_qty?.toString() ?? "");
  const [stock, setStock] = useState(product?.stock_qty?.toString() ?? "");
  const [attrs, setAttrs] = useState<Record<string, AttributeValue>>(product?.attributes ?? {});
  const fields = fieldsFor(categories, categoryId ? Number(categoryId) : null);
  const [veg, setVeg] = useState<"" | "veg" | "nonveg">(
    product?.is_vegetarian == null ? "" : product.is_vegetarian ? "veg" : "nonveg",
  );
  const [busy, setBusy] = useState<null | "save" | "photos" | "delete">(null);
  const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const takenDown = product?.status === "taken_down";
  const set = (key: Text) => (e: { target: { value: string } }) => setF((prev) => ({ ...prev, [key]: e.target.value }));

  async function save(e: FormEvent) {
    e.preventDefault();
    const priceCents = toCents(price);
    const compareCents = toCents(compareAt);
    if (Number.isNaN(priceCents) || Number.isNaN(compareCents)) {
      setMessage({ kind: "error", text: t.error });
      return;
    }
    setBusy("save");
    setMessage(null);
    const body = {
      ...Object.fromEntries(TEXT.map((k) => [k, f[k].trim() || null])),
      kind,
      status,
      category_id: categoryId ? Number(categoryId) : null,
      price_cents: priceCents,
      currency,
      compare_at_cents: compareCents,
      min_order_qty: intOrNull(minOrder) || null,
      stock_qty: intOrNull(stock),
      is_vegetarian: veg === "" ? null : veg === "veg",
      attributes: Object.fromEntries(fields.filter((a) => a.key in attrs).map((a) => [a.key, attrs[a.key]])),
    };
    try {
      if (product) {
        await browserApi(`/api/v1/products/${product.id}`, { method: "PATCH", body: JSON.stringify(body) });
        setMessage({ kind: "ok", text: t.saved });
        router.refresh();
      } else {
        const created = await browserApi<Product>(`/api/v1/vendors/${vendorId}/products`, {
          method: "POST",
          body: JSON.stringify({ ...body, status: status === "active" ? "active" : "draft" }),
        });
        router.push(`/vendor/products/${created.id}`); // add photos next
      }
    } catch (err) {
      const text = err instanceof BrowserApiError && err.status !== 422 && err.message ? err.message : t.error;
      setMessage({ kind: "error", text });
    } finally {
      setBusy(null);
    }
  }

  async function addPhotos(files: FileList) {
    if (!product) return;
    setBusy("photos");
    setMessage(null);
    try {
      const form = new FormData();
      for (const file of Array.from(files)) form.append("photos", await resizeForUpload(file));
      await browserApi(`/api/v1/products/${product.id}/images`, { method: "POST", body: form });
      router.refresh();
    } catch (err) {
      setMessage({ kind: "error", text: err instanceof BrowserApiError && err.code !== "error" ? err.message : t.error });
    } finally {
      setBusy(null);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function removePhoto(imageId: string) {
    if (!product) return;
    setBusy("photos");
    try {
      await browserApi(`/api/v1/products/${product.id}/images/${imageId}`, { method: "DELETE" });
      router.refresh();
    } catch {
      setMessage({ kind: "error", text: t.error });
    } finally {
      setBusy(null);
    }
  }

  async function remove() {
    if (!product || !window.confirm(t.confirmDelete)) return;
    setBusy("delete");
    try {
      await browserApi(`/api/v1/products/${product.id}`, { method: "DELETE" });
      router.push("/vendor/products");
      router.refresh();
    } catch {
      setMessage({ kind: "error", text: t.error });
      setBusy(null);
    }
  }

  return (
    <div className="mt-6 space-y-8" lang={lang}>
      <form onSubmit={save} className="space-y-5">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t.kind} htmlFor="kind">
            <select id="kind" value={kind} onChange={(e) => setKind(e.target.value as ProductKind)} className={input}>
              {KINDS.map((k) => (
                <option key={k} value={k}>
                  {shop.kinds[k]}
                </option>
              ))}
            </select>
          </Field>
          <Field label={t.category} htmlFor="category">
            <select id="category" value={categoryId} onChange={(e) => setCategoryId(e.target.value)} className={input}>
              <option value="">—</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.icon} {lang === "te" ? c.name_te : c.name_en}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <AttributeFields
          fields={fields}
          values={attrs}
          onChange={setAttrs}
          lang={lang}
          inputClass={input}
          heading={t.details}
          yes={t.yes}
          no={t.no}
          choose={t.choose}
        />
        <Field label={t.title} htmlFor="title_en">
          <input id="title_en" value={f.title_en} onChange={set("title_en")} maxLength={140} className={input} />
        </Field>
        <Field label={t.titleTe} htmlFor="title_te">
          <input id="title_te" lang="te" value={f.title_te} onChange={set("title_te")} maxLength={280} className={input} />
        </Field>
        <Field label={t.description} htmlFor="description_en">
          <textarea id="description_en" rows={5} maxLength={5000} value={f.description_en} onChange={set("description_en")} className={input} />
        </Field>
        <Field label={t.descriptionTe} htmlFor="description_te">
          <textarea id="description_te" lang="te" rows={3} maxLength={10000} value={f.description_te} onChange={set("description_te")} className={input} />
        </Field>

        <div className="grid gap-4 sm:grid-cols-3">
          <Field label={t.currency} htmlFor="currency">
            <select id="currency" value={currency} onChange={(e) => setCurrency(e.target.value)} className={input}>
              {currencyOptions(currency, vendorCountry).map((c) => (
                <option key={c} value={c}>
                  {currencyLabel(c, lang === "te" ? "te" : "en")}
                </option>
              ))}
            </select>
          </Field>
          <Field label={t.price} htmlFor="price" hint={t.priceHelp}>
            <input id="price" inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} className={input} />
          </Field>
          <Field label={t.compareAt} htmlFor="compare_at" hint={t.compareAtHelp}>
            <input id="compare_at" inputMode="decimal" value={compareAt} onChange={(e) => setCompareAt(e.target.value)} className={input} />
          </Field>
          <Field label={t.priceUnit} htmlFor="price_unit" hint={t.priceUnitHelp}>
            <input id="price_unit" value={f.price_unit} onChange={set("price_unit")} maxLength={40} className={input} />
          </Field>
          <Field label={t.minOrder} htmlFor="min_order">
            <input id="min_order" type="number" min={1} value={minOrder} onChange={(e) => setMinOrder(e.target.value)} className={input} />
          </Field>
          <Field label={t.stock} htmlFor="stock" hint={t.stockHelp}>
            <input id="stock" type="number" min={0} value={stock} onChange={(e) => setStock(e.target.value)} className={input} />
          </Field>
          {(FOOD_KINDS.has(kind) || veg !== "") && (
            <Field label={t.veg} htmlFor="veg">
              <select id="veg" value={veg} onChange={(e) => setVeg(e.target.value as typeof veg)} className={input}>
                <option value="">{t.vegUnknown}</option>
                <option value="veg">🟢 {shop.veg}</option>
                <option value="nonveg">🔴 {shop.nonVeg}</option>
              </select>
            </Field>
          )}
        </div>

        <Field label={t.status} htmlFor="status">
          {takenDown ? (
            <p id="status" className="rounded-xl border border-accent-400 bg-accent-100 p-3 text-sm">
              {t.statuses.taken_down}
              {product?.review_note && <span className="block">{product.review_note}</span>}
            </p>
          ) : (
            <select id="status" value={status} onChange={(e) => setStatus(e.target.value as ProductStatus)} className={input}>
              {(product ? STATUSES : (["active", "draft"] as ProductStatus[])).map((s) => (
                <option key={s} value={s}>
                  {t.statuses[s]}
                </option>
              ))}
            </select>
          )}
        </Field>

        {message && (
          <p role={message.kind === "error" ? "alert" : "status"} className={message.kind === "error" ? "text-red-700" : "font-semibold text-brand-700"}>
            {message.text}
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          <Button type="submit" disabled={busy !== null || takenDown}>
            {product ? t.save : t.create}
          </Button>
          {product && (
            <Button type="button" variant="ghost" className="text-red-700" disabled={busy !== null} onClick={remove}>
              {t.delete}
            </Button>
          )}
        </div>
      </form>

      <section>
        <h2 className="mb-2 text-lg font-bold">{t.photos}</h2>
        {!product ? (
          <p className="text-sm text-muted">{t.saveFirst}</p>
        ) : (
          <>
            {product.images.length > 0 && (
              <ul className="mb-3 grid grid-cols-3 gap-2 sm:grid-cols-5">
                {product.images.map((img) => (
                  <li key={img.id} className="relative">
                    <Image src={img.url} alt="" width={img.width} height={img.height} unoptimized className="aspect-square w-full rounded-xl object-cover" />
                    <button
                      type="button"
                      onClick={() => removePhoto(img.id)}
                      disabled={busy !== null}
                      aria-label={t.removePhoto}
                      className="absolute right-1 top-1 grid size-7 place-items-center rounded-full bg-surface/90 text-sm shadow"
                    >
                      ✕
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <input
              ref={fileRef}
              id="photos"
              type="file"
              accept="image/*"
              multiple
              className="sr-only"
              onChange={(e) => e.target.files?.length && addPhotos(e.target.files)}
            />
            <Button type="button" variant="secondary" disabled={busy !== null} onClick={() => fileRef.current?.click()}>
              📷 {busy === "photos" ? "…" : t.addPhotos}
            </Button>
          </>
        )}
      </section>
    </div>
  );
}
