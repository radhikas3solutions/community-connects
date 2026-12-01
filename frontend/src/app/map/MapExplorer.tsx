"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { PlaceSearch } from "@/components/PlaceSearch";
import { Button } from "@/components/ui/Button";
import type { Dictionary } from "@/i18n/dictionaries";
import { PUBLIC_API_URL } from "@/lib/env";
import { formatPrice, localized } from "@/lib/format";
import { currentPosition, type GeoPoint } from "@/lib/geo";
import { loadMapLibre, MAP_STYLE, type MapInstance, type MapLibre, type MarkerInstance } from "@/lib/maplibre";
import type { Language, ListingPin, MapPins, VendorPin } from "@/lib/types";

type Kind = "all" | "listings" | "vendors";
type Status = "loading" | "ready" | "failed";

const KIND_PARAM: Record<Kind, string> = { all: "listings,vendors", listings: "listings", vendors: "vendors" };

function pinElement(kind: "listing" | "vendor", label: string) {
  const el = document.createElement("button");
  el.type = "button";
  el.setAttribute("aria-label", label);
  el.className =
    kind === "vendor"
      ? "grid size-9 place-items-center rounded-full border-2 border-white bg-brand-600 text-lg shadow-md"
      : "grid size-8 place-items-center rounded-full border-2 border-white bg-accent-500 text-base shadow-md";
  el.textContent = kind === "vendor" ? "🏪" : "🏷️";
  return el;
}

function popupContent(title: string, sub: string, href: string, cta: string) {
  const box = document.createElement("div");
  box.className = "space-y-1 text-sm";
  const h = document.createElement("p");
  h.className = "font-semibold";
  h.textContent = title;
  box.appendChild(h);
  if (sub) {
    const s = document.createElement("p");
    s.className = "text-muted";
    s.textContent = sub;
    box.appendChild(s);
  }
  const a = document.createElement("a");
  a.href = href;
  a.className = "font-semibold text-brand-700 underline";
  a.textContent = cta;
  box.appendChild(a);
  return box;
}

