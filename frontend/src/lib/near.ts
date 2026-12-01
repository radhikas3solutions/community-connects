import "server-only";

import { headers } from "next/headers";
import { getMe } from "@/lib/api";
import { getSession } from "@/lib/supabase/server";
import type { Profile } from "@/lib/types";

/**
 * Where to look for "near you": the signed-in member's ZIP / postcode (from their profile), or
 * for visitors, the rough city Vercel works out from their internet address (never stored).
 */
export type ViewerArea =
  | { source: "profile"; lat: number; lng: number; label: string; zip: string | null }
  | { source: "ip"; lat: number; lng: number; label: string; zip: null }
  /** Signed in, but no ZIP in their profile yet (or it couldn't be found): ask for one. */
  | { source: "missing"; label: null; zip: null };

const num = (v: string | null) => {
  const n = v == null || v === "" ? NaN : Number(v);
  return Number.isFinite(n) ? n : null;
};

function fromIp(h: Headers): ViewerArea | null {
  const lat = num(h.get("x-vercel-ip-latitude"));
  const lng = num(h.get("x-vercel-ip-longitude"));
  if (lat == null || lng == null) return null;
  let city = "";
  try {
    city = decodeURIComponent(h.get("x-vercel-ip-city") ?? "");
  } catch {
    city = "";
  }
  return { source: "ip", lat, lng, label: city, zip: null };
}

export async function getViewerArea(): Promise<{ area: ViewerArea | null; profile: Profile | null }> {
  const [session, h] = await Promise.all([getSession(), headers()]);
  let profile: Profile | null = null;
  if (session) {
    try {
      profile = await getMe(session.accessToken);
    } catch {
      profile = null;
    }
  }
  if (profile?.location) {
    return {
      area: {
        source: "profile",
        lat: profile.location.lat,
        lng: profile.location.lng,
        label: profile.zip_code || profile.city || "",
        zip: profile.zip_code,
      },
      profile,
    };
  }
  if (profile) return { area: fromIp(h) ?? { source: "missing", label: null, zip: null }, profile };
  return { area: fromIp(h), profile: null };
}

/** Query params for a near-me search around the viewer's area. */
export function nearParams(area: ViewerArea | null, radiusKm = 40): Record<string, string> {
  if (!area || area.source === "missing") return {};
  return {
    lat: area.lat.toFixed(3),
    lng: area.lng.toFixed(3),
    radius_km: String(radiusKm),
    sort: "nearest",
    ...(area.zip ? { zip: area.zip } : {}),
  };
}
