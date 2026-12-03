"use client";

import { useState } from "react";
import { Button, ButtonLink } from "@/components/ui/Button";
import type { Dictionary } from "@/i18n/dictionaries";
import { BrowserApiError, browserApi } from "@/lib/browser-api";

export function AcceptInvite({ token, t }: { token: string; t: Dictionary["team"] }) {
  const [busy, setBusy] = useState(false);
  const [joined, setJoined] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function accept() {
    setBusy(true);
    setError(null);
    try {
      const res = await browserApi<{ vendor_name: string }>("/api/v1/team/invitations/accept", {
        method: "POST",
        body: JSON.stringify({ token }),
      });
      setJoined(res.vendor_name);
    } catch (err) {
      setError(err instanceof BrowserApiError && err.message ? err.message : t.error);
    } finally {
      setBusy(false);
    }
  }

  if (joined) {
    return (
      <div role="status" className="space-y-4">
        <p className="text-lg">✓ {t.join.done.replace("{name}", joined)}</p>
        <ButtonLink href="/vendor">{t.join.open}</ButtonLink>
      </div>
    );
  }
  return (
    <div className="space-y-3">
      <Button type="button" size="lg" disabled={busy} onClick={accept}>
        {busy ? t.join.joining : t.join.title}
      </Button>
      {error && (
        <p role="alert" className="text-sm text-accent-600">
          {error}
        </p>
      )}
    </div>
  );
}
