"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/Button";
import type { Dictionary } from "@/i18n/dictionaries";
import { browserApi } from "@/lib/browser-api";
import type { Inquiry, InquiryStatus } from "@/lib/types";

export function InquiryActions({ inquiry, t }: { inquiry: Inquiry; t: Dictionary["vendor"]["inbox"] }) {
  const router = useRouter();
  const [note, setNote] = useState(inquiry.vendor_note ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);

  async function patch(body: { status?: InquiryStatus; vendor_note?: string | null }) {
    setBusy(true);
    setError(false);
    try {
      await browserApi(`/api/v1/inquiries/${inquiry.id}`, { method: "PATCH", body: JSON.stringify(body) });
      router.refresh();
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        {inquiry.status === "new" && (
          <Button size="sm" onClick={() => patch({ status: "replied" })} disabled={busy}>
            ✓ {t.markReplied}
          </Button>
        )}
        {inquiry.status !== "closed" ? (
          <Button size="sm" variant="secondary" onClick={() => patch({ status: "closed" })} disabled={busy}>
            {t.close}
          </Button>
        ) : (
          <Button size="sm" variant="secondary" onClick={() => patch({ status: "new" })} disabled={busy}>
            {t.reopen}
          </Button>
        )}
      </div>
      <div className="flex flex-wrap gap-2">
        <label htmlFor={`note-${inquiry.id}`} className="sr-only">
          {t.note}
        </label>
        <input
          id={`note-${inquiry.id}`}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder={t.note}
          maxLength={1000}
          className="h-9 min-w-0 flex-1 rounded-full border border-line bg-surface px-3 text-sm"
        />
        <Button size="sm" variant="ghost" onClick={() => patch({ vendor_note: note.trim() || null })} disabled={busy}>
          {t.saveNote}
        </Button>
      </div>
      {error && (
        <p role="alert" className="text-sm text-red-700">
          ⚠️
        </p>
      )}
    </div>
  );
}