export function MapExplorer({
  start,
  zoom,
  initialQuery,
  initialKind,
  lang,
  t,
  typeLabels,
}: {
  start: GeoPoint;
  zoom: number;
  initialQuery: string;
  initialKind: Kind;
  lang: Language;
  t: Dictionary["map"];
  typeLabels: { sell: string; free: string; buy: string };
}) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<MapInstance | null>(null);
  const lib = useRef<MapLibre | null>(null);
  const markers = useRef<MarkerInstance[]>([]);
  const request = useRef(0);
  const [status, setStatus] = useState<Status>("loading");
  const [pins, setPins] = useState<MapPins | null>(null);
  const [kind, setKind] = useState<Kind>(initialKind);
  const [query, setQuery] = useState(initialQuery);
  const [draft, setDraft] = useState(initialQuery);
  const [locating, setLocating] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [center, setCenter] = useState<GeoPoint>(start);

  const listingTitle = useCallback(
    (p: ListingPin) => localized(p.title_en, p.title_te, lang) || typeLabels[p.listing_type],
    [lang, typeLabels],
  );

  const draw = useCallback(
    (data: MapPins) => {
      const m = map.current;
      const L = lib.current;
      if (!m || !L) return;
      markers.current.forEach((mk) => mk.remove());
      markers.current = [];
      for (const v of data.vendors) {
        const name = localized(v.name, v.name_te, lang);
        const popup = new L.Popup({ offset: 20, maxWidth: "240px" }).setDOMContent(
          popupContent(`${v.is_verified ? "✓ " : ""}${name}`, v.city ?? "", `/marketplace/${v.slug}`, t.openShop),
        );
        markers.current.push(
          new L.Marker({ element: pinElement("vendor", `${t.shop}: ${name}`) }).setLngLat([v.lng, v.lat]).setPopup(popup).addTo(m),
        );
      }
      for (const l of data.listings) {
        const title = listingTitle(l);
        const price = formatPrice(l, lang);
        const popup = new L.Popup({ offset: 18, maxWidth: "240px" }).setDOMContent(
          popupContent(title, [price, l.city].filter(Boolean).join(" · "), `/listings/${l.id}`, t.openListing),
        );
        markers.current.push(
          new L.Marker({ element: pinElement("listing", `${t.listing}: ${title}`) }).setLngLat([l.lng, l.lat]).setPopup(popup).addTo(m),
        );
      }
    },
    [lang, listingTitle, t],
  );

  const refresh = useCallback(() => {
    const m = map.current;
    if (!m) return;
    const b = m.getBounds();
    const params = new URLSearchParams({
      west: String(Math.max(-180, b.getWest())),
      south: String(Math.max(-90, b.getSouth())),
      east: String(Math.min(180, b.getEast())),
      north: String(Math.min(90, b.getNorth())),
      kinds: KIND_PARAM[kind],
    });
    if (query) params.set("q", query);
    const id = ++request.current;
    fetch(`${PUBLIC_API_URL}/api/v1/map/pins?${params}`, { headers: { Accept: "application/json" } })
      .then((r) => (r.ok ? (r.json() as Promise<MapPins>) : Promise.reject(new Error(String(r.status)))))
      .then((data) => {
        if (id !== request.current) return; // a newer move already asked
        setPins(data);
        draw(data);
      })
      .catch(() => {
        if (id === request.current) setNotice(t.pinsFailed);
      });
  }, [draw, kind, query, t.pinsFailed]);

  // Keep the latest refresh for the map's own event listener.
  const refreshRef = useRef(refresh);
  useEffect(() => {
    refreshRef.current = refresh;
    if (map.current) refresh();
  }, [refresh]);

  useEffect(() => {
    let cancelled = false;
    loadMapLibre()
      .then((L) => {
        if (cancelled || !box.current) return;
        lib.current = L;
        const m = new L.Map({
          container: box.current,
          style: MAP_STYLE,
          center: [start.lng, start.lat],
          zoom,
          attributionControl: { compact: true },
          cooperativeGestures: true, // one finger scrolls the page on phones; two move the map
        });
        m.addControl(new L.NavigationControl({ showCompass: false }), "top-right");
        map.current = m;
        m.on("load", () => {
          setStatus("ready");
          refreshRef.current();
        });
        m.on("moveend", () => {
          const b = m.getBounds();
          setCenter({ lat: (b.getNorth() + b.getSouth()) / 2, lng: (b.getEast() + b.getWest()) / 2 });
          refreshRef.current();
        });
      })
      .catch(() => setStatus("failed"));
    return () => {
      cancelled = true;
      markers.current.forEach((mk) => mk.remove());
      map.current?.remove();
      map.current = null;
    };
  }, [start, zoom]);

  async function nearMe() {
    setLocating(true);
    setNotice(null);
    const here = await currentPosition();
    setLocating(false);
    if (!here) return setNotice(t.noLocation);
    map.current?.flyTo({ center: [here.lng, here.lat], zoom: 12 });
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    setNotice(null);
    setQuery(draft.trim());
  }

  const tabs: { value: Kind; label: string }[] = [
    { value: "all", label: t.all },
    { value: "listings", label: t.listings },
    { value: "vendors", label: t.shops },
  ];
  const vendors = pins?.vendors ?? [];
  const listings = pins?.listings ?? [];

  return (
    <div className="space-y-4">
      <div className="grid gap-3 md:grid-cols-2">
        <form onSubmit={submit} role="search" className="flex items-end gap-2">
          <div className="flex-1">
            <label htmlFor="map-q" className="mb-1 block text-sm font-medium">
              {t.search}
            </label>
            <input
              id="map-q"
              type="search"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder={t.searchHint}
              className="h-11 w-full rounded-full border border-line bg-surface px-4"
            />
          </div>
          <Button type="submit">{t.searchButton}</Button>
        </form>
        <PlaceSearch
          id="map-place"
          kind="area"
          label={t.findPlace}
          placeholder={t.findPlaceHint}
          noMatches={t.noPlaces}
          near={center}
          lang={lang}
          onPick={(p) => map.current?.flyTo({ center: [p.point.lng, p.point.lat], zoom: p.type === "city" ? 11 : 13 })}
        />
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <div role="group" aria-label={t.show} className="flex gap-2">
          {tabs.map((tab) => (
            <button
              key={tab.value}
              type="button"
              aria-pressed={kind === tab.value}
              onClick={() => setKind(tab.value)}
              className={`rounded-full border px-4 py-1.5 text-sm font-medium ${
                kind === tab.value ? "border-brand-600 bg-brand-600 text-white" : "border-line bg-surface hover:bg-brand-50"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
        <Button type="button" variant="secondary" size="sm" onClick={nearMe} disabled={locating} className="ml-auto">
          {locating ? t.locating : t.nearMe}
        </Button>
      </div>

      <div className="relative h-[60vh] min-h-80 overflow-hidden rounded-[var(--radius-card)] border border-line bg-brand-50">
        {/* MapLibre makes its container position:relative, so size it with h-full, not inset-0. */}
        <div ref={box} className="h-full w-full" data-testid="map" />
        {status !== "ready" && (
          <p role="status" className="absolute inset-0 grid place-items-center p-4 text-center text-muted">
            {status === "failed" ? t.failed : t.loading}
          </p>
        )}
      </div>
      <p role="status" aria-live="polite" className="min-h-5 text-sm text-muted">
        {notice ?? (pins?.truncated ? t.more : "")}
      </p>

      <section aria-labelledby="in-view">
        <h2 id="in-view" className="mb-3 text-lg font-semibold">
          {t.inView}
          {pins && <span className="ml-2 text-sm font-normal text-muted">{vendors.length + listings.length}</span>}
        </h2>
        {pins && vendors.length + listings.length === 0 ? (
          <p className="text-muted">{t.empty}</p>
        ) : (
          <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {vendors.map((v: VendorPin) => (
              <li key={`v-${v.slug}`}>
                <Link
                  href={`/marketplace/${v.slug}`}
                  className="flex items-center gap-3 rounded-xl border border-line bg-surface p-3 hover:border-brand-600"
                >
                  <span aria-hidden className="text-xl">🏪</span>
                  <span className="min-w-0">
                    <span className="block truncate font-medium">
                      {localized(v.name, v.name_te, lang)}
                      {v.is_verified && <span className="ml-1 text-brand-700">✓</span>}
                    </span>
                    <span className="block truncate text-sm text-muted">
                      {t.shop}
                      {v.city ? ` · ${v.city}` : ""}
                    </span>
                  </span>
                </Link>
              </li>
            ))}
            {listings.map((l) => (
              <li key={`l-${l.id}`}>
                <Link
                  href={`/listings/${l.id}`}
                  className="flex items-center gap-3 rounded-xl border border-line bg-surface p-3 hover:border-brand-600"
                >
                  <span aria-hidden className="text-xl">🏷️</span>
                  <span className="min-w-0">
                    <span className="block truncate font-medium">{listingTitle(l)}</span>
                    <span className="block truncate text-sm text-muted">
                      {formatPrice(l, lang)}
                      {l.city ? ` · ${l.city}` : ""}
                    </span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
      <p className="text-xs text-muted">{t.privacy}</p>
    </div>
  );
}
