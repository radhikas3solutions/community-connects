"use client";

import { useRouter } from "next/navigation";
import { useId, useTransition } from "react";
import { LANG_COOKIE } from "@/i18n/constants";
import type { Language } from "@/lib/types";

/** Each language written in itself, so people can find theirs whatever the page language. */
export const LANGUAGES: { code: Language; label: string }[] = [
  { code: "en", label: "English" },
  { code: "te", label: "తెలుగు" },
];

/**
 * Site language picker. A native select so it works with keyboards, screen readers and phone
 * pickers, and grows to more languages without layout changes.
 */
export function LanguageSelect({ lang, label, className = "" }: { lang: Language; label: string; className?: string }) {
  const router = useRouter();
  const id = useId();
  const [pending, startTransition] = useTransition();

  function choose(next: Language) {
    if (next === lang) return;
    document.cookie = `${LANG_COOKIE}=${next}; path=/; max-age=31536000; samesite=lax`;
    // A shared link's `?lang=` would override the new choice, so drop it from the URL.
    const url = new URL(window.location.href);
    if (url.searchParams.has("lang")) {
      url.searchParams.delete("lang");
      startTransition(() => router.replace(url.pathname + url.search + url.hash));
      return;
    }
    // Re-render server components with the new dictionary.
    startTransition(() => router.refresh());
  }

  return (
    <span className={`relative inline-flex items-center ${pending ? "opacity-60" : ""} ${className}`}>
      <label htmlFor={id} className="sr-only">
        {label}
      </label>
      <svg
        aria-hidden
        viewBox="0 0 24 24"
        className="pointer-events-none absolute left-2.5 size-4 text-muted"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
      >
        <circle cx="12" cy="12" r="9" />
        <path d="M3 12h18M12 3c2.5 2.8 3.8 5.8 3.8 9s-1.3 6.2-3.8 9c-2.5-2.8-3.8-5.8-3.8-9S9.5 5.8 12 3Z" />
      </svg>
      <select
        id={id}
        value={lang}
        onChange={(e) => choose(e.target.value as Language)}
        className="h-9 cursor-pointer appearance-none rounded-full border border-line bg-surface pr-7 pl-8 text-sm font-medium text-ink hover:border-brand-200"
      >
        {LANGUAGES.map((l) => (
          <option key={l.code} value={l.code} lang={l.code}>
            {l.label}
          </option>
        ))}
      </select>
      <svg
        aria-hidden
        viewBox="0 0 24 24"
        className="pointer-events-none absolute right-2.5 size-3.5 text-muted"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
      >
        <path d="m6 9 6 6 6-6" />
      </svg>
    </span>
  );
}
