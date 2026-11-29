"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/Button";
import { BrowserApiError, browserApi } from "@/lib/browser-api";
import { resizeForUpload } from "@/lib/resize-image";

/** Upload a shop logo or banner (replaces the current one). */
export function PhotoUpload({
  vendorId,
  kind,
  current,
  label,
  t,
}: {
  vendorId: string;
  kind: "logo" | "banner";
  current: string | null;
  label: string;
  t: { upload: string; uploading: string; error: string };
}) {
  const router = useRouter();
  const ref = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function upload(file: File) {
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("photo", await resizeForUpload(file));
      await browserApi(`/api/v1/vendors/${vendorId}/${kind}`, { method: "POST", body: form });
      router.refresh();
    } catch (err) {
      setError(err instanceof BrowserApiError && err.code !== "error" ? err.message : t.error);
    } finally {
      setBusy(false);
      if (ref.current) ref.current.value = "";
    }
  }

  return (
    <div className="space-y-2">
      <p className="text-sm font-medium">{label}</p>
      {current ? (
        // eslint-disable-next-line @next/next/no-img-element -- signed storage URL
        <img
          src={current}
          alt=""
          className={kind === "logo" ? "size-24 rounded-2xl border border-line object-cover" : "h-32 w-full rounded-xl object-cover"}
        />
      ) : (
        <div
          aria-hidden
          className={`grid place-items-center bg-brand-50 text-3xl ${kind === "logo" ? "size-24 rounded-2xl" : "h-32 w-full rounded-xl"}`}
        >
          🖼️
        </div>
      )}
      <input
        ref={ref}
        id={`${kind}-file`}
        type="file"
        accept="image/*"
        className="sr-only"
        onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])}
      />
      <Button type="button" variant="secondary" size="sm" disabled={busy} onClick={() => ref.current?.click()}>
        {busy ? t.uploading : `📷 ${t.upload}`}
      </Button>
      {error && (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      )}
    </div>
  );
}
