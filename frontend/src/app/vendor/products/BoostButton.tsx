"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { BrowserApiError, browserApi } from "@/lib/browser-api";

type Props = {
  productId: string;
  /** Pro's free featured slot is still unused this month. */
  freeSlot: boolean;
  /** "$10", or null when boosts aren't on sale (billing off, or not the owner). */
  price: string | null;
  /** Ready-made strings only: a client component can't be given the dictionary's functions. */
  labels: { hint: string; boost: string; featureFree: string; redirecting: string; error: string };
};

/** "Feature free" (Pro's monthly slot) or "Boost · $10" (Stripe Checkout). */
export function BoostButton({ productId, freeSlot, price, labels }: Props) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!freeSlot && !price) return null;

  async function run() {
    setBusy(true);
    setError(null);
    try {
      if (freeSlot) {
        await browserApi(`/api/v1/products/${productId}/feature`, { method: "POST" });
        router.refresh();
        setBusy(false);
      } else {
        const { url } = await browserApi<{ url: string }>(`/api/v1/products/${productId}/boost`, { method: "POST" });
        window.location.assign(url);
      }
    } catch (err) {
      setBusy(false);
      setError(err instanceof BrowserApiError && err.code !== "error" ? err.message : labels.error);
    }
  }

  return (
    <span className="flex flex-col items-end gap-1">
      <Button size="sm" variant="secondary" disabled={busy} onClick={run} title={labels.hint}>
        ⭐ {busy && !freeSlot ? labels.redirecting : freeSlot ? labels.featureFree : labels.boost}
      </Button>
      {error && (
        <span role="alert" className="text-xs text-red-700">
          {error}
        </span>
      )}
    </span>
  );
}
