"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import type { Dictionary } from "@/i18n/dictionaries";
import { BrowserApiError, browserApi } from "@/lib/browser-api";
import { toCents } from "@/lib/shop";
import type { InquiryKind, Language } from "@/lib/types";

type Props = {
  vendorId: string;
  productId?: string;
  /** Caterers default to a catering request; a product page to an order request. */
  defaultKind: InquiryKind;
  signedIn: boolean;
  loginNext: string;
  lang: Language;
  t: Dictionary["shop"]["inquiry"];
};

const input = "w-full rounded-xl border border-line bg-surface px-3 py-2";
const KINDS: InquiryKind[] = ["question", "order", "catering"];

export function InquiryForm({ vendorId, productId, defaultKind, signedIn, loginNext, lang, t }: Props) {
  const [kind, setKind] = useState<InquiryKind>(defaultKind);
  const [message, setMessage] = useState("");
  const [quantity, setQuantity] = useState("");
  const [eventDate, setEventDate] = useState("");
  const [guests, setGuests] = useState("");
  const [budget, setBudget] = useState("");
  const [phone, setPhone] = useState("");
  const [state, setState] = useState<"idle" | "sending" | "sent">("idle");
  const [error, setError] = useState<string | null>(null);

  if (!signedIn) {
    return (
      <p className="rounded-xl border border-line bg-canvas p-4 text-sm" lang={lang}>
        💬{" "}
        <Link href={`/login?next=${encodeURIComponent(loginNext)}`} className="font-semibold text-brand-700 hover:underline">
          {t.signIn}
        </Link>
      </p>
    );
  }
  if (state === "sent") {
    return (
      <p role="status" className="rounded-xl border border-brand-200 bg-brand-50 p-4 font-semibold text-brand-700" lang={lang}>
        ✓ {t.sent}
      </p>
    );
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    const budgetCents = toCents(budget);
    if (Number.isNaN(budgetCents)) {
      setError(t.error);
      return;
    }
    setState("sending");
    setError(null);
    try {
      await browserApi(`/api/v1/vendors/${vendorId}/inquiries`, {
        method: "POST",
        body: JSON.stringify({
          kind,
          product_id: productId ?? null,
          message: message.trim(),
          quantity: kind === "order" && quantity ? Number(quantity) : null,
          event_date: kind === "catering" && eventDate ? eventDate : null,
          guest_count: kind === "catering" && guests ? Number(guests) : null,
          budget_cents: kind === "catering" ? budgetCents : null,
          contact_phone: phone.trim() || null,
        }),
      });
      setState("sent");
    } catch (err) {
      setState("idle");
      setError(err instanceof BrowserApiError && err.status === 429 ? err.message : t.error);
    }
  }

  const today = new Date().toISOString().slice(0, 10);

  return (
    <form onSubmit={submit} className="space-y-3 rounded-[var(--radius-card)] border border-line bg-surface p-4" lang={lang}>
      <h2 className="text-lg font-bold">{t.title}</h2>
      <fieldset className="flex flex-wrap gap-2">
        <legend className="sr-only">{t.title}</legend>
        {KINDS.map((k) => (
          <label
            key={k}
            className={`cursor-pointer rounded-full border px-3 py-1 text-sm ${
              kind === k ? "border-brand-700 bg-brand-50 font-semibold text-brand-700" : "border-line"
            }`}
          >
            <input type="radio" name="kind" value={k} checked={kind === k} onChange={() => setKind(k)} className="sr-only" />
            {t.kinds[k]}
          </label>
        ))}
      </fieldset>

      {kind === "order" && (
        <div>
          <label htmlFor="inq-qty" className="mb-1 block text-sm font-medium">
            {t.quantity}
          </label>
          <input
            id="inq-qty"
            type="number"
            min={1}
            max={10000}
            value={quantity}
            onChange={(e) => setQuantity(e.target.value)}
            className={`${input} max-w-32`}
          />
        </div>
      )}
      {kind === "catering" && (
        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label htmlFor="inq-date" className="mb-1 block text-sm font-medium">
              {t.eventDate}
            </label>
            <input
              id="inq-date"
              type="date"
              required
              min={today}
              value={eventDate}
              onChange={(e) => setEventDate(e.target.value)}
              className={input}
            />
          </div>
          <div>
            <label htmlFor="inq-guests" className="mb-1 block text-sm font-medium">
              {t.guests}
            </label>
            <input
              id="inq-guests"
              type="number"
              required
              min={1}
              max={100000}
              value={guests}
              onChange={(e) => setGuests(e.target.value)}
              className={input}
            />
          </div>
          <div>
            <label htmlFor="inq-budget" className="mb-1 block text-sm font-medium">
              {t.budget}
            </label>
            <input
              id="inq-budget"
              inputMode="decimal"
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              className={input}
            />
          </div>
        </div>
      )}

      <div>
        <label htmlFor="inq-message" className="mb-1 block text-sm font-medium">
          {t.message}
        </label>
        <textarea
          id="inq-message"
          required
          minLength={2}
          maxLength={3000}
          rows={4}
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          placeholder={t.placeholder}
          className={input}
        />
      </div>
      <div>
        <label htmlFor="inq-phone" className="mb-1 block text-sm font-medium">
          {t.phone}
        </label>
        <input
          id="inq-phone"
          type="tel"
          autoComplete="tel"
          value={phone}
          onChange={(e) => setPhone(e.target.value)}
          className={`${input} max-w-64`}
        />
      </div>
      {error && (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      )}
      <Button type="submit" disabled={state === "sending"}>
        {state === "sending" ? t.sending : t.send}
      </Button>
    </form>
  );
}
