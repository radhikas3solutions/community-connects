"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ScrollRow } from "@/components/ScrollRow";
import type { Language } from "@/lib/types";

/** The marketplace sections under the header; the current one is marked. */
export function SectionNav({ items, lang }: { items: [href: string, label: string][]; lang: Language }) {
  const path = usePathname() ?? "/";
  return (
    <ScrollRow className="flex gap-1 py-1.5 text-sm font-medium whitespace-nowrap lg:justify-center lg:gap-2">
      {items.map(([href, label]) => {
        const active = href === "/" ? path === "/" : path === href || path.startsWith(`${href}/`);
        return (
          <Link
            key={href}
            href={href}
            lang={lang}
            aria-current={active ? "page" : undefined}
            className={`shrink-0 rounded-full px-3 py-1.5 ${
              active ? "bg-ink text-white" : "text-ink/80 hover:bg-brand-50 hover:text-ink"
            }`}
          >
            {label}
          </Link>
        );
      })}
    </ScrollRow>
  );
}
