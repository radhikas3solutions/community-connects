"use client";

import { useRouter } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import type { Dictionary } from "@/i18n/dictionaries";
import { BrowserApiError, browserApi } from "@/lib/browser-api";
import { resizeForUpload } from "@/lib/resize-image";
import type { Product } from "@/lib/types";

const MAX_PHOTOS = 5;

type Photo = { id: string; file: File; preview: string };
type T = Dictionary["vendor"]["products"]["studio"];
type Errors = Dictionary["sell"]["errors"];

/** Where the item page picks up the options the AI saw (see VariantsEditor). */
export const suggestionKey = (productId: string) => `askmitra:variant-suggestions:${productId}`;

/**
 * AI Listing Studio for shops: photos (and an optional note) in, a draft item out. The owner
 * lands on the item page to check and publish it; nothing goes live on its own.
 */
export function AiStudio({ vendorId, t, errors }: { vendorId: string; t: T; errors: Errors }) {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function addFiles(files: FileList | null) {
    if (!files?.length) return;
    setError(null);
    const room = MAX_PHOTOS - photos.length;
    if (files.length > room) setError(t.tooMany);
    const added = Array.from(files)
      .slice(0, Math.max(room, 0))
      .map((file) => ({ id: crypto.randomUUID(), file, preview: URL.createObjectURL(file) }));
    setPhotos((prev) => [...prev, ...added]);
    if (inputRef.current) inputRef.current.value = "";
  }

  function removePhoto(id: string) {
    setPhotos((prev) => {
      const gone = prev.find((p) => p.id === id);
      if (gone) URL.revokeObjectURL(gone.preview);
      return prev.filter((p) => p.id !== id);
    });
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!photos.length) {
      setError(t.needPhoto);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      form.set("vendor_id", vendorId);
      if (note.trim()) form.set("note", note.trim());
      const resized = await Promise.all(photos.map((p) => resizeForUpload(p.file)));
      resized.forEach((file) => form.append("photos", file, file.name));
      const out = await browserApi<{ product: Product; suggested_options: Record<string, string[]> }>(
        "/api/v1/ai/draft-product",
        { method: "POST", body: form },
      );
      if (Object.keys(out.suggested_options).length) {
        try {
          sessionStorage.setItem(suggestionKey(out.product.id), JSON.stringify(out.suggested_options));
        } catch {
          // Private browsing: the owner can still add options by hand.
        }
      }
      router.push(`/vendor/products/${out.product.id}?ai=1`);
    } catch (err) {
      const code = err instanceof BrowserApiError ? err.code : "generic";
      setError(errors[(code && code in errors ? code : "generic") as keyof Errors]);
      setBusy(false);
    }
  }

  if (busy) {
    return (
      <div role="status" aria-live="polite" className="mt-6 rounded-[var(--radius-card)] border border-line bg-brand-50 py-12 text-center">
        <p aria-hidden className="animate-pulse text-4xl">
          ✨
        </p>
        <p className="mt-3 font-semibold">{t.working}</p>
        <p className="mt-1 text-sm text-muted">{t.workingHint}</p>
      </div>
    );
  }

  return (
    <form onSubmit={submit} aria-labelledby="studio-heading" className="mt-6 space-y-4 rounded-[var(--radius-card)] border border-brand-200 bg-brand-50 p-4">
      <div>
        <h2 id="studio-heading" className="text-xl">
          {t.title}
        </h2>
        <p className="text-sm text-muted">{t.intro}</p>
      </div>

      <div>
        {photos.length > 0 && (
          <ul aria-label={t.photos} className="mb-3 grid grid-cols-3 gap-2 sm:grid-cols-5">
            {photos.map((p, i) => (
              <li key={p.id} className="relative aspect-square overflow-hidden rounded-lg border border-line bg-surface">
                {/* Local preview (blob: URL), not a remote image */}
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={p.preview} alt={`${t.photos} ${i + 1}`} className="h-full w-full object-cover" />
                <button
                  type="button"
                  onClick={() => removePhoto(p.id)}
                  aria-label={`${t.remove} ${i + 1}`}
                  className="absolute top-1 right-1 grid h-7 w-7 place-items-center rounded-full bg-ink/70 text-white"
                >
                  ×
                </button>
              </li>
            ))}
          </ul>
        )}
        {photos.length < MAX_PHOTOS && (
          <label className="flex h-24 cursor-pointer flex-col items-center justify-center gap-1 rounded-xl border-2 border-dashed border-brand-200 bg-surface text-brand-700 hover:bg-brand-100">
            <span aria-hidden className="text-2xl">
              📷
            </span>
            <span className="font-medium">{photos.length ? t.addMore : t.add}</span>
            <input
              ref={inputRef}
              type="file"
              // Listing only these makes iPhones convert HEIC photos to JPEG on upload.
              accept="image/jpeg,image/png,image/webp"
              multiple
              className="sr-only"
              onChange={(e) => addFiles(e.target.files)}
            />
          </label>
        )}
      </div>

      <div>
        <label htmlFor="studio-note" className="mb-1 block text-sm font-medium">
          {t.note}
        </label>
        <textarea
          id="studio-note"
          value={note}
          maxLength={500}
          rows={2}
          onChange={(e) => setNote(e.target.value)}
          placeholder={t.notePlaceholder}
          className="w-full rounded-xl border border-line bg-surface p-3"
        />
      </div>

      {error && (
        <p role="alert" className="rounded-xl border border-accent-400 bg-accent-100 p-3 text-sm">
          {error}
        </p>
      )}

      <Button type="submit" variant="accent">
        ✨ {t.submit}
      </Button>
    </form>
  );
}
