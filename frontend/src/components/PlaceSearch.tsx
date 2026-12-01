"use client";

import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { flag, searchPlaces, type GeoPoint, type Place } from "@/lib/geo";

const input = "w-full rounded-xl border border-line bg-surface px-3 py-2";

/**
 * Type-ahead place search (any country). `kind="address"` suggests street addresses for shops;
 * `kind="area"` suggests towns and neighbourhoods. Keyboard: ↑ ↓ to move, Enter to pick, Esc to close.
 */
export function PlaceSearch({
  id,
  kind,
  label,
  placeholder,
  noMatches,
  near,
  lang,
  onPick,
  className,
}: {
  id: string;
  kind: "address" | "area";
  label: string;
  placeholder?: string;
  noMatches: string;
  near?: GeoPoint | null;
  lang?: string;
  onPick: (place: Place) => void;
  className?: string;
}) {
  const listId = useId();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Place[] | null>(null);
  const [active, setActive] = useState(-1);
  const [open, setOpen] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const abort = useRef<AbortController | null>(null);

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
      abort.current?.abort();
    },
    [],
  );

  function search(text: string) {
    setQuery(text);
    if (timer.current) clearTimeout(timer.current);
    if (text.trim().length < 3) {
      setResults(null);
      setOpen(false);
      return;
    }
    timer.current = setTimeout(() => {
      abort.current?.abort();
      const ctrl = new AbortController();
      abort.current = ctrl;
      searchPlaces(text, { kind, near, lang, signal: ctrl.signal })
        .then((places) => {
          setResults(places);
          setActive(places.length ? 0 : -1);
          setOpen(true);
        })
        .catch(() => {});
    }, 300);
  }

  function pick(place: Place) {
    setQuery(place.label);
    setOpen(false);
    setResults(null);
    onPick(place);
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (!open || !results?.length) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((i) => (i + 1) % results.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => (i <= 0 ? results.length - 1 : i - 1));
    } else if (e.key === "Enter") {
      const chosen = results[active];
      if (!chosen) return;
      e.preventDefault();
      pick(chosen);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  }

  return (
    <div className={`relative ${className ?? ""}`}>
      <label htmlFor={id} className="mb-1 block text-sm font-medium">
        {label}
      </label>
      <input
        id={id}
        type="search"
        role="combobox"
        aria-expanded={open}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={open && active >= 0 ? `${listId}-${active}` : undefined}
        autoComplete="off"
        value={query}
        placeholder={placeholder}
        onChange={(e) => search(e.target.value)}
        onKeyDown={onKeyDown}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onFocus={() => results && setOpen(true)}
        className={input}
      />
      {open && results && (
        <ul
          id={listId}
          role="listbox"
          className="absolute z-20 mt-1 max-h-72 w-full overflow-auto rounded-xl border border-line bg-surface py-1 shadow-lg"
        >
          {results.length === 0 ? (
            <li className="px-3 py-2 text-sm text-muted">{noMatches}</li>
          ) : (
            results.map((p, i) => (
              <li
                key={p.key}
                id={`${listId}-${i}`}
                role="option"
                aria-selected={i === active}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => pick(p)}
                className={`cursor-pointer px-3 py-2 text-sm ${i === active ? "bg-brand-50" : ""}`}
              >
                <span aria-hidden>{flag(p.country)} </span>
                {p.label}
              </li>
            ))
          )}
        </ul>
      )}
      <p className="sr-only" role="status" aria-live="polite">
        {open && results ? (results.length ? `${results.length}` : noMatches) : ""}
      </p>
    </div>
  );
}
