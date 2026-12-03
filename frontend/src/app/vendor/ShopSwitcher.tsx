"use client";

import { useRouter } from "next/navigation";
import { SHOP_COOKIE } from "./shop-cookie";

/** For people who run more than one shop: choose which one the Business Hub shows. */
export function ShopSwitcher({
  shops,
  current,
  label,
}: {
  shops: { id: string; name: string }[];
  current: string;
  label: string;
}) {
  const router = useRouter();
  if (shops.length < 2) return null;
  return (
    <label className="flex items-center gap-2 text-sm">
      <span className="text-muted">{label}</span>
      <select
        value={current}
        onChange={(e) => {
          document.cookie = `${SHOP_COOKIE}=${e.target.value}; path=/; max-age=31536000; samesite=lax`;
          router.refresh();
        }}
        className="h-9 rounded-lg border border-line bg-surface px-2"
      >
        {shops.map((s) => (
          <option key={s.id} value={s.id}>
            {s.name}
          </option>
        ))}
      </select>
    </label>
  );
}
