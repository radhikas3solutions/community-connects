"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Button, ButtonLink } from "@/components/ui/Button";
import type { Dictionary } from "@/i18n/dictionaries";
import { BrowserApiError, browserApi } from "@/lib/browser-api";
import type { ChatDetail } from "@/lib/types";

type Target = { kind: "listing"; id: string } | { kind: "shop"; id: string; productId?: string };

/**
 * "Message the seller / shop": a short form that starts (or continues) a chat, then opens it.
 * Signed-out visitors get a sign-in link that brings them back to this page.
 */
export function MessageBox({
  target,
  heading,
  defaultMessage,
  signedIn,
  returnTo,
  t,
}: {
  target: Target;
  heading: string;
  defaultMessage: string;
  signedIn: boolean;
  returnTo: string;
  t: Dictionary["chat"];
}) {
  const router = useRouter();
  const [body, setBody] = useState(defaultMessage);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!signedIn) {
    return (
      <ButtonLink href={`/login?next=${encodeURIComponent(returnTo)}`} size="lg" className="w-full sm:w-auto">
        💬 {t.signIn}
      </ButtonLink>
    );
  }

  async function send(e: FormEvent) {
    e.preventDefault();
    if (!body.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const path = target.kind === "listing" ? `/api/v1/listings/${target.id}/chats` : `/api/v1/vendors/${target.id}/chats`;
      const payload = target.kind === "shop" && target.productId ? { body, product_id: target.productId } : { body };
      const chat = await browserApi<ChatDetail>(path, { method: "POST", body: JSON.stringify(payload) });
      router.push(`/messages/${chat.id}`);
    } catch (err) {
      setError(err instanceof BrowserApiError && err.status !== 401 && err.message ? err.message : t.error);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={send} className="space-y-2 rounded-[var(--radius-card)] border border-line bg-surface p-4">
      <label htmlFor="message-box" className="block font-semibold">
        💬 {heading}
      </label>
      <textarea
        id="message-box"
        value={body}
        onChange={(e) => setBody(e.target.value)}
        rows={3}
        maxLength={2000}
        required
        className="w-full rounded-xl border border-line bg-surface p-3 text-sm"
      />
      {error && (
        <p role="alert" className="text-sm text-accent-600">
          {error}
        </p>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-muted">{t.safety}</p>
        <Button type="submit" disabled={busy || !body.trim()}>
          {busy ? t.sending : t.send}
        </Button>
      </div>
    </form>
  );
}
