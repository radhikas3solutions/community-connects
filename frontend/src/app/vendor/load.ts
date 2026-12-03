import "server-only";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { getMyVendors } from "@/lib/api";
import { getSession, type SessionInfo } from "@/lib/supabase/server";
import type { Vendor } from "@/lib/types";
import { SHOP_COOKIE } from "./shop-cookie";

/**
 * The signed-in member's shop (the one chosen in the shop switcher, else the first one they
 * manage), or null when they have none. Redirects to sign-in when signed out.
 */
export async function loadMyVendor(
  next: string,
): Promise<{ session: SessionInfo; vendor: Vendor | null; vendors: Vendor[] }> {
  const session = await getSession();
  if (!session) redirect(`/login?next=${encodeURIComponent(next)}`);
  const [vendors, jar] = await Promise.all([getMyVendors(session.accessToken), cookies()]);
  const chosen = jar.get(SHOP_COOKIE)?.value;
  return { session, vendor: vendors.find((v) => v.id === chosen) ?? vendors[0] ?? null, vendors };
}

/** Same, but sends people without a shop to the sign-up page. */
export async function requireMyVendor(next: string): Promise<{ session: SessionInfo; vendor: Vendor }> {
  const { session, vendor } = await loadMyVendor(next);
  if (!vendor) redirect("/vendor/join");
  return { session, vendor };
}
