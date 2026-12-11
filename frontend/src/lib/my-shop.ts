import "server-only";

import { cookies } from "next/headers";
import { SHOP_COOKIE } from "@/app/vendor/shop-cookie";
import { getMyVendors } from "@/lib/api";
import { vendorName } from "@/lib/shop";
import { getSession } from "@/lib/supabase/server";
import type { Language } from "@/lib/types";

export type MyShop = { name: string; logo: string | null; icon: string | null };

/**
 * The signed-in member's shop: the one picked in the Business Hub's switcher, else the first one
 * they run. Null when signed out or when they have no shop.
 */
export async function getMyShop(lang: Language): Promise<MyShop | null> {
  const session = await getSession();
  if (!session) return null;
  const [vendors, jar] = await Promise.all([getMyVendors(session.accessToken).catch(() => []), cookies()]);
  const chosen = jar.get(SHOP_COOKIE)?.value;
  const v = vendors.find((x) => x.id === chosen) ?? vendors[0];
  return v ? { name: vendorName(v, lang), logo: v.logo_url, icon: v.category?.icon ?? null } : null;
}
