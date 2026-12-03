"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/Button";
import type { Dictionary } from "@/i18n/dictionaries";
import { BrowserApiError, browserApi } from "@/lib/browser-api";
import type { ListingStatus, ListingType } from "@/lib/types";

/** The poster's quick actions: reserve it for someone, mark it done, or put it back. */
export function ListingStatusActions({
  listingId,
  status,
  listingType,
  t,
}: {
  listingId: string;
  status: ListingStatus;
  listingType: ListingType;
  t: Dictionary["listingStatus"];
}) {
  const router = useRouter();
  const [busy, setBusy] = useState<ListingStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!["active", "reserved", "sold"].includes(status)) return null;

  const done = listingType === "free" ? t.markGiven : listingType === "rent" ? t.markRented : t.markSold;
  const actions: [ListingStatus, string][] = [];
  if (status !== "active") actions.push(["active", t.markAvailable]);
  if (status === "active") actions.push(["reserved", t.markReserved]);
  if (status !== "sold") actions.push(["sold", done]);

  async function setStatus(next: ListingStatus) {
    setBusy(next);
    setError(null);
    try {
      await browserApi(`/api/v1/listings/${listingId}`, { method: "PATCH", body: JSON.stringify({ status: next }) });
      router.refresh();
    } catch (err) {
      setError(err instanceof BrowserApiError && err.message ? err.message : t.error);
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        {actions.map(([next, label]) => (
          <Button key={next} type="button" variant="secondary" size="sm" disabled={busy !== null} onClick={() => setStatus(next)}>
            {busy === next ? t.saving : label}
          </Button>
        ))}
      </div>
      {error && (
        <p role="alert" className="text-sm text-accent-600">
          {error}
        </p>
      )}
    </div>
  );
}
