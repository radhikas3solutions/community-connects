"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import { dictionaries } from "@/i18n/dictionaries";
import { BrowserApiError, browserApi } from "@/lib/browser-api";
import type {
  InboxConversation,
  InboxMessage,
  InboxStatus,
  InboxTemplate,
  Language,
} from "@/lib/types";
import { ConnectWhatsApp } from "./ConnectWhatsApp";

type Filter = "open" | "closed" | "unread" | "mine";
const FILTERS: Filter[] = ["open", "unread", "mine", "closed"];
const LIST_POLL_MS = 10_000;
const THREAD_POLL_MS = 5_000;

export function SocialInbox({ vendorId, lang }: { vendorId: string; lang: Language }) {
  const t = dictionaries[lang].vendor.social;
  const base = `/api/v1/vendors/${vendorId}/inbox`;
  const [status, setStatus] = useState<InboxStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const reloadStatus = useCallback(() => setVersion((n) => n + 1), []);

  useEffect(() => {
    let live = true;
    browserApi<InboxStatus>(`${base}/status`)
      .then((s) => live && setStatus(s))
      .catch(() => live && setError(t.error));
    return () => {
      live = false;
    };
  }, [base, t.error, version]);

  if (error) return <p role="alert" className="text-red-700">{error}</p>;
  if (!status) return <p className="text-muted">…</p>;
  if (!status.enabled) return <p className="text-muted">{t.off}</p>;

  const account = status.accounts.find((a) => a.channel === "whatsapp");
  return (
    <div className="space-y-4" lang={lang}>
      {status.mode === "mock" && (
        <p className="rounded-xl border border-accent-400 bg-accent-100 p-3 text-sm">{t.testMode}</p>
      )}
      {!account ? (
        <ConnectWhatsApp vendorId={vendorId} status={status} lang={lang} onConnected={reloadStatus} />
      ) : (
        <Inbox vendorId={vendorId} lang={lang} status={status} onAccountsChanged={reloadStatus} />
      )}
    </div>
  );
}

