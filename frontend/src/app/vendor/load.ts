import "server-only";

import { redirect } from "next/navigation";
import { getMyVendors } from "@/lib/api";
import { getSession, type SessionInfo } from "@/lib/supabase/server";
import type { Vendor } from "@/lib/types";

/**
 * The signed-in member's shop (the first one they manage), or null when they have none.
 * Redirects to sign-in when signed out.
 */
export async function loadMyVendor(next: string): Promise<{ session: SessionInfo; vendor: Vendor | null }> {
  const session = await getSession();
  if (!session) redirect(`/login?next=${encodeURIComponent(next)}`);
  const vendors = await getMyVendors(session.accessToken);
  return { session, vendor: vendors[0] ?? null };
}

/** Same, but sends people without a shop to the sign-up page. */
export async function requireMyVendor(next: string): Promise<{ session: SessionInfo; vendor: Vendor }> {
  const { session, vendor } = await loadMyVendor(next);
  if (!vendor) redirect("/vendor/join");
  return { session, vendor };
}
