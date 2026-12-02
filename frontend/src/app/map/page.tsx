import type { Metadata } from "next";
import { headers } from "next/headers";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { MapExplorer } from "./MapExplorer";

export const metadata: Metadata = {
  title: "Map",
  description: "Classifieds and local shops near you, on a map. Anywhere in the world.",
  alternates: { canonical: "/map" },
};

type SearchParams = Promise<Record<string, string | string[] | undefined>>;
const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);
const num = (v: string | null | undefined, min: number, max: number) => {
  const n = v == null || v === "" ? NaN : Number(v);
  return Number.isFinite(n) && n >= min && n <= max ? n : null;
};

// Where to start when we know nothing: Ashburn, Virginia, where AskMitra began.
const FALLBACK = { lat: 39.0438, lng: -77.4874 };

export default async function MapPage({ searchParams }: { searchParams: SearchParams }) {
  const [sp, h, { lang, t }] = await Promise.all([searchParams, headers(), getDictionary()]);

  // A shared link can say where to look (?lat=&lng=&z=); otherwise start near the visitor, using
  // the rough city-level location Vercel works out from their internet address (never stored).
  const lat = num(one(sp.lat), -85, 85);
  const lng = num(one(sp.lng), -180, 180);
  const ipLat = num(h.get("x-vercel-ip-latitude"), -85, 85);
  const ipLng = num(h.get("x-vercel-ip-longitude"), -180, 180);
  const start =
    lat != null && lng != null
      ? { lat, lng }
      : ipLat != null && ipLng != null
        ? { lat: ipLat, lng: ipLng }
        : FALLBACK;
  const zoom = num(one(sp.z), 2, 18) ?? (lat != null || ipLat != null ? 11 : 10);
  const kindParam = one(sp.show);
  const kind = kindParam === "listings" || kindParam === "vendors" ? kindParam : "all";

  return (
    <Container className="py-8">
      <h1 className="text-3xl font-bold">{t.map.heading}</h1>
      <p className="mt-1 mb-6 text-muted">{t.map.intro}</p>
      <MapExplorer
        start={start}
        zoom={zoom}
        initialQuery={one(sp.q) ?? ""}
        initialKind={kind}
        lang={lang}
        t={t.map}
        typeLabels={{ sell: t.listing.sell, free: t.listing.free, buy: t.listing.wanted, rent: t.listing.rent }}
      />
    </Container>
  );
}