function Inbox({
  vendorId,
  lang,
  status,
  onAccountsChanged,
}: {
  vendorId: string;
  lang: Language;
  status: InboxStatus;
  onAccountsChanged: () => void;
}) {
  const t = dictionaries[lang].vendor.social;
  const base = `/api/v1/vendors/${vendorId}/inbox`;
  const account = status.accounts.find((a) => a.channel === "whatsapp")!;
  const [filter, setFilter] = useState<Filter>("open");
  const [q, setQ] = useState("");
  const [convs, setConvs] = useState<InboxConversation[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [tick, setTick] = useState(0);
  const refreshList = useCallback(() => setTick((n) => n + 1), []);

  useEffect(() => {
    const id = window.setInterval(() => setTick((n) => n + 1), LIST_POLL_MS);
    return () => window.clearInterval(id);
  }, []);

  useEffect(() => {
    let live = true;
    const qs = new URLSearchParams();
    if (filter === "closed") qs.set("status", "closed");
    if (filter === "unread") qs.set("unread", "true");
    if (filter === "mine") qs.set("mine", "true");
    if (q.trim()) qs.set("q", q.trim());
    browserApi<InboxConversation[]>(`${base}/conversations?${qs}`)
      .then((rows) => live && setConvs(rows))
      .catch(() => undefined); // keep the last list; the next poll retries
    return () => {
      live = false;
    };
  }, [base, filter, q, tick]);

  async function tryMessage() {
    setBusy(true);
    try {
      const c = await browserApi<InboxConversation>(`${base}/try`, {
        method: "POST",
        body: JSON.stringify({ text: t.tryText }),
      });
      refreshList();
      setSelected(c.id);
    } finally {
      setBusy(false);
    }
  }

  async function disconnect() {
    if (!window.confirm(t.confirmDisconnect)) return;
    await browserApi(`${base}/accounts/${account.id}`, { method: "DELETE" });
    onAccountsChanged();
  }

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <p className="font-semibold text-brand-700">
          🟢 {dictionaries[lang].vendor.social.connected(account.display_phone ?? account.display_name ?? "WhatsApp")}
        </p>
        <div className="flex flex-wrap gap-2">
          {account.mock && (
            <Button size="sm" variant="secondary" onClick={tryMessage} disabled={busy}>
              🧪 {t.tryMessage}
            </Button>
          )}
          {status.is_owner && (
            <Button size="sm" variant="ghost" className="text-red-700" onClick={disconnect}>
              {t.disconnect}
            </Button>
          )}
        </div>
      </div>

      <div className="grid min-h-[60vh] overflow-hidden rounded-[var(--radius-card)] border border-line bg-surface md:grid-cols-[320px_1fr]">
        <aside className={`${selected ? "hidden md:flex" : "flex"} min-h-0 flex-col border-line md:border-r`}>
          <div className="space-y-2 border-b border-line p-3">
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder={t.search}
              aria-label={t.search}
              className="h-10 w-full rounded-full border border-line bg-canvas px-4 text-sm"
            />
            <div className="flex flex-wrap gap-1" role="tablist">
              {FILTERS.map((f) => (
                <button
                  key={f}
                  type="button"
                  role="tab"
                  aria-selected={filter === f}
                  onClick={() => setFilter(f)}
                  className={`rounded-full px-3 py-1 text-xs font-semibold ${
                    filter === f ? "bg-brand-600 text-white" : "bg-canvas text-muted hover:text-ink"
                  }`}
                >
                  {t.filters[f]}
                </button>
              ))}
            </div>
          </div>
          {convs.length === 0 ? (
            <p className="p-6 text-center text-sm text-muted">{t.empty}</p>
          ) : (
            <ul className="min-h-0 flex-1 overflow-y-auto">
              {convs.map((c) => (
                <li key={c.id}>
                  <button
                    type="button"
                    onClick={() => setSelected(c.id)}
                    aria-current={selected === c.id ? "true" : undefined}
                    className={`flex w-full items-start gap-3 border-b border-line px-3 py-3 text-left hover:bg-brand-50 ${
                      selected === c.id ? "bg-brand-50" : ""
                    }`}
                  >
                    <span aria-hidden className="grid size-9 shrink-0 place-items-center rounded-full bg-brand-100 text-sm font-bold">
                      {(c.contact.name ?? c.contact.wa_id ?? "?").slice(0, 1).toUpperCase()}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="flex items-baseline justify-between gap-2">
                        <span className={`truncate ${c.unread_count ? "font-bold" : "font-semibold"}`}>
                          {c.contact.name ?? `+${c.contact.wa_id ?? ""}`}
                        </span>
                        {c.last_message_at && (
                          <span className="shrink-0 text-xs text-muted">{shortTime(c.last_message_at, lang)}</span>
                        )}
                      </span>
                      <span className="flex items-center justify-between gap-2">
                        <span className="truncate text-sm text-muted">{c.last_message_preview}</span>
                        {c.unread_count > 0 && (
                          <span className="shrink-0 rounded-full bg-accent-500 px-2 text-xs font-bold text-white">{c.unread_count}</span>
                        )}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </aside>
        <section className={`${selected ? "flex" : "hidden md:flex"} min-h-0 flex-col`}>
          {selected ? (
            <Thread
              key={selected}
              base={base}
              conversationId={selected}
              lang={lang}
              onBack={() => setSelected(null)}
              onChanged={refreshList}
            />
          ) : (
            <p className="m-auto p-6 text-sm text-muted">{t.pick}</p>
          )}
        </section>
      </div>
    </>
  );
}

function Thread({
  base,
  conversationId,
  lang,
  onBack,
  onChanged,
}: {
  base: string;
  conversationId: string;
  lang: Language;
  onBack: () => void;
  onChanged: () => void;
}) {
  const d = dictionaries[lang].vendor.social;
  const [conv, setConv] = useState<InboxConversation | null>(null);
  const [messages, setMessages] = useState<InboxMessage[]>([]);
  const [templates, setTemplates] = useState<InboxTemplate[] | null>(null);
  const [text, setText] = useState("");
  const [templateId, setTemplateId] = useState("");
  const [params, setParams] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const url = `${base}/conversations/${conversationId}`;
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((n) => n + 1), []);

  useEffect(() => {
    const id = window.setInterval(() => setTick((n) => n + 1), THREAD_POLL_MS);
    return () => window.clearInterval(id);
  }, []);

  useEffect(() => {
    let live = true;
    browserApi<{ conversation: InboxConversation; messages: InboxMessage[] }>(url)
      .then((data) => {
        if (!live) return;
        setConv(data.conversation);
        setMessages((prev) =>
          prev.length === data.messages.length && prev.at(-1)?.status === data.messages.at(-1)?.status
            ? prev
            : data.messages,
        );
      })
      .catch(() => undefined); // the next poll retries
    return () => {
      live = false;
    };
  }, [url, tick]);

  // Opening a conversation marks it read.
  useEffect(() => {
    browserApi(`${url}/read`, { method: "POST" })
      .then(() => onChanged())
      .catch(() => undefined);
  }, [url, onChanged]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "end" });
  }, [messages.length]);

  const needsTemplate = conv !== null && conv.window === "template_only";
  useEffect(() => {
    if (needsTemplate && templates === null) {
      browserApi<InboxTemplate[]>(`${base}/templates`).then(setTemplates).catch(() => setTemplates([]));
    }
  }, [needsTemplate, templates, base]);

  const template = templates?.find((x) => x.id === templateId) ?? null;

  async function send(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const body = needsTemplate ? { template_id: templateId, params } : { text: text.trim() };
      await browserApi(`${url}/messages`, { method: "POST", body: JSON.stringify(body) });
      setText("");
      setTemplateId("");
      setParams([]);
      reload();
      onChanged();
    } catch (err) {
      setError(err instanceof BrowserApiError && err.message ? err.message : d.error);
      reload();
    } finally {
      setBusy(false);
    }
  }

  async function patch(body: Record<string, unknown>) {
    await browserApi(url, { method: "PATCH", body: JSON.stringify(body) });
    reload();
    onChanged();
  }

  async function refreshTemplates() {
    setTemplates(await browserApi<InboxTemplate[]>(`${base}/templates/sync`, { method: "POST" }));
  }

  if (!conv) return <p className="m-auto p-6 text-sm text-muted">…</p>;
  const name = conv.contact.name ?? `+${conv.contact.wa_id ?? ""}`;

  return (
    <>
      <header className="flex flex-wrap items-center gap-2 border-b border-line p-3">
        <button type="button" onClick={onBack} className="text-sm text-brand-700 md:hidden">
          ← {d.back}
        </button>
        <div className="min-w-0 flex-1">
          <p className="truncate font-bold">{name}</p>
          {conv.contact.wa_id && <p className="text-xs text-muted">+{conv.contact.wa_id} · WhatsApp</p>}
        </div>
        <Button size="sm" variant="secondary" onClick={() => patch(conv.assigned_to ? { unassign: true } : { assign_to_me: true })}>
          {conv.assigned_to ? d.unassign : d.assignMe}
        </Button>
        <Button size="sm" variant="secondary" onClick={() => patch({ status: conv.status === "open" ? "closed" : "open" })}>
          {conv.status === "open" ? d.close : d.reopen}
        </Button>
      </header>

      <ol className="min-h-0 flex-1 space-y-2 overflow-y-auto bg-canvas p-3" aria-live="polite">
        {messages.map((m) => (
          <li key={m.id} className={`flex ${m.direction === "out" ? "justify-end" : "justify-start"}`}>
            <div
              className={`max-w-[80%] rounded-2xl px-3 py-2 text-sm shadow-sm ${
                m.direction === "out" ? "bg-brand-100" : "bg-surface"
              }`}
            >
              {m.source === "business_app" && <p className="text-xs text-muted">{d.fromApp}</p>}
              {m.source === "history" && <p className="text-xs text-muted">{d.history}</p>}
              {m.media_url && m.media_type?.startsWith("image/") && (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={m.media_url} alt="" className="mb-1 max-h-64 rounded-xl" />
              )}
              {m.media_url && !m.media_type?.startsWith("image/") && (
                <a href={m.media_url} target="_blank" rel="noopener noreferrer" className="text-brand-700 underline">
                  📎 {m.type}
                </a>
              )}
              {!m.media_url && m.type !== "text" && m.type !== "template" && !m.text && <p className="text-muted">[{m.type}]</p>}
              {m.text && <p className="whitespace-pre-line break-words">{m.text}</p>}
              <p className="mt-1 text-right text-[11px] text-muted">
                {shortTime(m.sent_at, lang)}
                {m.direction === "out" && d.status[m.status] ? ` · ${d.status[m.status]}` : ""}
                {m.status === "failed" && m.error ? ` · ${m.error}` : ""}
              </p>
            </div>
          </li>
        ))}
        <div ref={bottom} />
      </ol>

      <form onSubmit={send} className="space-y-2 border-t border-line p-3">
        <p className={`text-xs ${needsTemplate || conv.window === "closed" ? "text-accent-600" : "text-muted"}`}>
          {conv.window === "free_form" && conv.window_closes_at
            ? d.windowOpen(shortTime(conv.window_closes_at, lang))
            : conv.window === "template_only"
              ? d.windowTemplate
              : conv.window === "closed"
                ? d.windowClosed
                : ""}
        </p>
        {needsTemplate ? (
          templates && templates.length === 0 ? (
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <span className="text-muted">{d.noTemplates}</span>
              <Button type="button" size="sm" variant="secondary" onClick={refreshTemplates}>
                {d.refreshTemplates}
              </Button>
            </div>
          ) : (
            <div className="space-y-2">
              <select
                value={templateId}
                onChange={(e) => {
                  setTemplateId(e.target.value);
                  const tp = templates?.find((x) => x.id === e.target.value);
                  setParams(Array.from({ length: tp?.param_count ?? 0 }, () => ""));
                }}
                aria-label={d.template}
                className="h-10 w-full rounded-xl border border-line bg-surface px-3 text-sm"
              >
                <option value="">{d.chooseTemplate}</option>
                {(templates ?? []).map((tp) => (
                  <option key={tp.id} value={tp.id}>
                    {tp.name} ({tp.language})
                  </option>
                ))}
              </select>
              {template?.body && <p className="rounded-xl bg-canvas p-2 text-sm text-muted">{template.body}</p>}
              {params.map((p, i) => (
                <input
                  key={i}
                  value={p}
                  onChange={(e) => setParams((prev) => prev.map((x, j) => (j === i ? e.target.value : x)))}
                  placeholder={d.templateValue(i + 1)}
                  aria-label={d.templateValue(i + 1)}
                  className="h-10 w-full rounded-xl border border-line bg-surface px-3 text-sm"
                />
              ))}
            </div>
          )
        ) : (
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                e.currentTarget.form?.requestSubmit();
              }
            }}
            rows={2}
            maxLength={4096}
            placeholder={d.reply}
            aria-label={d.reply}
            disabled={conv.window === "closed"}
            className="w-full resize-none rounded-xl border border-line bg-surface p-3 text-sm"
          />
        )}
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <div className="flex justify-end">
          <Button
            type="submit"
            size="sm"
            disabled={
              busy ||
              conv.window === "closed" ||
              (needsTemplate ? !template || params.some((p) => !p.trim()) : !text.trim())
            }
          >
            {d.send}
          </Button>
        </div>
      </form>
    </>
  );
}

function shortTime(iso: string, lang: Language) {
  const date = new Date(iso);
  const sameDay = date.toDateString() === new Date().toDateString();
  return date.toLocaleString(lang === "te" ? "te-IN" : "en-US", sameDay ? { hour: "numeric", minute: "2-digit" } : { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}
