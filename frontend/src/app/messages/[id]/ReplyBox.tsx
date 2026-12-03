"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent, type KeyboardEvent } from "react";
import { Button } from "@/components/ui/Button";
import type { Dictionary } from "@/i18n/dictionaries";
import { BrowserApiError, browserApi } from "@/lib/browser-api";

const REFRESH_MS = 15_000;

/** Reply in a conversation; the thread refreshes itself while the page is open. */
export function ReplyBox({ chatId, t }: { chatId: string; t: Dictionary["chat"] }) {
  const router = useRouter();
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") router.refresh();
    }, REFRESH_MS);
    return () => clearInterval(timer);
  }, [router]);

  async function send(e?: FormEvent) {
    e?.preventDefault();
    if (!body.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      await browserApi(`/api/v1/chats/${chatId}/messages`, { method: "POST", body: JSON.stringify({ body }) });
      setBody("");
      router.refresh();
    } catch (err) {
      setError(err instanceof BrowserApiError && err.status !== 401 && err.message ? err.message : t.error);
    } finally {
      setBusy(false);
    }
  }

  function onKey(e: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter sends; Shift+Enter adds a line.
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void send();
    }
  }

  return (
    <form onSubmit={send} className="space-y-1">
      <div className="flex items-end gap-2">
        <label htmlFor="reply" className="sr-only">
          {t.placeholder}
        </label>
        <textarea
          id="reply"
          value={body}
          onChange={(e) => setBody(e.target.value)}
          onKeyDown={onKey}
          placeholder={t.placeholder}
          rows={2}
          maxLength={2000}
          className="min-w-0 flex-1 resize-none rounded-2xl border border-line bg-surface px-4 py-2"
        />
        <Button type="submit" disabled={busy || !body.trim()}>
          {busy ? t.sending : t.send}
        </Button>
      </div>
      {error && (
        <p role="alert" className="text-sm text-accent-600">
          {error}
        </p>
      )}
    </form>
  );
}
